import os
from abc import ABC, abstractmethod
from pathlib import Path

from .atomic_file import atomic_text_writer


class ICreator(ABC):
    @abstractmethod
    def create(self, path: str) -> None:
        raise NotImplementedError


class IContentCreator(ICreator, ABC):
    @abstractmethod
    def create(self, path: str, content: str = "") -> None:
        raise NotImplementedError


class FileCreator(IContentCreator):
    def __init__(self, *, overwrite: bool = True):
        self._overwrite = overwrite

    def create(self, path: str, content: str = "") -> None:
        destination = Path(path)
        if self._overwrite:
            with atomic_text_writer(destination) as stream:
                stream.write(content)
            return

        stream = destination.open("x", encoding="utf-8")
        try:
            with stream:
                stream.write(content)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise


class DirectoryCreator(ICreator):
    def create(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
