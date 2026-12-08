import json
import os
import re
import subprocess
import sys
from pathlib import Path

ASSETS = ("treesnake.exe", "treesnake-macos", "treesnake-linux")
STABLE_TAG = re.compile(r"v([0-9]+(?:\.[0-9]+)*)(?:\.post([0-9]+))?")


def gh(*args: str) -> str:
    return subprocess.check_output(["gh", *args], encoding="utf-8")


def stable_key(tag: str) -> tuple[tuple[int, ...], int] | None:
    match = STABLE_TAG.fullmatch(tag)
    if not match:
        return None
    components, post = match.groups()
    release = list(map(int, components.split(".")))
    # Historical tags may omit the patch component or include a fourth component.
    while release and release[-1] == 0:
        release.pop()
    return tuple(release), int(post) if post is not None else -1


def published_stable_keys(releases):
    for release in releases:
        if not release["draft"] and not release["prerelease"]:
            key = stable_key(release["tag_name"])
            if key is not None:
                yield key


def missing_assets(release, files: list[Path]) -> list[Path]:
    uploaded = {
        asset["name"]
        for asset in release["assets"]
        if asset["state"] == "uploaded" and asset["size"] > 0
    }
    return [path for path in files if path.name not in uploaded]


def publish(tag: str, prerelease: bool, dist: Path, repository: str) -> None:
    files = [dist / asset / asset for asset in ASSETS]
    for path in files:
        if not path.is_file() or path.stat().st_size == 0:
            raise SystemExit(f"Missing or empty release artifact: {path}")

    pages = json.loads(
        gh("api", "--paginate", "--slurp", f"repos/{repository}/releases?per_page=100")
    )
    releases = [release for page in pages for release in page]
    release = next((item for item in releases if item["tag_name"] == tag), None)
    if release is not None and release["prerelease"] != prerelease:
        raise SystemExit(
            f"Release {tag} already exists with a different release channel."
        )

    latest = False
    if not prerelease:
        key = stable_key(tag)
        if key is None:
            raise SystemExit(f"Invalid stable release tag: {tag}")
        latest = not any(other > key for other in published_stable_keys(releases))

    if release is None:
        args = [
            "release",
            "create",
            tag,
            "--verify-tag",
            "--draft",
            "--title",
            f"treesnake {tag}",
            "--generate-notes",
        ]
        if prerelease:
            args.append("--prerelease")
        gh(*args)
        pending = files
    else:
        pending = missing_assets(release, files)
        if not pending and not release["draft"]:
            print(f"Release {tag} is already published with all binaries.")
            return

    if pending:
        gh("release", "upload", tag, "--clobber", *(str(path) for path in pending))
    gh("release", "edit", tag, "--draft=false", f"--latest={str(latest).lower()}")
    print(f"Release {tag} published with all binaries.")


if __name__ == "__main__":
    publish(
        sys.argv[1], sys.argv[2] == "true", Path(sys.argv[3]), os.environ["GH_REPO"]
    )
