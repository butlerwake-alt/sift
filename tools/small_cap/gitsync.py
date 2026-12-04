"""Optimistic-concurrency git publishing.

Each attempt resets the working tree to the remote branch tip, re-applies the (idempotent)
change, commits and pushes. A rejected push means another writer moved the branch, so the
loop starts over from the new tip. Nothing is force-pushed, and no other writer's commit is lost.
"""
from __future__ import annotations

import os
import random
import subprocess
import time
from pathlib import Path

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


class PushFailed(Exception):
    pass


def git(repo, *args, check=True, env=None):
    full_env = dict(os.environ)
    full_env.update(env or {})
    proc = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(repo), *args], capture_output=True, text=True, env=full_env)
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, proc.args, proc.stdout, proc.stderr)
    return proc


def bootstrap_branch(repo, remote: str, branch: str) -> bool:
    """Create an empty branch on the remote if it does not exist. Never touches the work tree."""
    if git(repo, "ls-remote", "--exit-code", "--heads", remote, branch, check=False).returncode == 0:
        return False
    env = {
        "GIT_AUTHOR_NAME": os.environ.get("SMALL_CAP_GIT_NAME", "github-actions[bot]"),
        "GIT_AUTHOR_EMAIL": os.environ.get("SMALL_CAP_GIT_EMAIL", "41898282+github-actions[bot]@users.noreply.github.com"),
    }
    env["GIT_COMMITTER_NAME"], env["GIT_COMMITTER_EMAIL"] = env["GIT_AUTHOR_NAME"], env["GIT_AUTHOR_EMAIL"]
    sha = git(repo, "commit-tree", EMPTY_TREE, "-m", f"Initialise {branch}", env=env).stdout.strip()
    git(repo, "push", remote, f"{sha}:refs/heads/{branch}")
    return True


def _identity_args():
    name = os.environ.get("SMALL_CAP_GIT_NAME")
    email = os.environ.get("SMALL_CAP_GIT_EMAIL")
    args = ["-c", "commit.gpgsign=false"]
    if name and email:
        args += ["-c", f"user.name={name}", "-c", f"user.email={email}"]
    return args


def sync_apply_push(repo, remote: str, branch: str, apply, message: str, paths: list[str], *,
                    max_attempts: int = 12, sleep=time.sleep):
    """apply() runs on a clean checkout of the remote tip and returns (result, changed).

    Returns (result, pushed_sha or None). Raises PushFailed when every attempt loses the race.
    """
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        git(repo, "fetch", "--quiet", remote, branch)
        git(repo, "reset", "--hard", "--quiet", "FETCH_HEAD")
        git(repo, "clean", "-fdq", "--", *paths)
        result, changed = apply()
        if not changed:
            return result, None
        git(repo, "add", "--", *paths)
        if git(repo, "diff", "--cached", "--quiet", check=False).returncode == 0:
            return result, None
        git(repo, *_identity_args(), "commit", "--quiet", "-m", message)
        proc = git(repo, "push", "--quiet", remote, f"HEAD:refs/heads/{branch}", check=False)
        if proc.returncode == 0:
            return result, git(repo, "rev-parse", "HEAD").stdout.strip()
        last_error = proc.stderr.strip()
        sleep(random.uniform(0.1, 0.6) * min(attempt, 4))
    raise PushFailed(f"could not push to {remote}/{branch} after {max_attempts} attempts: {last_error}")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Create the producer state branch on the remote if it is missing.")
    ap.add_argument("command", choices=["bootstrap"])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--branch", required=True)
    ns = ap.parse_args()
    print("created" if bootstrap_branch(ns.repo, ns.remote, ns.branch) else "exists")
