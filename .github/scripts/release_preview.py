import subprocess
import tempfile
import tomllib
from pathlib import Path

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
UV_STAGE_NAMES = {"a": "alpha", "b": "beta", "rc": "rc"}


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


def advance_preview(previous: Version, stage: str) -> str:
    if previous.pre is not None:
        phase, number = previous.pre
        previous_stage = UV_STAGE_NAMES[phase]
        if stage == "dev" and not previous.is_devrelease:
            # A dev build belongs before the next prerelease of the current stage.
            upcoming = preview_version(previous, previous_stage)
            return preview_version(Version(f"{upcoming}.dev0"), "dev")
        if stage == previous_stage and previous.is_devrelease:
            stage = f"{stage}={number}"
    return preview_version(previous, stage)


def main() -> None:
    previous = latest_preview()
    previous_source = None
    history = ["HEAD", "--not", STABLE_REF]
    if previous:
        version, previous_source = previous
        if previous_source == git_output("rev-parse", "HEAD"):
            print(version)
            return
        history.append(previous_source)

    stage = requested_stage(*history)
    if stage is None:
        if not increment_since(
            previous_source, exclude=STABLE_REF, include_refactor=False
        ):
            return
        stage = "dev"
    if stage not in PRERELEASE_STAGES:
        raise SystemExit(f"Release-Stage: {stage} is published from main.")

    stable = Version(
        tomllib.loads(git_output("show", f"{STABLE_REF}:pyproject.toml"))["project"][
            "version"
        ]
    )
    increment = increment_since(STABLE_REF)
    active = previous[0] if previous and previous[0] > stable else None
    if active and not increment:
        print(advance_preview(active, stage))
        return

    base_bump = increment.name.lower() if increment else "minor"
    target = preview_version(stable, base_bump, stage)
    if active and Version(Version(target).base_version) <= Version(active.base_version):
        print(advance_preview(active, stage))
    else:
        print(target)


if __name__ == "__main__":
    main()
