import pytest
from typer.testing import CliRunner

from cli.app import app
from core.config_reader import ConfigReader

runner = CliRunner()


class TestInitGitignoreFlag:
    def test_default_writes_use_gitignore_true(self, tmp_path):
        result = runner.invoke(app, ["init", str(tmp_path), "--fmt", "json"])

        assert result.exit_code == 0
        template = ConfigReader().read(str(tmp_path / "treesnake.json"))
        assert template.use_gitignore is True
        assert not (tmp_path / ".gitignore").exists()

    def test_no_gitignore_flag_writes_false(self, tmp_path):
        result = runner.invoke(
            app, ["init", str(tmp_path), "--fmt", "json", "--no-gitignore"]
        )

        assert result.exit_code == 0
        template = ConfigReader().read(str(tmp_path / "treesnake.json"))
        assert template.use_gitignore is False

    def test_explicit_gitignore_flag_writes_true(self, tmp_path):
        result = runner.invoke(
            app, ["init", str(tmp_path), "--fmt", "json", "--gitignore"]
        )

        assert result.exit_code == 0
        template = ConfigReader().read(str(tmp_path / "treesnake.json"))
        assert template.use_gitignore is True

    @pytest.mark.parametrize(
        ("fmt", "filename"),
        [
            ("env", ".env.treesnake"),
            ("yaml", "treesnake.yaml"),
            ("yml", "treesnake.yml"),
            ("toml", "treesnake.toml"),
        ],
    )
    def test_flag_round_trips_through_every_format(self, tmp_path, fmt, filename):
        result = runner.invoke(
            app, ["init", str(tmp_path), "--fmt", fmt, "--no-gitignore"]
        )
        assert result.exit_code == 0

        template = ConfigReader().read(str(tmp_path / filename))
        assert template.use_gitignore is False


@pytest.mark.parametrize(
    "filename", ["treesnake.json", "treesnake.toml", ".treesnakeignore"]
)
def test_init_keeps_the_existing_configuration(tmp_path, filename):
    existing = tmp_path / filename
    existing.write_text("custom settings", encoding="utf-8")
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("dist/\n", encoding="utf-8")

    result = runner.invoke(app, ["init", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert existing.read_text(encoding="utf-8") == "custom settings"
    assert gitignore.read_text(encoding="utf-8") == "dist/\n"
    assert {path.name for path in tmp_path.iterdir()} == {filename, ".gitignore"}


def test_init_force_replaces_the_selected_config(tmp_path):
    config = tmp_path / "treesnake.json"
    config.write_text('{"mode": "json", "config": {}}', encoding="utf-8")

    result = runner.invoke(app, ["init", str(tmp_path), "--force"])

    assert result.exit_code == 0, result.output
    assert ConfigReader().read(str(config)).mode == "llm"


def test_init_updates_gitignore_only_on_request(tmp_path):
    config = tmp_path / "treesnake.json"
    config.write_text('{"mode": "json", "config": {}}', encoding="utf-8")
    gitignore = tmp_path / ".gitignore"
    gitignore.write_text("dist/\n", encoding="utf-8")

    command = ["init", str(tmp_path), "--update-gitignore", "--no-gitignore"]
    result = runner.invoke(app, command)

    assert result.exit_code == 0, result.output
    entries = gitignore.read_text(encoding="utf-8").splitlines()
    assert "dist/" in entries
    assert "treesnake.json" in entries
    assert ConfigReader().read(str(config)).use_gitignore is True
    assert runner.invoke(app, command).exit_code == 0
    assert gitignore.read_text(encoding="utf-8").splitlines() == entries
