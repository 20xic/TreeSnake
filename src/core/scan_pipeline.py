from pathlib import Path
from typing import IO

from models import Directory, ScanResult, ScanTimer
from models.scan_options import OutputDest, OutputFormat, ScanOptions

from .atomic_file import atomic_text_writer
from .clipboard import Clipboard
from .formatter import (
    DefaultFormatter,
    IFormatter,
    JsonStringFormatter,
    LLMFormatter,
    XmlFormatter,
)
from .scanner import BaseScanner


class ScanPipelineError(Exception):
    """A scan or output failure that can be reported to the user."""


def _get_formatter(fmt: OutputFormat) -> IFormatter:
    if fmt == OutputFormat.llm:
        return LLMFormatter()
    if fmt == OutputFormat.json:
        return JsonStringFormatter()
    if fmt == OutputFormat.xml:
        return XmlFormatter()
    return DefaultFormatter()


def _write_output(
    formatter: IFormatter,
    directory: Directory,
    dest: OutputDest,
    output_file: Path | None,
    stdout: IO[str],
) -> None:
    if dest == OutputDest.stdout:
        formatter.write(directory, stdout)
        stdout.flush()
    elif dest == OutputDest.clipboard:
        try:
            Clipboard().copy(formatter.format(directory))
        except RuntimeError as exc:
            raise ScanPipelineError(f"Clipboard error: {exc}") from exc
    elif output_file is not None:
        with atomic_text_writer(output_file) as stream:
            formatter.write(directory, stream)


def run_pipeline(
    path: Path, options: ScanOptions, *, stdout: IO[str]
) -> tuple[ScanResult, float]:
    """Return the scan result and the time spent formatting and writing it."""
    output_file = options.out_file if options.output == OutputDest.file else None
    if options.output == OutputDest.file:
        if output_file is None:
            raise ScanPipelineError("--out-file is required when --output=file")
        try:
            # Include newly created directories in the first scan as well as later ones.
            output_file.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ScanPipelineError(f"Failed to prepare output: {exc}") from exc

    try:
        result = BaseScanner(gitignore=options.gitignore, output_file=output_file).scan(
            str(path), options.scan_config
        )
    except OSError as exc:
        raise ScanPipelineError(f"Scan failed: {exc}") from exc
    except Exception as exc:
        raise ScanPipelineError(f"Unexpected error during scan: {exc}") from exc

    output_timer = ScanTimer()
    try:
        _write_output(
            _get_formatter(options.fmt),
            result.directory,
            options.output,
            output_file,
            stdout,
        )
    except ScanPipelineError:
        raise
    except OSError as exc:
        raise ScanPipelineError(f"Failed to write output: {exc}") from exc
    except Exception as exc:
        raise ScanPipelineError(f"Failed to format output: {exc}") from exc
    return result, output_timer.stop()
