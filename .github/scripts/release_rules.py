import re
import subprocess
import sys

from packaging.version import Version

PRERELEASE_STAGES = {"alpha", "beta", "rc", "dev"}
STABLE_STAGES = {"stable", "post"}
RELEASE_STAGES = PRERELEASE_STAGES | STABLE_STAGES
CANDIDATE_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+rc[0-9]+")


def git_output(*args: str) -> str:
    return subprocess.check_output(["git", *args], encoding="utf-8").rstrip("\n")


def is_ancestor(ancestor: str, descendant: str = "HEAD") -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant], check=False
    )
    if result.returncode not in (0, 1):
        result.check_returncode()
    return result.returncode == 0


def trailers(key: str, *revisions: str):
    records = git_output(
        "log",
        "--topo-order",
        f"--format=%(trailers:key={key},unfold,separator=%x1f)",
        *revisions,
    )
    for record in records.splitlines():
        for trailer in reversed(record.split("\x1f")):
            if trailer:
                yield trailer.partition(":")[2].strip()


def stage_value(value: str) -> str:
    stage = value.lower()
    if stage not in RELEASE_STAGES:
        allowed = ", ".join(sorted(RELEASE_STAGES))
        raise SystemExit(f"Invalid Release-Stage {value!r}. Expected {allowed}.")
    return stage


def requested_stage(*revisions: str) -> str | None:
    value = next(trailers("Release-Stage", *revisions), None)
    return stage_value(value) if value is not None else None


def preview_tags() -> list[tuple[Version, str, str]]:
    # Each preview tag points to a release commit with the source commit as its parent.
    records = git_output(
        "tag", "--list", "v*", "--format=%(refname:strip=2)%09%(*parent)%09%(*subject)"
    )
    candidates = []
    for record in records.splitlines():
        tag, parent, subject = record.split("\t", 2)
        if subject == f"chore(release): publish {tag} from next":
            candidates.append((Version(tag), tag, parent))
    return sorted(candidates, reverse=True)


def validate_candidate(tag: str) -> None:
    if not CANDIDATE_TAG.fullmatch(tag):
        raise SystemExit(
            f"Invalid Release-Candidate {tag!r}. Expected a tag like v0.6.0rc1."
        )


def promotion_candidate(
    previous_tag: str | None, revision_range: str, current_version: Version
) -> Version | None:
    requested = next(
        trailers("Release-Candidate", "--first-parent", revision_range), None
    )
    if requested is not None:
        validate_candidate(requested)
        for version, tag, _ in preview_tags():
            if tag == requested:
                return version
        raise SystemExit(f"Release-Candidate {requested} was not built from next.")

    for version, tag, source in preview_tags():
        if (
            CANDIDATE_TAG.fullmatch(tag)
            and Version(version.base_version) > current_version
            and is_ancestor(source)
            and (previous_tag is None or not is_ancestor(source, previous_tag))
        ):
            return version
    return None


def validate_pull_request(target: str, source: str, revision_range: str) -> None:
    for value in trailers("Release-Stage", revision_range):
        stage = stage_value(value)
        if target == "next" and stage in STABLE_STAGES:
            raise SystemExit(f"Release-Stage: {stage} is published from main.")
        if target == "main" and source != "next" and stage in PRERELEASE_STAGES:
            raise SystemExit(f"Release-Stage: {stage} is published from next.")
    requested = list(trailers("Release-Candidate", revision_range))
    known_previews = {tag for _, tag, _ in preview_tags()} if requested else set()
    for tag in requested:
        validate_candidate(tag)
        if target == "next":
            raise SystemExit("Release-Candidate promotes a release to main.")
        if tag not in known_previews:
            raise SystemExit(f"Release-Candidate {tag} was not built from next.")


if __name__ == "__main__":
    validate_pull_request(*sys.argv[1:])
