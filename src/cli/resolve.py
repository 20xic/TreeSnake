"""Сведение CLI-флагов и конфиг-файла в один набор параметров скана.

Чистые функции без Typer — правила приоритетов тестируются напрямую.

Приоритеты:
- каждый заданный CLI-фильтр (`exclude_*`/`include_*`/`max_*`) заменяет
  соответствующее поле блока `config`;
- `--only-tree` — не фильтр, а модификатор: добавляет `*` в
  `exclude_content_files` поверх того, что получилось;
- `--fmt`, `--output`, `--out-file`, `--gitignore` — каждый по отдельности
  переопределяет своё поле из файла;
- `.gitignore` затем добавляется поверх (аддитивно), если включён.
"""

from dataclasses import dataclass, field
from pathlib import Path

from models import ScanConfig
from models.scan_template import ScanTemplate

from .types import OutputDest, OutputFormat
from .utils import apply_gitignore, build_config


@dataclass(frozen=True)
class CliFilters:
    """Фильтры, пришедшие с командной строки (пустые списки = не заданы)."""

    exclude_dirs: list[str] = field(default_factory=list)
    exclude_files: list[str] = field(default_factory=list)
    exclude_content_dirs: list[str] = field(default_factory=list)
    exclude_content_files: list[str] = field(default_factory=list)
    include_dirs: list[str] = field(default_factory=list)
    include_files: list[str] = field(default_factory=list)
    max_depth: int | None = None
    max_file_size: int | None = None

    def to_config(self) -> ScanConfig:
        return build_config(
            **{
                name: value
                for name, value in vars(self).items()
                if value is not None and value != []
            }
        )


@dataclass(frozen=True)
class ScanOptions:
    scan_config: ScanConfig
    fmt: OutputFormat
    output: OutputDest
    out_file: Path | None


def resolve_scan_config(
    template: ScanTemplate | None,
    filters: CliFilters,
    *,
    only_tree: bool,
    use_gitignore: bool | None,
    project_root: Path,
) -> ScanConfig:
    base_config = template.config if template is not None else ScanConfig()
    overrides = filters.to_config().model_dump(exclude_unset=True)
    scan_config = base_config.model_copy(update=overrides)

    if only_tree:
        scan_config = scan_config.model_copy(
            update={"exclude_content_files": [*scan_config.exclude_content_files, "*"]}
        )

    if use_gitignore is None:
        use_gitignore = template.use_gitignore if template is not None else True
    if use_gitignore:
        scan_config = apply_gitignore(scan_config, project_root)

    return scan_config


def resolve_options(
    template: ScanTemplate | None,
    filters: CliFilters,
    *,
    only_tree: bool = False,
    use_gitignore: bool | None = None,
    fmt: OutputFormat | None = None,
    output: OutputDest | None = None,
    out_file: Path | None = None,
    project_root: Path,
) -> ScanOptions:
    scan_config = resolve_scan_config(
        template,
        filters,
        only_tree=only_tree,
        use_gitignore=use_gitignore,
        project_root=project_root,
    )

    if fmt is None:
        fmt = OutputFormat(template.mode) if template else OutputFormat.default
    if output is None:
        output = OutputDest(template.output) if template else OutputDest.stdout
    if out_file is None and template is not None and template.out_file:
        out_file = Path(template.out_file)

    return ScanOptions(
        scan_config=scan_config, fmt=fmt, output=output, out_file=out_file
    )
