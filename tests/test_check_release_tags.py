#!/usr/bin/env python3
"""The release tag check (scripts/check_release_tags.py), which CI runs on the
real tags. Here it runs on throwaway repositories, so each case shows the
check failing on the break it guards. No network."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check_release_tags", ROOT / "scripts" / "check_release_tags.py"
)
check_release_tags = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_release_tags)
tags_off_branch = check_release_tags.tags_off_branch

ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(cwd: Path, message: str) -> str:
    (cwd / "file.txt").write_text(message)
    git(cwd, "add", "file.txt")
    git(cwd, "commit", "--quiet", "-m", message)
    return git(cwd, "rev-parse", "HEAD")


def repo(tmp: str) -> Path:
    """A repository with master at a release commit, tagged v1.0.0."""
    path = Path(tmp)
    git(path, "init", "--quiet", "--initial-branch=master")
    commit(path, "first release")
    git(path, "tag", "-a", "v1.0.0", "-m", "v1.0.0")
    return path


def test_passes_when_every_release_tag_is_on_master() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = repo(tmp)
        commit(path, "second release")
        git(path, "tag", "v1.1.0")
        assert tags_off_branch(path, "master", {}) == []


def test_fails_a_tag_on_a_branch_head_master_never_merged() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = repo(tmp)
        git(path, "checkout", "--quiet", "-b", "claude/fix")
        head = commit(path, "branch head")
        git(path, "tag", "-a", "v1.0.1", "-m", "v1.0.1")
        git(path, "checkout", "--quiet", "master")
        # The squash merge: the same change, as a different commit.
        commit(path, "branch head (#1)")
        assert tags_off_branch(path, "master", {}) == [("v1.0.1", head)]


def test_allows_a_known_tag_only_at_its_recorded_commit() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = repo(tmp)
        git(path, "checkout", "--quiet", "-b", "old")
        old = commit(path, "old branch")
        git(path, "tag", "v0.9.0")
        assert tags_off_branch(path, "master", {"v0.9.0": old}) == []
        other = commit(path, "moved")
        git(path, "tag", "-f", "v0.9.0", other)
        assert tags_off_branch(path, "master", {"v0.9.0": old}) == [("v0.9.0", other)]


def test_a_missing_branch_fails_rather_than_passes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            tags_off_branch(repo(tmp), "origin/master", {})
        except ValueError:
            return
        raise AssertionError("a missing branch passed")


def test_knows_only_the_two_tags_off_master_before_the_check() -> None:
    # Adding a tag here needs Nathaniel's agreement in the PR.
    assert sorted(check_release_tags.KNOWN_OFF_MASTER) == ["v1.142.0", "v1.97.0"]


def main() -> int:
    tests = [
        value for name, value in sorted(globals().items()) if name.startswith("test_")
    ]
    for test in tests:
        test()
    print(f"check-release-tags: {len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
