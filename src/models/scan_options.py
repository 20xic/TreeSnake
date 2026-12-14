from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from pathspec import GitIgnoreSpec

from .scan_config import ScanConfig


class OutputFormat(str, Enum):
    default = "default"
    llm = "llm"
    json = "json"
    xml = "xml"


class OutputDest(str, Enum):
    stdout = "stdout"
    file = "file"
    clipboard = "clipboard"


@dataclass(frozen=True)
class ScanOptions:
    scan_config: ScanConfig
    fmt: OutputFormat
    output: OutputDest
    out_file: Path | None
    gitignore: GitIgnoreSpec | None = None
