import pytest

from core.config_discovery import ConfigDiscovery


class TestConfigDiscovery:
    def test_finds_config_in_start_directory(self, tmp_path):
        (tmp_path / "treesnake.json").write_text("{}", encoding="utf-8")

        result = ConfigDiscovery().find(str(tmp_path))

        assert result == str(tmp_path / "treesnake.json")

    def test_finds_config_walking_up_parent_directories(self, tmp_path):
        (tmp_path / "treesnake.json").write_text("{}", encoding="utf-8")
        nested = tmp_path / "src" / "core"
        nested.mkdir(parents=True)

        result = ConfigDiscovery().find(str(nested))

        assert result == str(tmp_path / "treesnake.json")

    def test_returns_none_when_nothing_found(self, tmp_path):
        nested = tmp_path / "src"
        nested.mkdir()

        result = ConfigDiscovery().find(str(nested))

        assert result is None

    def test_respects_priority_order(self, tmp_path):
        (tmp_path / "treesnake.toml").write_text("", encoding="utf-8")
        (tmp_path / "treesnake.json").write_text("{}", encoding="utf-8")

        result = ConfigDiscovery().find(str(tmp_path))

        assert result == str(tmp_path / "treesnake.json")

    def test_falls_back_to_treesnakeignore_when_nothing_else_present(self, tmp_path):
        (tmp_path / ".treesnakeignore").write_text("*.pyc\n", encoding="utf-8")

        result = ConfigDiscovery().find(str(tmp_path))

        assert result == str(tmp_path / ".treesnakeignore")

    def test_closer_config_wins_over_one_higher_up(self, tmp_path):
        (tmp_path / "treesnake.json").write_text(
            '{"config": {"exclude_dirs": ["outer"]}}', encoding="utf-8"
        )
        nested = tmp_path / "nested"
        nested.mkdir()
        (nested / "treesnake.json").write_text(
            '{"config": {"exclude_dirs": ["inner"]}}', encoding="utf-8"
        )

        result = ConfigDiscovery().find(str(nested))

        assert result == str(nested / "treesnake.json")

    def test_accepts_a_file_path_as_starting_point(self, tmp_path):
        (tmp_path / "treesnake.json").write_text("{}", encoding="utf-8")
        some_file = tmp_path / "src" / "main.py"
        some_file.parent.mkdir(parents=True)
        some_file.write_text("", encoding="utf-8")

        result = ConfigDiscovery().find(str(some_file))

        assert result == str(tmp_path / "treesnake.json")


class TestRegistryConsistency:
    """init, ConfigReader и ConfigDiscovery должны опираться на один список
    имён — иначе созданный конфиг может не находиться автопоиском."""

    def test_every_init_filename_is_discoverable_and_readable(self):
        from core.config_format import CANDIDATE_NAMES, CONFIG_FILENAMES, ConfigFormat
        from core.config_reader import ConfigReader

        for fmt in ConfigFormat:
            name = CONFIG_FILENAMES[fmt]
            assert name in CANDIDATE_NAMES
            reader = ConfigReader._readers_by_name.get(name) or (
                ConfigReader._readers_by_ext.get(name[name.rfind(".") :])
            )
            assert reader is not None, name


def test_autodiscovery_skips_symlinked_config(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    target = tmp_path / "other.json"
    target.write_text("{}", encoding="utf-8")
    try:
        (project / "treesnake.json").symlink_to(target)
    except OSError:
        pytest.skip("This environment does not allow creating symbolic links")
    local_config = project / "treesnake.toml"
    local_config.write_text("[config]\n", encoding="utf-8")

    assert ConfigDiscovery().find(str(project)) == str(local_config)
