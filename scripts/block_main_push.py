"""Pre-push guard: nothing is pushed to main (rule REP-01).

pre-commit runs this once per pushed ref and sets PRE_COMMIT_REMOTE_BRANCH to the target,
e.g. "refs/heads/main". It fails closed: an unset or empty target is blocked too.
"""

from __future__ import annotations

import os
import sys

PROTECTED = frozenset({"refs/heads/main", "main"})


def blocked_reason(remote_branch: str | None) -> str | None:
    """Return why the push is blocked, or None if it may go ahead."""
    target = (remote_branch or "").strip()
    if not target:
        return "push target is unknown (PRE_COMMIT_REMOTE_BRANCH is empty); refusing to push"
    if target in PROTECTED:
        return "pushing to main is blocked; push a branch and open a pull request"
    return None


if __name__ == "__main__":
    reason = blocked_reason(os.environ.get("PRE_COMMIT_REMOTE_BRANCH"))
    if reason:
        print(reason)
    sys.exit(1 if reason else 0)
