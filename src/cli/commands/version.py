import typer

from cli.version import __version__


def version_command() -> None:
    """Show treesnake version."""
    typer.echo(f"treesnake {__version__}")
