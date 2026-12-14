import pytest

from core.gitignore_parser import load_gitignore


def test_missing_or_empty_gitignore_has_no_rules(tmp_path):
    assert load_gitignore(tmp_path) is None

    (tmp_path / ".gitignore").write_text("# comment\n\n", encoding="utf-8")
    assert load_gitignore(tmp_path) is None


def test_malformed_rule_does_not_discard_valid_rules(tmp_path):
    (tmp_path / ".gitignore").write_text("*.log\n!\ncache/\n", encoding="utf-8")

    rules = load_gitignore(tmp_path)

    assert rules is not None
    assert rules.match_file("debug.log")
    assert rules.match_file("cache/")


def test_does_not_load_symlinked_gitignore(tmp_path):
    target = tmp_path / "other.ignore"
    target.write_text("*.log\n", encoding="utf-8")
    try:
        (tmp_path / ".gitignore").symlink_to(target)
    except OSError:
        pytest.skip("This environment does not allow creating symbolic links")

    assert load_gitignore(tmp_path) is None
