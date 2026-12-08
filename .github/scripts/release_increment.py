import subprocess
import sys

from commitizen import config, factory, git
from commitizen.tags import TagRules
from commitizen.version_increment import VersionIncrement
from commitizen.version_schemes import get_version_scheme

RELEASE_STAGES = {"alpha", "beta", "rc", "dev", "stable", "post"}


def requested_stage(revision_range: str) -> str | None:
    trailers = subprocess.run(
        [
            "git",
            "log",
            "--topo-order",
            "--format=%(trailers:key=Release-Stage,unfold,separator=%x1f)",
            revision_range,
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    for commit_trailers in trailers.splitlines():
        if commit_trailers:
            trailer = commit_trailers.rsplit("\x1f", 1)[-1]
            stage = trailer.partition(":")[2].strip().lower()
            if stage not in RELEASE_STAGES:
                allowed = ", ".join(sorted(RELEASE_STAGES))
                raise SystemExit(
                    f"Invalid Release-Stage {stage!r}. Expected {allowed}."
                )
            return stage
    return None


def main(version: str) -> None:
    cfg = config.read_cfg()
    rules = TagRules.from_settings(cfg.settings)
    current = get_version_scheme(cfg.settings)(version)
    tag = rules.find_tag_for(git.get_tags(reachable_only=True), current)
    stage = requested_stage(f"{tag.name}..HEAD" if tag else "HEAD")

    if current.is_prerelease:
        if stage == "post":
            raise SystemExit("Release-Stage: post requires a stable version.")
        if stage:
            print(stage)
        return

    if stage == "post":
        print(stage)
        return

    commits = git.get_commits(tag.name if tag else None)
    committer = factory.committer_factory(cfg)
    bump_map = (
        committer.bump_map_major_version_zero
        if cfg.settings["major_version_zero"]
        else committer.bump_map
    )
    if not committer.bump_pattern or not bump_map:
        raise SystemExit("The configured Commitizen rules do not support version bumps")

    messages = (
        commit.message for commit in committer.filter_commits_before_bump(commits)
    )
    increment = VersionIncrement.get_highest_by_messages(
        messages, committer.bump_pattern, bump_map
    )
    if stage and stage != "stable":
        base = increment.name.lower() if increment else "patch"
        print(base, stage)
    elif increment:
        print(increment.name.lower())


if __name__ == "__main__":
    main(sys.argv[1])
