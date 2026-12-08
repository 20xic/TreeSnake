import subprocess
import tempfile
import tomllib
from pathlib import Path

from commitizen.version_increment import VersionIncrement
from packaging.version import Version
from release_increment import PRERELEASE_STAGES, increment_since, requested_stage

STABLE_REF = "refs/remotes/origin/main"


def git_output(*args: str) -> str:
    return subprocess.check_output(["git", *args], encoding="utf-8").rstrip("\n")


def latest_preview() -> tuple[Version, str] | None:
    # Preview tags point to a release commit whose parent is the source on next.
    records = git_output(
        "tag", "--list", "v*", "--format=%(refname:strip=2)%09%(*parent)%09%(*subject)"
    )
    candidates = []
    for record in records.splitlines():
        tag, parent, subject = record.split("\t", 2)
        if subject == f"chore(release): publish {tag} from next":
            candidates.append((Version(tag), parent))

    for version, parent in sorted(candidates, reverse=True):
        ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", parent, "HEAD"], check=False
        )
        if ancestor.returncode == 0:
            return version, parent
        if ancestor.returncode != 1:
            raise subprocess.CalledProcessError(ancestor.returncode, ancestor.args)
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
    if previous and previous[0] > stable:
        print(preview_version(previous[0], stage))
    else:
        increment = increment_since(STABLE_REF)
        base_bump = "major" if increment == VersionIncrement.MAJOR else "minor"
        print(preview_version(stable, base_bump, stage))


if __name__ == "__main__":
    main()
