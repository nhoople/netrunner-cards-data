#!/usr/bin/env python3
"""Release tags on master: every `v*` tag must point at a commit that master
contains. A tag on a pull request's branch head, not on the squash commit
that merged it, ships data master never reviewed or kept (engine v1.148.5
did, and leaked hidden ids). CI's `validate` job runs this on every push and
pull request.

    python3 scripts/check_release_tags.py [--branch origin/master]

Exits 1 and names each tag master does not contain. The two tags in
KNOWN_OFF_MASTER predate this check; each is allowed only while it still
points at the commit recorded here, and the list may only shrink.

The engine's scripts/check-release-tags.mjs (engine #1116) is the model: the
same rule and the same message, in this repo's language.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Tag -> the commit it points at, for tags off master before this check.
# The meta repo's .claude/skills/sync/off-branch-tags.txt lists the same two.
KNOWN_OFF_MASTER = {
    # Tagged on the PR head; master's squash merge 6bb960e4 has the same tree.
    "v1.142.0": "7cd0bc89ec5fbe1df5ac6612a14f3980d1c65750",
    # Tagged on the PR head; master's f02924e4 has the same data and differs
    # only in README.md.
    "v1.97.0": "753a63c1766faed793aee6a84d0bafc01e948457",
}

MESSAGE = (
    "Tag a release only on the squash commit that merged its pull request, "
    "after the REST API shows it merged. Release tags are protected: the "
    "release-tags ruleset blocks deleting or moving one, so a wrong tag stays. "
    "Ask Nathaniel. If master has the same tree under another commit, list the "
    "tag as known here and in the meta repo's .claude/skills/sync/off-branch-tags.txt "
    "with that commit; otherwise tag the merge commit as the next patch version "
    "(docs/git-hygiene.md in the meta repo)."
)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
    )


def tags_off_branch(
    cwd: Path, branch: str, known: dict[str, str] | None = None
) -> list[tuple[str, str]]:
    """Each `v*` tag whose commit `branch` does not contain, as (tag, commit),
    other than a `known` tag still at its recorded commit. Raises when
    `branch` does not exist, so a missing branch never passes."""
    if known is None:
        known = KNOWN_OFF_MASTER
    if _git(cwd, "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}").returncode:
        raise ValueError(f"no branch {branch!r} in {cwd}")
    refs = _git(
        cwd,
        "for-each-ref",
        "--format=%(refname:short) %(*objectname) %(objectname)",
        "refs/tags/v*",
    )
    if refs.returncode:
        raise RuntimeError(refs.stderr)
    off = []
    for line in refs.stdout.splitlines():
        # An annotated tag's commit is %(*objectname); a lightweight one's is
        # %(objectname), and its %(*objectname) is empty.
        tag, *ids = line.split()
        if not ids:
            continue
        commit = ids[0]
        if known.get(tag) == commit:
            continue
        if _git(cwd, "merge-base", "--is-ancestor", commit, branch).returncode:
            off.append((tag, commit))
    return off


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Release tags on master.")
    parser.add_argument("--branch", default="origin/master")
    args = parser.parse_args(argv)
    off = tags_off_branch(ROOT, args.branch)
    if off:
        print(f"Release tag(s) not on {args.branch}:", file=sys.stderr)
        for tag, commit in off:
            print(f"  {tag} -> {commit[:12]}", file=sys.stderr)
        print(f"\n{MESSAGE}", file=sys.stderr)
        return 1
    count = len(_git(ROOT, "tag", "--list", "v*").stdout.split())
    print(
        f"{count} release tags, all on {args.branch} (or known since before this check)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
