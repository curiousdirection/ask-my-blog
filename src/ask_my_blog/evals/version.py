"""The version of the code that an eval run measures."""

import subprocess


def git_version() -> str | None:
    """The current commit, with "+changes" when files other than results are not committed.

    None when this is not a git checkout.
    """
    try:
        commit = _git("rev-parse", "--short=12", "HEAD")
        # A new result file does not change what the next run measures.
        changes = _git("status", "--porcelain", "--", ":/", ":(top,exclude)results")
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{commit}+changes" if changes else commit


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
