import os
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pathspec import GitIgnoreSpec

from models import Directory, File, ScanConfig, ScanResult, ScanTimer

from .atomic_file import TEMP_PREFIX, TEMP_SUFFIX
from .file_reader import FileReader, IFileReader
from .rule import CompiledRules

CONTENT_EXCLUDED = ""
ENV_EXAMPLES = {".env.example", ".env.sample", ".env.template"}
PRIVATE_KEY_NAMES = {
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_ecdsa_sk",
    "id_ed25519_sk",
}
PRIVATE_KEY_SUFFIXES = (".key", ".pem", ".p12", ".pfx", ".ppk")

# Чтение файлов — I/O, GIL на время open/read отпускается, поэтому пул потоков
# даёт кратный выигрыш на холодном кэше и SSD. Значение как у stdlib-дефолта
# ThreadPoolExecutor; больше — нет смысла, упираемся в диск.
DEFAULT_WORKERS = min(32, (os.cpu_count() or 1) + 4)

# (File-заглушка в дереве, путь, размер) — заполняется на обходе
type _PendingRead = tuple[File, str, int]


def _too_large_placeholder(size: int) -> str:
    return f"[File too large: {size} bytes]"


def _skip_entry(name: str) -> bool:
    normalized = name.casefold()
    return (
        normalized in {".git", ".ssh", ".env"}
        or (normalized.startswith(".env.") and normalized not in ENV_EXAMPLES)
        or (normalized.startswith(TEMP_PREFIX) and normalized.endswith(TEMP_SUFFIX))
    )


class IScanner(ABC):
    @abstractmethod
    def scan(self, path: str, config: ScanConfig) -> ScanResult:
        raise NotImplementedError


class BaseScanner(IScanner):
    """Сканирует в два прохода: сначала обход дерева (структура, размеры,
    фильтры) — файлы, чьё содержимое нужно прочитать, откладываются;
    затем их содержимое читается пулом потоков. Порядок файлов в дереве
    от этого не зависит — он фиксируется на первом проходе.

    `workers=1` (или 0) читает последовательно — удобно для тестов
    с моками и отладки."""

    def __init__(
        self,
        file_reader: IFileReader | None = None,
        workers: int = DEFAULT_WORKERS,
        *,
        output_file: Path | None = None,
        gitignore: GitIgnoreSpec | None = None,
    ):
        self._file_reader = file_reader or FileReader()
        self._workers = max(1, workers)
        self._output_file = (
            os.path.normcase(output_file.resolve()) if output_file is not None else None
        )
        self._gitignore = gitignore

    def scan(self, path: str, config: ScanConfig) -> ScanResult:
        timer = ScanTimer()
        rules = CompiledRules.from_config(config)
        pending: list[_PendingRead] = []
        directory = self._scan_recursive(os.path.normpath(path), rules, pending)
        self._read_pending(pending)
        elapsed = timer.stop()
        file_count, dir_count = self._count(directory)
        return ScanResult(
            directory=directory,
            elapsed=elapsed,
            file_count=file_count,
            dir_count=dir_count,
        )

    def _scan_recursive(
        self,
        path: str,
        rules: CompiledRules,
        pending: list[_PendingRead],
        depth: int = 0,
        relative_dir: str = "",
    ) -> Directory:
        name = os.path.basename(path)

        if rules.max_depth is not None and depth > rules.max_depth:
            return Directory(name=name)

        # Один проход scandir вместо listdir + isfile + isdir + getsize на каждый
        # элемент: DirEntry отдаёт тип (и на Windows — stat) из результата
        # листинга без дополнительных syscall'ов. Сортируем по имени, чтобы
        # вывод не зависел от порядка, в котором ФС отдаёт элементы (ext4 —
        # произвольный, NTFS — алфавитный).
        try:
            with os.scandir(path) as it:
                entries = sorted(it, key=lambda e: e.name)
        except PermissionError:
            return Directory(name=name)

        files: list[File] = []
        subdirectories: list[Directory] = []
        for entry in entries:
            if _skip_entry(entry.name):
                continue
            if entry.is_file(follow_symlinks=False):
                if self._is_ignored(f"{relative_dir}{entry.name}"):
                    continue
                file = self._collect_file(entry, rules, pending)
                if file is not None:
                    files.append(file)
            elif entry.is_dir(follow_symlinks=False):
                if os.name == "nt" and Path(entry.path).is_junction():
                    continue
                child_dir = f"{relative_dir}{entry.name}/"
                if self._is_ignored(child_dir):
                    continue
                subdir = self._collect_dir(entry, rules, pending, depth, child_dir)
                if subdir is not None:
                    subdirectories.append(subdir)

        return Directory(name=name, files=files, subdirectories=subdirectories)

    def _is_ignored(self, relative_path: str) -> bool:
        # Paths already use '/' on every platform, so preserve literal backslashes.
        return self._gitignore is not None and self._gitignore.match_file(
            relative_path, separators=()
        )

    def _collect_file(
        self, entry: os.DirEntry, rules: CompiledRules, pending: list[_PendingRead]
    ) -> File | None:
        name = entry.name
        normalized = name.casefold()
        if normalized in PRIVATE_KEY_NAMES or normalized.endswith(PRIVATE_KEY_SUFFIXES):
            return None
        if self._is_output_file(entry.path):
            return None
        if rules.exclude_files.matches(name):
            return None
        if rules.include_files.rules and not rules.include_files.matches(name):
            return None

        size = entry.stat(follow_symlinks=False).st_size

        if rules.exclude_content_files.matches(name):
            return File(name=name, content=CONTENT_EXCLUDED, size=size)
        if rules.max_file_size is not None and size > rules.max_file_size:
            return File(name=name, content=_too_large_placeholder(size), size=size)

        file = File(name=name, content="", size=size)
        pending.append((file, entry.path, size))
        return file

    def _is_output_file(self, path: str) -> bool:
        if self._output_file is None:
            return False
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized == self._output_file:
            return True
        if normalized.casefold() != self._output_file.casefold():
            return False
        # A case-insensitive filesystem can expose the same path with different casing.
        try:
            return os.path.samefile(normalized, self._output_file)
        except OSError:
            return False

    def _read_pending(self, pending: list[_PendingRead]) -> None:
        if not pending:
            return

        def read(item: _PendingRead) -> str:
            _, path, size = item
            return self._file_reader.read(path, size).content

        if self._workers == 1 or len(pending) == 1:
            contents = map(read, pending)
        else:
            workers = min(self._workers, len(pending))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                contents = pool.map(read, pending)

        for (file, _, _), content in zip(pending, contents, strict=True):
            file.content = content

    def _collect_dir(
        self,
        entry: os.DirEntry,
        rules: CompiledRules,
        pending: list[_PendingRead],
        depth: int,
        relative_dir: str,
    ) -> Directory | None:
        name = entry.name
        if rules.exclude_dirs.matches(name):
            return None
        if rules.include_dirs.rules and not rules.include_dirs.matches(name):
            return None
        if rules.exclude_content_dirs.matches(name):
            return Directory(name=name)
        return self._scan_recursive(entry.path, rules, pending, depth + 1, relative_dir)

    def _count(self, directory: Directory) -> tuple[int, int]:
        file_count = len(directory.files)
        dir_count = len(directory.subdirectories)
        for subdir in directory.subdirectories:
            f, d = self._count(subdir)
            file_count += f
            dir_count += d
        return file_count, dir_count
