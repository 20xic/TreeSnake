from collections.abc import Callable
from pathlib import Path

from models import ScanConfig
from models.scan_options import OutputDest, OutputFormat, ScanOptions
from models.scan_template import ScanTemplate

from .config_discovery import ConfigDiscovery
from .config_reader import ConfigReader
from .gitignore_parser import GitignoreParser


class ScanConfigError(Exception):
    """The explicitly requested config could not be loaded."""


def _load_template(
    project_root: Path,
    config: Path | None,
    on_warning: Callable[[str], None] | None,
) -> ScanTemplate | None:
    config_path: str | None
    if config is not None:
        path = config.resolve()
        if not path.exists():
            raise ScanConfigError(f"Config file not found: {path}")
        config_path = str(path)
    else:
        config_path = ConfigDiscovery().find(str(project_root))
        if config_path is None:
            return None

    try:
        return ConfigReader().read(config_path)
    except Exception as exc:
        if config is not None:
            raise ScanConfigError(f"Failed to read config: {exc}") from exc
        if on_warning is not None:
            on_warning(f"ignoring discovered config {config_path}: {exc}")
        return None


def apply_gitignore(scan_config: ScanConfig, project_root: Path) -> ScanConfig:
    """Append project .gitignore patterns to the resolved exclusions."""
    gitignore_path = project_root / ".gitignore"
    if gitignore_path.is_symlink() or not gitignore_path.is_file():
        return scan_config

    patterns = GitignoreParser().parse(str(gitignore_path))
    if not patterns.dirs and not patterns.files:
        return scan_config

    return scan_config.model_copy(
        update={
            "exclude_dirs": list(
                dict.fromkeys([*scan_config.exclude_dirs, *patterns.dirs])
            ),
            "exclude_files": list(
                dict.fromkeys([*scan_config.exclude_files, *patterns.files])
            ),
        }
    )


def resolve_options(
    template: ScanTemplate | None,
    overrides: ScanConfig | None = None,
    *,
    only_tree: bool = False,
    use_gitignore: bool | None = None,
    fmt: OutputFormat | None = None,
    output: OutputDest | None = None,
    out_file: Path | None = None,
    project_root: Path,
) -> ScanOptions:
    """Apply explicit fields and scan modifiers to a loaded template."""
    base_config = template.config if template is not None else ScanConfig()
    fields = overrides.model_dump(exclude_unset=True) if overrides is not None else {}
    scan_config = base_config.model_copy(update=fields)

    if only_tree:
        scan_config = scan_config.model_copy(
            update={"exclude_content_files": [*scan_config.exclude_content_files, "*"]}
        )

    if use_gitignore is None:
        use_gitignore = template.use_gitignore if template is not None else True
    if use_gitignore:
        scan_config = apply_gitignore(scan_config, project_root)

    if fmt is None:
        fmt = OutputFormat(template.mode) if template else OutputFormat.default
    if output is None:
        output = OutputDest(template.output) if template else OutputDest.stdout
    if out_file is None and template is not None and template.out_file:
        out_file = Path(template.out_file)

    return ScanOptions(
        scan_config=scan_config, fmt=fmt, output=output, out_file=out_file
    )


def prepare_scan_options(
    project_root: Path,
    *,
    config: Path | None = None,
    overrides: ScanConfig | None = None,
    only_tree: bool = False,
    use_gitignore: bool | None = None,
    fmt: OutputFormat | None = None,
    output: OutputDest | None = None,
    out_file: Path | None = None,
    on_warning: Callable[[str], None] | None = None,
) -> ScanOptions:
    """Load and resolve settings, calling on_warning for unreadable discovered configs.

    Raise ScanConfigError if an explicit config cannot be loaded.
    """
    template = _load_template(project_root, config, on_warning)
    return resolve_options(
        template,
        overrides,
        only_tree=only_tree,
        use_gitignore=use_gitignore,
        fmt=fmt,
        output=output,
        out_file=out_file,
        project_root=project_root,
    )
