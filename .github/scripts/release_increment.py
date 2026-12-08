import subprocess
import sys

from commitizen import config, factory, git
from commitizen.tags import TagRules
from commitizen.version_increment import VersionIncrement
from commitizen.version_schemes import get_version_scheme
from packaging.version import Version
from release_rules import PRERELEASE_STAGES, promotion_candidate, requested_stage


def increment_since(
    start: str | None, *, exclude: str | None = None, include_refactor: bool = True
) -> VersionIncrement:
    cfg = config.read_cfg()
    commits = git.get_commits(start, args=(f"^{exclude}",) if exclude else ())
    committer = factory.committer_factory(cfg)
    bump_map = (
        committer.bump_map_major_version_zero
        if cfg.settings["major_version_zero"]
        else committer.bump_map
    )
    if not committer.bump_pattern or not bump_map:
        raise SystemExit("The configured Commitizen rules do not support version bumps")
    if not include_refactor:
        # Match ordinary refactors before Commitizen's broader patch rule.
        bump_map = {r"^refactor(?:\(.+\))?$": None, **bump_map}

    messages = (
        commit.message for commit in committer.filter_commits_before_bump(commits)
    )
    return VersionIncrement.get_highest_by_messages(
        messages, committer.bump_pattern, bump_map
    )


def main(version: str) -> None:
    cfg = config.read_cfg()
    rules = TagRules.from_settings(cfg.settings)
    current = get_version_scheme(cfg.settings)(version)
    tag = rules.find_tag_for(git.get_tags(reachable_only=True), current)
    previous_tag = tag.name if tag else None
    revision_range = f"{previous_tag}..HEAD" if previous_tag else "HEAD"
    stage = requested_stage("--first-parent", revision_range)
    if stage in PRERELEASE_STAGES:
        raise SystemExit(f"Release-Stage: {stage} is published from next.")

    increment = increment_since(previous_tag)
    if current.is_prerelease:
        if stage == "post":
            raise SystemExit("Release-Stage: post requires a stable version.")
        bump = "stable" if stage == "stable" else None
    elif stage == "post":
        if increment:
            raise SystemExit(
                f"Release-Stage: post conflicts with a {increment.name.lower()} bump."
            )
        bump = stage
    else:
        bump = increment.name.lower() if increment else None

    candidate = promotion_candidate(previous_tag, revision_range, Version(version))
    if not bump:
        if candidate:
            raise SystemExit(
                f"Promotion of v{candidate} requires a stable version bump."
            )
        return

    target = subprocess.check_output(
        ["uv", "version", "--bump", bump, "--dry-run", "--frozen", "--short"],
        encoding="utf-8",
    ).strip()
    if candidate and Version(target) != Version(candidate.base_version):
        raise SystemExit(f"Candidate v{candidate} cannot be promoted as v{target}.")
    print(target)


if __name__ == "__main__":
    main(sys.argv[1])
