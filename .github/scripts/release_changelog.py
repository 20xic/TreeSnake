import sys

from commitizen import config
from commitizen.commands.changelog import Changelog
from packaging.version import VERSION_PATTERN

if __name__ == "__main__":
    cfg = config.read_cfg()
    # Commitizen's default tag parser can truncate .devN and .postN in headings.
    cfg.settings["tag_format"] = rf"v(?P<version>(?ix:{VERSION_PATTERN}))(?![\w.])"
    Changelog(cfg, {"incremental": True, "unreleased_version": sys.argv[1]})()
