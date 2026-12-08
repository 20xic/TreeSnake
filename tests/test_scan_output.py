from pathlib import Path

import pytest
from typer.testing import CliRunner

from cli.app import app
from core.atomic_file import TEMP_PREFIX, TEMP_SUFFIX

runner = CliRunner()


@pytest.fixture(autouse=True)
def _disable_update_check(monkeypatch):
    monkeypatch.setattr("core.update_checker.UpdateChecker.check", lambda self: None)


def test_repeat_export_excludes_only_its_destination(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "project"
    docs = project / "docs"
    docs.mkdir(parents=True)
    (docs / "context.txt").write_text("Useful context", encoding="utf-8")
    destination = project / "reports" / "context.txt"
    command = [
        "scan",
        "project",
        "--fmt",
        "llm",
        "--output",
        "file",
        "--out-file",
        "project/reports/context.txt",
    ]

    result = runner.invoke(app, command)
    assert result.exit_code == 0, result.output
    first_export = destination.read_bytes()
    result = runner.invoke(app, command)
    assert result.exit_code == 0, result.output
    assert destination.read_bytes() == first_export
    assert b"project/docs/context.txt" in first_export
    assert b"project/reports/context.txt" not in first_export


def test_export_respects_filesystem_casing(tmp_path):
    original = tmp_path / "Context.txt"
    original.write_text("existing content", encoding="utf-8")
    destination = tmp_path / "context.txt"
    same_path = destination.exists()

    result = runner.invoke(
        app,
        [
            "scan",
            str(tmp_path),
            "--fmt",
            "llm",
            "--output",
            "file",
            "--out-file",
            str(destination),
        ],
    )

    assert result.exit_code == 0, result.output
    assert (
        "existing content" in destination.read_text(encoding="utf-8")
    ) is not same_path


@pytest.mark.parametrize("failure", ["format", "replace"])
def test_failed_export_preserves_previous_file(tmp_path, monkeypatch, failure):
    destination = tmp_path / "context.txt"
    original = b"previous export\n"
    destination.write_bytes(original)
    (tmp_path / "main.py").write_text("print(42)", encoding="utf-8")

    if failure == "format":

        class BrokenFormatter:
            def write(self, directory, stream):
                stream.write("partial output")
                raise ValueError("format failed")

        monkeypatch.setattr(
            "cli.commands.scan.get_formatter", lambda _fmt: BrokenFormatter()
        )
    else:

        def fail_to_replace(self, target):
            raise PermissionError("replace failed")

        monkeypatch.setattr(Path, "replace", fail_to_replace)

    result = runner.invoke(
        app, ["scan", str(tmp_path), "--output", "file", "--out-file", str(destination)]
    )

    assert result.exit_code == 1, result.output
    assert f"{failure} failed" in result.output
    assert destination.read_bytes() == original
    assert not list(tmp_path.glob(f"{TEMP_PREFIX}*{TEMP_SUFFIX}"))
