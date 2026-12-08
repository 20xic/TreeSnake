import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".github/scripts"


def command(repo, env, *args, error=None):
    result = subprocess.run(
        args, cwd=repo, env=env, capture_output=True, encoding="utf-8"
    )
    if error is None:
        assert result.returncode == 0, f"{args}\n{result.stdout}\n{result.stderr}"
    else:
        assert result.returncode != 0 and error in result.stderr, result
    return result.stdout.strip()


def git(repo, env, *args):
    return command(repo, env, "git", *args)


def commit(repo, env, message):
    git(repo, env, "commit", "--allow-empty", "-m", message)


def script(repo, env, filename, *args, error=None):
    return command(
        repo, env, sys.executable, str(SCRIPTS / filename), *args, error=error
    )


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "UV_OFFLINE": "1",
        "UV_CACHE_DIR": str(tmp_path / "uv-cache"),
        "UV_PYTHON": sys.executable,
    }
    git(folder, env, "init", "-b", "main")
    git(folder, env, "config", "user.name", "Release Test")
    git(folder, env, "config", "user.email", "test@example.com")
    (folder / "pyproject.toml").write_text(
        '[project]\nname = "treesnake"\nversion = "0.5.3"\n'
        'requires-python = ">=3.12,<3.15"\n\n'
        '[tool.commitizen]\nname = "cz_conventional_commits"\n'
        'version_provider = "pep621"\ntag_format = "v$version"\n',
        encoding="utf-8",
    )
    (folder / "CHANGELOG.md").write_text(
        "# Changelog\n\n## v0.5.3 (2026-09-20)\n", encoding="utf-8"
    )
    git(folder, env, "add", "pyproject.toml", "CHANGELOG.md")
    commit(folder, env, "chore: initial setup")
    git(folder, env, "tag", "-a", "v0.5.3", "-m", "Initial release")
    git(folder, env, "update-ref", "refs/remotes/origin/main", "HEAD")
    return folder, env


def preview_tag(folder, env, tag):
    git(folder, env, "checkout", "--detach")
    commit(folder, env, f"chore(release): publish {tag} from next")
    git(folder, env, "tag", "-a", tag, "-m", "Preview release")
    git(folder, env, "switch", "next")


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("fix: protect output", "0.5.4"),
        ("feat: add output", "0.6.0"),
        ("feat!: replace output", "1.0.0"),
        ("refactor(scan)!: replace output", "1.0.0"),
        ("refactor: replace output\n\nBREAKING CHANGE: new output format", "1.0.0"),
    ],
)
def test_next_builds_dev_and_main_uses_separate_stable_version(repo, message, expected):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, message)
    preview = script(folder, env, "release_preview.py")
    assert preview == f"{expected}.dev1"
    preview_tag(folder, env, f"v{preview}")
    assert script(folder, env, "release_preview.py") == preview

    git(folder, env, "switch", "main")
    git(folder, env, "merge", "--no-ff", "next", "-m", "Merge branch 'next'")
    assert script(folder, env, "release_increment.py", "0.5.3") == expected


def test_next_builds_only_for_new_changes_or_an_explicit_stage(repo):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "docs: add an example")
    assert script(folder, env, "release_preview.py") == ""
    commit(folder, env, "fix: protect output")
    assert script(folder, env, "release_preview.py") == "0.5.4.dev1"
    preview_tag(folder, env, "v0.5.4.dev1")
    commit(folder, env, "chore: tidy the project")
    commit(folder, env, "refactor(scan): extract the pipeline")
    assert script(folder, env, "release_preview.py") == ""
    commit(folder, env, "fix: handle another output path")
    assert script(folder, env, "release_preview.py") == "0.5.4.dev2"


def test_refactor_can_request_a_preview_and_still_bumps_main(repo):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "refactor: extract the pipeline")
    assert script(folder, env, "release_preview.py") == ""

    commit(folder, env, "chore: request a preview\n\nRelease-Stage: alpha")
    assert script(folder, env, "release_preview.py") == "0.5.4a1"

    git(folder, env, "switch", "main")
    git(folder, env, "merge", "--no-ff", "next", "-m", "Merge branch 'next'")
    assert script(folder, env, "release_increment.py", "0.5.3") == "0.5.4"


def test_next_does_not_build_again_for_updates_already_on_main(repo):
    folder, env = repo
    commit(folder, env, "fix: patch stable output")
    git(folder, env, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "docs: update the example")
    assert script(folder, env, "release_preview.py") == ""


