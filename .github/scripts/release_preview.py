import subprocess
import tempfile
import tomllib
from pathlib import Path

from commitizen.version_increment import VersionIncrement
from packaging.version import Version
from release_increment import increment_since
from release_rules import (
    PRERELEASE_STAGES,
    git_output,
    is_ancestor,
    preview_tags,
    requested_stage,
)

STABLE_REF = "refs/remotes/origin/main"


def latest_preview() -> tuple[Version, str] | None:
    for version, _, parent in preview_tags():
        if is_ancestor(parent):
            return version, parent
    return None


def preview_version(base: Version, *bumps: str) -> str:
    # Use uv's bump rules without editing the source branch's project metadata.
    with tempfile.TemporaryDirectory() as directory:
        (Path(directory) / "pyproject.toml").write_text(
            f'[project]\nname = "treesnake"\nversion = "{base}"\n', encoding="utf-8"
        )
        args = [
            "uv",
            "version",
            "--directory",
            directory,
            "--dry-run",
            "--frozen",
            "--short",
        ]
        for bump in bumps:
            args.extend(("--bump", bump))
        return subprocess.check_output(args, encoding="utf-8").strip()


def main() -> None:
    previous = latest_preview()
    history = ["HEAD", "--not", STABLE_REF]
    if previous:
        version, source = previous
        if source == git_output("rev-parse", "HEAD"):
            print(version)
            return
        history.append(source)

    stage = requested_stage(*history)
    if stage is None:
        return
    if stage not in PRERELEASE_STAGES:
        raise SystemExit(f"Release-Stage: {stage} is published from main.")

    stable = Version(
        tomllib.loads(git_output("show", f"{STABLE_REF}:pyproject.toml"))["project"][
            "version"
        ]
    )
    increment = increment_since(STABLE_REF)
    base_bump = "major" if increment == VersionIncrement.MAJOR else "minor"
    target = preview_version(stable, base_bump, stage)
    if (
        previous
        and previous[0] > stable
        and Version(Version(target).base_version) <= Version(previous[0].base_version)
    ):
        print(preview_version(previous[0], stage))
    else:
        print(target)


if __name__ == "__main__":
    main()
