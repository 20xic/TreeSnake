import json

import pytest
from typer.testing import CliRunner

from cli.app import app

runner = CliRunner()


@pytest.fixture(autouse=True)
def _disable_update_check(monkeypatch):
    # `scan` kicks off a real background update-check network call on every
    # invocation (see core/update_checker.py); neutralize it here so these
    # CLI tests are fast and deterministic regardless of the environment's
    # actual network access, instead of relying on the silent-failure path.
    monkeypatch.setattr("core.update_checker.UpdateChecker.check", lambda self: None)


def _subdir_names(output: str) -> set[str]:
    data = json.loads(output)
    return {s["name"] for s in data["subdirectories"]}


def _file_paths(directory, prefix="") -> set[str]:
    paths = {f"{prefix}{file['name']}" for file in directory["files"]}
    for subdir in directory["subdirectories"]:
        paths.update(_file_paths(subdir, f"{prefix}{subdir['name']}/"))
    return paths


@pytest.mark.parametrize(
    ("patterns", "files", "expected", "extra_args"),
    [
        pytest.param(
            "reports/draft.txt\nassets/tmp/\n",
            {
                "reports/draft.txt",
                "archive/reports/draft.txt",
                "assets/tmp/data.txt",
                "archive/assets/tmp/data.txt",
            },
            {"archive/reports/draft.txt", "archive/assets/tmp/data.txt"},
            [],
            id="relative-paths",
        ),
        pytest.param(
            "/root.txt\n/cache/\n",
            {"root.txt", "nested/root.txt", "cache/data.txt", "nested/cache/data.txt"},
            {"nested/root.txt", "nested/cache/data.txt"},
            [],
            id="root-anchors",
        ),
        pytest.param(
            "*.log\n!nested/keep*.log\nnested/keep-latest.log\n!private.log\n",
            {"error.log", "private.log", "nested/keep.log", "nested/keep-latest.log"},
            {"nested/keep.log"},
            ["--exclude-file", "private.log"],
            id="ordered-negations-and-cli-exclusions",
        ),
        pytest.param(
            "cache/\n!cache/keep.txt\noutput/*\n!output/keep.txt\n",
            {"cache/keep.txt", "output/keep.txt", "output/drop.txt"},
            {"output/keep.txt"},
            [],
            id="ignored-parent-pruning",
        ),
    ],
)
def test_scan_uses_gitignore_paths(tmp_path, patterns, files, expected, extra_args):
    (tmp_path / ".gitignore").write_text(patterns, encoding="utf-8")
    for name in files:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("example", encoding="utf-8")

    result = runner.invoke(app, ["scan", str(tmp_path), "--fmt", "json", *extra_args])

    assert result.exit_code == 0, result.stderr
    assert _file_paths(json.loads(result.stdout)) == expected | {".gitignore"}


class TestScanUseGitignoreResolution:
    def _make_project(self, tmp_path):
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "main.py").write_text("print(1)", encoding="utf-8")
        (tmp_path / "secret_stuff").mkdir()
        (tmp_path / "secret_stuff" / "data.txt").write_text("x", encoding="utf-8")
        (tmp_path / ".gitignore").write_text("secret_stuff/\n", encoding="utf-8")

    def test_default_applies_gitignore(self, tmp_path):
        self._make_project(tmp_path)

        result = runner.invoke(
            app, ["scan", str(tmp_path), "--fmt", "json", "--output", "stdout"]
        )

        assert result.exit_code == 0
        assert _subdir_names(result.stdout) == {"src"}

    def test_no_gitignore_flag_keeps_secret_stuff(self, tmp_path):
        self._make_project(tmp_path)

        result = runner.invoke(
            app,
            [
                "scan",
                str(tmp_path),
                "--no-gitignore",
                "--fmt",
                "json",
                "--output",
                "stdout",
            ],
        )

        assert result.exit_code == 0
        assert _subdir_names(result.stdout) == {"src", "secret_stuff"}

    def test_config_use_gitignore_false_is_respected_without_cli_flag(self, tmp_path):
        self._make_project(tmp_path)
        (tmp_path / "treesnake.json").write_text(
            json.dumps({"config": {}, "use_gitignore": False}), encoding="utf-8"
        )

        result = runner.invoke(
            app,
            [
                "scan",
                str(tmp_path),
                "-c",
                str(tmp_path / "treesnake.json"),
                "--fmt",
                "json",
                "--output",
                "stdout",
            ],
        )

        assert result.exit_code == 0
        assert _subdir_names(result.stdout) == {"src", "secret_stuff"}

    def test_cli_flag_overrides_config_use_gitignore_false(self, tmp_path):
        self._make_project(tmp_path)
        (tmp_path / "treesnake.json").write_text(
            json.dumps({"config": {}, "use_gitignore": False}), encoding="utf-8"
        )

        result = runner.invoke(
            app,
            [
                "scan",
                str(tmp_path),
                "-c",
                str(tmp_path / "treesnake.json"),
                "--gitignore",
                "--fmt",
                "json",
                "--output",
                "stdout",
            ],
        )

        assert result.exit_code == 0
        assert _subdir_names(result.stdout) == {"src"}

    def test_cli_flag_overrides_config_use_gitignore_true(self, tmp_path):
        self._make_project(tmp_path)
        (tmp_path / "treesnake.json").write_text(
            json.dumps({"config": {}, "use_gitignore": True}), encoding="utf-8"
        )

        result = runner.invoke(
            app,
            [
                "scan",
                str(tmp_path),
                "-c",
                str(tmp_path / "treesnake.json"),
                "--no-gitignore",
                "--fmt",
                "json",
                "--output",
                "stdout",
            ],
        )

        assert result.exit_code == 0
        assert _subdir_names(result.stdout) == {"src", "secret_stuff"}

    @pytest.mark.parametrize("gitignore_flag", ["--gitignore", "--no-gitignore"])
    @pytest.mark.parametrize("only_tree", [False, True])
    def test_filter_override_with_gitignore_and_only_tree(
        self, tmp_path, gitignore_flag, only_tree
    ):
        self._make_project(tmp_path)
        (tmp_path / "generated").mkdir()
        for name in ("config.log", "cli.log", "ignored.log"):
            (tmp_path / name).write_text("hello", encoding="utf-8")
        (tmp_path / ".gitignore").write_text(
            "secret_stuff/\nignored.log\n", encoding="utf-8"
        )
        use_gitignore = gitignore_flag == "--gitignore"
        config = tmp_path / "treesnake.json"
        config.write_text(
            json.dumps(
                {
                    "config": {
                        "exclude_dirs": ["generated"],
                        "exclude_files": ["config.log"],
                    },
                    "use_gitignore": not use_gitignore,
                }
            ),
            encoding="utf-8",
        )

        args = [
            "scan",
            str(tmp_path),
            "-c",
            str(config),
            "--exclude-file",
            "cli.log",
            gitignore_flag,
            "--fmt",
            "json",
            "--output",
            "stdout",
        ]
        if only_tree:
            args.append("--only-tree")
        result = runner.invoke(app, args)

        assert result.exit_code == 0
        data = json.loads(result.stdout)
        directories = {
            directory["name"]: directory for directory in data["subdirectories"]
        }
        assert directories.keys() == (
            {"src"} if use_gitignore else {"src", "secret_stuff"}
        )
        files = {file["name"] for file in data["files"]}
        assert "config.log" in files
        assert "cli.log" not in files
        assert ("ignored.log" in files) == (not use_gitignore)
        main_file = directories["src"]["files"][0]
        assert main_file["name"] == "main.py"
        assert main_file["content"] == ("" if only_tree else "print(1)")