def test_stage_trailers_promote_dev_builds_and_allow_subsequent_dev_builds(repo):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "fix: protect output")
    preview_tag(folder, env, "v0.5.4.dev1")

    for message, version in [
        ("fix: share first alpha\n\nRelease-Stage: alpha", "0.5.4a1"),
        ("fix: fix a regression", "0.5.4a2.dev1"),
        ("fix: cover more output cases", "0.5.4a2.dev2"),
        ("chore: prepare next alpha\n\nRelease-Stage: alpha", "0.5.4a2"),
        ("chore: mark beta\n\nRelease-Stage: beta", "0.5.4b1"),
        ("chore: mark candidate\n\nRelease-Stage: rc", "0.5.4rc1"),
        ("fix: fix a candidate issue", "0.5.4rc2.dev1"),
        ("chore: mark second candidate\n\nRelease-Stage: rc", "0.5.4rc2"),
    ]:
        commit(folder, env, message)
        assert script(folder, env, "release_preview.py") == version
        preview_tag(folder, env, f"v{version}")


def test_next_uses_new_base_when_larger_change_is_added(repo):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "fix: protect output")
    preview_tag(folder, env, "v0.5.4.dev1")
    commit(folder, env, "feat: add output")
    assert script(folder, env, "release_preview.py") == "0.6.0.dev1"
    preview_tag(folder, env, "v0.6.0.dev1")
    commit(folder, env, "fix!: change the output contract")
    assert script(folder, env, "release_preview.py") == "1.0.0.dev1"


def test_breaking_change_raises_target_and_promotes_matching_candidate(repo):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "feat: add output\n\nRelease-Stage: alpha")
    assert script(folder, env, "release_preview.py") == "0.6.0a1"
    preview_tag(folder, env, "v0.6.0a1")

    commit(folder, env, "feat!: change the output interface\n\nRelease-Stage: rc")
    assert script(folder, env, "release_preview.py") == "1.0.0rc1"
    preview_tag(folder, env, "v1.0.0rc1")
    git(folder, env, "switch", "main")
    git(folder, env, "merge", "--no-ff", "next", "-m", "feat: promote output")
    assert script(folder, env, "release_increment.py", "0.5.3") == "1.0.0"


@pytest.mark.parametrize("squash", [False, True])
def test_main_rejects_candidate_with_wrong_base_version(repo, squash):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "feat: add output\n\nRelease-Stage: rc")
    preview_tag(folder, env, "v0.6.0rc1")
    git(folder, env, "switch", "main")
    if squash:
        commit(folder, env, "feat!: promote output\n\nRelease-Candidate: v0.6.0rc1")
    else:
        git(folder, env, "merge", "--no-ff", "next", "-m", "feat!: promote output")
    script(
        folder,
        env,
        "release_increment.py",
        "0.5.3",
        error="Candidate v0.6.0rc1 cannot be promoted as v1.0.0",
    )


def test_main_accepts_candidate_in_squash_message(repo):
    folder, env = repo
    git(folder, env, "switch", "-c", "next")
    commit(folder, env, "feat: add output\n\nRelease-Stage: rc")
    preview_tag(folder, env, "v0.6.0rc1")
    git(folder, env, "switch", "main")
    commit(folder, env, "feat: promote output\n\nRelease-Candidate: v0.6.0rc1")
    assert script(folder, env, "release_increment.py", "0.5.3") == "0.6.0"


@pytest.mark.parametrize(
    "change", ["fix: correct output", "feat: add output", "feat!: change output"]
)
def test_post_cannot_override_a_conventional_bump(repo, change):
    folder, env = repo
    commit(folder, env, change)
    commit(folder, env, "chore: refresh artifacts\n\nRelease-Stage: post")
    script(
        folder,
        env,
        "release_increment.py",
        "0.5.3",
        error="Release-Stage: post conflicts",
    )


def test_post_still_works_for_release_artifacts(repo):
    folder, env = repo
    commit(folder, env, "chore: refresh artifacts\n\nRelease-Stage: post")
    assert script(folder, env, "release_increment.py", "0.5.3") == "0.5.3.post1"


def test_pr_checks_mistyping_even_when_a_newer_trailer_is_valid(repo):
    folder, env = repo
    commit(folder, env, "feat: add output\n\nRelease-Stage: alhpa")
    commit(folder, env, "chore: second step\n\nRelease-Stage: beta")
    script(
        folder,
        env,
        "release_rules.py",
        "next",
        "feature",
        "v0.5.3..HEAD",
        error="Invalid Release-Stage 'alhpa'",
    )


def test_main_pr_allows_preview_history_from_next_only(repo):
    folder, env = repo
    commit(folder, env, "feat: add output\n\nRelease-Stage: rc")
    script(
        folder,
        env,
        "release_rules.py",
        "main",
        "feature",
        "v0.5.3..HEAD",
        error="is published from next",
    )
    script(folder, env, "release_rules.py", "main", "next", "v0.5.3..HEAD")
    script(folder, env, "release_rules.py", "next", "feature", "v0.5.3..HEAD")


