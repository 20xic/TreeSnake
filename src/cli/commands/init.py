from pathlib import Path
from typing import Annotated

import typer

from core.config_format import CANDIDATE_NAMES
from core.creator import FileCreator
from core.gitignore_manager import GitignoreManager
from core.template_creator import DEFAULT_TEMPLATE, TemplateCreator

from ..types import ConfigFormat


def init(
    path: Annotated[
        Path,
        typer.Argument(help="Directory where the config file will be created."),
    ] = Path("."),
    fmt: Annotated[
        ConfigFormat,
        typer.Option("--fmt", "-f", help="Config file format."),
    ] = ConfigFormat.json,
    use_gitignore: Annotated[
        bool,
        typer.Option(
            "--gitignore/--no-gitignore",
            help=(
                "Value written for the use_gitignore setting in the generated "
                "config (controls whether `scan` additionally excludes patterns "
                "from .gitignore when this config is used). Enabled by default; "
                "the field stays editable in the file afterwards either way."
            ),
        ),
    ] = True,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Write the selected config format even if a config already exists.",
        ),
    ] = False,
    update_gitignore: Annotated[
        bool,
        typer.Option(
            "--update-gitignore",
            help="Add TreeSnake entries to the project's .gitignore.",
        ),
    ] = False,
) -> None:
    path = path.resolve()
    if not path.is_dir():
        typer.echo(f"Config directory not found: {path}", err=True)
        raise typer.Exit(1)

    try:
        candidates = (path / name for name in CANDIDATE_NAMES)
        existing = next(
            (
                candidate
                for candidate in candidates
                if candidate.is_symlink() or candidate.is_file()
            ),
            None,
        )
        if existing is not None and not force:
            typer.echo(f"Kept existing config: {existing}")
        else:
            template = DEFAULT_TEMPLATE.model_copy(
                update={"use_gitignore": use_gitignore}
            )
            creator = TemplateCreator(FileCreator(overwrite=force), fmt)
            creator.create(str(path), template=template)
            typer.echo(f"Wrote {path / creator.filename}")

        if update_gitignore:
            gitignore = path / ".gitignore"
            if GitignoreManager(gitignore).update():
                typer.echo(f"Updated {gitignore}")
    except OSError as exc:
        typer.echo(f"Initialization failed: {exc}", err=True)
        raise typer.Exit(1) from exc
