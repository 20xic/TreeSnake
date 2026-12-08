import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TextIO

TEMP_PREFIX = ".treesnake-write-"
TEMP_SUFFIX = ".tmp"


@contextmanager
def atomic_text_writer(path: Path) -> Iterator[TextIO]:
    """Publish the new contents only after the writer closes successfully."""
    try:
        existing_mode = path.lstat().st_mode
    except FileNotFoundError:
        existing_mode = None
    if existing_mode is not None and not stat.S_ISREG(existing_mode):
        raise OSError(f"Refusing to replace a non-regular file: {path}")

    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=TEMP_PREFIX,
            suffix=TEMP_SUFFIX,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            yield stream
        if existing_mode is not None and os.name != "nt":
            temporary.chmod(existing_mode & 0o777)
        temporary.replace(path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
