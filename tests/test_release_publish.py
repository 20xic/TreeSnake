import importlib.util
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/release_publish.py"
REPO = "owner/treesnake"


@pytest.fixture
def publisher():
    spec = importlib.util.spec_from_file_location("release_publish", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def artifacts(tmp_path, publisher):
    for asset in publisher.ASSETS:
        path = tmp_path / asset / asset
        path.parent.mkdir()
        path.write_bytes(b"binary")
    return tmp_path


def release(tag, *, draft=False, prerelease=False, assets=()):
    return {
        "tag_name": tag,
        "draft": draft,
        "prerelease": prerelease,
        "assets": list(assets),
    }


def asset(name, *, state="uploaded", size=6):
    return {"name": name, "state": state, "size": size}


def test_retry_resumes_incomplete_draft_before_publishing(
    publisher, artifacts, monkeypatch
):
    tag = "v0.6.1"
    existing = release(
        tag,
        draft=True,
        assets=[
            asset("treesnake.exe"),
            asset("treesnake-macos", state="starter", size=0),
        ],
    )
    upload_error = subprocess.CalledProcessError(1, "gh release upload")
    gh = Mock(side_effect=[json.dumps([[existing]]), upload_error])
    monkeypatch.setattr(publisher, "gh", gh)
    with pytest.raises(subprocess.CalledProcessError):
        publisher.publish(tag, False, artifacts, REPO)
    assert gh.call_count == 2

    gh.reset_mock(side_effect=True)
    gh.side_effect = [json.dumps([[existing]]), "", ""]
    publisher.publish(tag, False, artifacts, REPO)
    assert gh.call_args_list[1].args == (
        "release",
        "upload",
        tag,
        "--clobber",
        str(artifacts / "treesnake-macos/treesnake-macos"),
        str(artifacts / "treesnake-linux/treesnake-linux"),
    )
    assert gh.call_args_list[2].args == (
        "release",
        "edit",
        tag,
        "--draft=false",
        "--latest=true",
    )


def test_retry_leaves_complete_release_alone(publisher, artifacts, monkeypatch):
    tag = "v0.6.1"
    existing = release(tag, assets=[asset(name, size=20) for name in publisher.ASSETS])
    gh = Mock(return_value=json.dumps([[existing]]))
    monkeypatch.setattr(publisher, "gh", gh)
    publisher.publish(tag, False, artifacts, REPO)
    assert gh.call_count == 1


@pytest.mark.parametrize(
    ("tag", "is_preview", "latest"),
    [
        ("v0.6.0", False, "false"),
        ("v0.6.0.post10", False, "true"),
        ("v0.7.0rc1", True, "false"),
    ],
)
def test_latest_considers_all_published_stable_versions(
    publisher, artifacts, monkeypatch, tag, is_preview, latest
):
    pages = [
        [release("v0.7.0b1", prerelease=True), release("v0.8.0", draft=True)],
        [release("v0.6.0.post2"), release("v0.5.1.1")],
    ]
    gh = Mock(side_effect=[json.dumps(pages), "", "", ""])
    monkeypatch.setattr(publisher, "gh", gh)
    publisher.publish(tag, is_preview, artifacts, REPO)

    create = gh.call_args_list[1].args
    assert create[:5] == ("release", "create", tag, "--verify-tag", "--draft")
    assert ("--prerelease" in create) is is_preview
    assert gh.call_args.args == (
        "release",
        "edit",
        tag,
        "--draft=false",
        f"--latest={latest}",
    )


def test_publish_fails_before_creating_release_if_binary_is_missing(
    publisher, artifacts, monkeypatch
):
    (artifacts / "treesnake.exe/treesnake.exe").unlink()
    gh = Mock()
    monkeypatch.setattr(publisher, "gh", gh)
    with pytest.raises(SystemExit, match="Missing or empty release artifact"):
        publisher.publish("v0.6.0", False, artifacts, REPO)
    gh.assert_not_called()