def test_squash_pr_requires_an_existing_candidate_tag(repo):
    folder, env = repo
    commit(folder, env, "feat: promote output\n\nRelease-Candidate: v0.6.0rc1")
    script(
        folder,
        env,
        "release_rules.py",
        "main",
        "next",
        "v0.5.3..HEAD",
        error="was not built from next",
    )


@pytest.mark.skipif(sys.platform != "linux", reason="The release job runs on Ubuntu")
def test_main_retry_recovers_the_exact_tagged_commit(repo, tmp_path):
    folder, env = repo
    commit(folder, env, "fix: first change")
    source = git(folder, env, "rev-parse", "HEAD")
    commit(folder, env, "chore(release): bump version 0.5.3 → 0.5.4")
    release_ref = git(folder, env, "rev-parse", "HEAD")
    git(folder, env, "tag", "-a", "v0.5.4", "-m", "Release")
    git(folder, env, "checkout", "--detach", source)
    output = tmp_path / "github-output"
    env.update(GITHUB_OUTPUT=str(output), GITHUB_REF_NAME="main")
    command(folder, env, "bash", str(SCRIPTS / "release_tag.sh"))
    assert output.read_text(encoding="utf-8").splitlines() == [
        f"ref={release_ref}",
        "tag=v0.5.4",
        "prerelease=false",
    ]


@pytest.mark.skipif(sys.platform != "linux", reason="The release job runs on Ubuntu")
@pytest.mark.parametrize("advance", ["before planning", "during push"])
def test_main_skips_superseded_release_without_leaving_remote_tag(
    repo, tmp_path, advance
):
    folder, env = repo
    remote = tmp_path / "remote.git"
    command(tmp_path, env, "git", "clone", "--bare", str(folder), str(remote))
    git(folder, env, "remote", "add", "origin", str(remote))
    commit(folder, env, "fix: first change")
    git(folder, env, "push", "origin", "main")

    newer = tmp_path / "newer"
    command(tmp_path, env, "git", "clone", str(remote), str(newer))
    git(newer, env, "config", "user.name", "Release Test")
    git(newer, env, "config", "user.email", "test@example.com")
    commit(newer, env, "docs: next push")
    newer_ref = git(newer, env, "rev-parse", "HEAD")
    if advance == "before planning":
        git(newer, env, "push", "origin", "main")
    else:
        # Model a push landing just after the initial origin/main check.
        wrapper = tmp_path / "bin"
        wrapper.mkdir()
        git_wrapper = wrapper / "git"
        git_wrapper.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = push ] && [ "$2" = --atomic ]; then\n'
            '  "$REAL_GIT" -C "$NEWER_CLONE" push origin main || exit\n'
            "fi\n"
            'exec "$REAL_GIT" "$@"\n',
            encoding="utf-8",
        )
        git_wrapper.chmod(0o755)
        env.update(
            REAL_GIT=shutil.which("git"),
            NEWER_CLONE=str(newer),
            PATH=f"{wrapper}{os.pathsep}{env['PATH']}",
        )

    # Reuse the test environment for Commitizen instead of installing packages.
    wrapper = tmp_path / "uv-bin"
    wrapper.mkdir()
    uv_wrapper = wrapper / "uv"
    uv_wrapper.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = run ] && [ "$2" = --locked ] && [ "$3" = python ]; then\n'
        "  shift 3\n"
        '  exec "$TEST_PYTHON" "$@"\n'
        "fi\n"
        'exec "$REAL_UV" "$@"\n',
        encoding="utf-8",
    )
    uv_wrapper.chmod(0o755)
    output = tmp_path / "github-output"
    output.touch()
    env.update(
        GITHUB_OUTPUT=str(output),
        GITHUB_REF_NAME="main",
        TEST_PYTHON=sys.executable,
        REAL_UV=shutil.which("uv"),
        PATH=f"{wrapper}{os.pathsep}{env['PATH']}",
    )
    shutil.copytree(SCRIPTS, folder / ".github/scripts")
    result = command(folder, env, "bash", str(SCRIPTS / "release_tag.sh"))
    assert "because origin/main advanced" in result
    assert output.read_text(encoding="utf-8") == ""
    assert git(remote, env, "rev-parse", "refs/heads/main") == newer_ref
    assert git(remote, env, "tag", "--list", "v0.5.4") == ""


def test_builds_tagged_dev_versions_without_publishing_a_github_release():
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")
    )
    assert workflow["jobs"]["build"]["if"] == "needs.bump.outputs.tag != ''"
    assert workflow["jobs"]["release"]["if"] == (
        "needs.bump.outputs.tag != '' && !contains(needs.bump.outputs.tag, '.dev')"
    )
