"""
Git operations for the backdate-prs tool.

All operations work on the current working directory unless a repo_path is specified.
"""

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple


class GitError(Exception):
    """Raised when a git operation fails."""
    pass


def run_git(
    args: List[str],
    cwd: Optional[Path] = None,
    check: bool = True,
    capture: bool = True,
    timeout: int = 120,
) -> subprocess.CompletedProcess:
    """
    Run a git command.

    Args:
        args: Git command arguments (without 'git' prefix)
        cwd: Working directory
        check: Raise exception on non-zero exit
        capture: Capture stdout/stderr
        timeout: Command timeout in seconds

    Returns:
        CompletedProcess instance

    Raises:
        GitError: If command fails and check=True
    """
    cmd = ["git"] + args

    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=capture,
            text=True,
            timeout=timeout,
        )

        if check and result.returncode != 0:
            error_msg = result.stderr.strip() if result.stderr else f"Exit code {result.returncode}"
            raise GitError(f"git {args[0]} failed: {error_msg}")

        return result

    except subprocess.TimeoutExpired:
        raise GitError(f"git {args[0]} timed out after {timeout}s")


def clone(url: str, dest: Path, depth: Optional[int] = None) -> None:
    """Clone a repository."""
    args = ["clone"]
    if depth:
        args.extend(["--depth", str(depth)])
    args.extend([url, str(dest)])
    run_git(args, timeout=600)


def checkout(ref: str, cwd: Optional[Path] = None) -> None:
    """Checkout a branch or commit."""
    run_git(["checkout", ref], cwd=cwd)


def checkout_force(ref: str, cwd: Optional[Path] = None) -> None:
    """Force checkout a branch or commit (discards local changes)."""
    run_git(["checkout", "--force", ref], cwd=cwd)


def create_branch(name: str, cwd: Optional[Path] = None) -> None:
    """Create and checkout a new branch."""
    run_git(["checkout", "-b", name], cwd=cwd)


def delete_branch(name: str, force: bool = False, cwd: Optional[Path] = None) -> None:
    """Delete a local branch."""
    flag = "-D" if force else "-d"
    run_git(["branch", flag, name], cwd=cwd, check=False)


def delete_remote_branch(remote: str, branch: str, cwd: Optional[Path] = None) -> None:
    """Delete a remote branch."""
    run_git(["push", remote, "--delete", branch], cwd=cwd, check=False)


def hard_reset(ref: str, cwd: Optional[Path] = None) -> None:
    """Hard reset to a ref."""
    run_git(["reset", "--hard", ref], cwd=cwd)


def clean(cwd: Optional[Path] = None) -> None:
    """Clean untracked files and directories."""
    run_git(["clean", "-fd"], cwd=cwd)


def fetch(remote: str = "origin", ref: Optional[str] = None, cwd: Optional[Path] = None) -> None:
    """Fetch from remote."""
    args = ["fetch", remote]
    if ref:
        args.append(ref)
    run_git(args, cwd=cwd, timeout=300)


def pull(remote: str, branch: str, cwd: Optional[Path] = None) -> None:
    """Pull from remote."""
    run_git(["pull", remote, branch], cwd=cwd)


def push(remote: str, branch: str, cwd: Optional[Path] = None) -> None:
    """Push to remote."""
    run_git(["push", "-u", remote, branch], cwd=cwd, timeout=300)


def force_push(remote: str, branch: str, cwd: Optional[Path] = None) -> None:
    """Force push to remote."""
    run_git(["push", "--force", remote, branch], cwd=cwd, timeout=300)


def get_current_sha(cwd: Optional[Path] = None) -> str:
    """Get the current HEAD SHA."""
    result = run_git(["rev-parse", "HEAD"], cwd=cwd)
    return result.stdout.strip()


def get_commit_message(sha: str, cwd: Optional[Path] = None) -> str:
    """Get the commit message for a SHA."""
    result = run_git(["log", "-1", "--format=%s", sha], cwd=cwd)
    return result.stdout.strip()


def get_commit_author_date(sha: str, cwd: Optional[Path] = None) -> str:
    """Get the author date for a commit (ISO 8601)."""
    result = run_git(["log", "-1", "--format=%aI", sha], cwd=cwd)
    return result.stdout.strip()


def commit_exists(sha: str, cwd: Optional[Path] = None) -> bool:
    """Check if a commit exists."""
    result = run_git(["cat-file", "-t", sha], cwd=cwd, check=False)
    return result.returncode == 0 and result.stdout.strip() == "commit"


def find_commit_by_message(message: str, cwd: Optional[Path] = None) -> Optional[str]:
    """Find a commit by its message (exact match)."""
    result = run_git(
        ["log", "--all", "--format=%H", f"--grep=^{message}$", "--fixed-strings"],
        cwd=cwd,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return None

    # Return first match
    shas = result.stdout.strip().split("\n")
    return shas[0] if shas else None


def find_commit_by_message_and_date(
    message: str,
    date: Optional[str] = None,
    cwd: Optional[Path] = None,
) -> Optional[str]:
    """
    Find a commit by message and optionally date for disambiguation.

    Args:
        message: Exact commit message to match
        date: Optional ISO 8601 date to disambiguate multiple matches
        cwd: Repository path

    Returns:
        SHA of matching commit or None
    """
    result = run_git(
        ["log", "--all", "--format=%H %aI", f"--grep=^{message}$", "--fixed-strings"],
        cwd=cwd,
        check=False,
    )

    if result.returncode != 0 or not result.stdout.strip():
        return None

    lines = result.stdout.strip().split("\n")

    if not date:
        # Return first match
        return lines[0].split()[0] if lines else None

    # Find match with closest date
    for line in lines:
        parts = line.split(maxsplit=1)
        if len(parts) == 2:
            sha, commit_date = parts
            if commit_date.startswith(date[:10]):  # Compare date part
                return sha

    # Fallback to first match
    return lines[0].split()[0] if lines else None


def stage_all(cwd: Optional[Path] = None) -> None:
    """Stage all changes."""
    run_git(["add", "-A"], cwd=cwd)


def has_staged_changes(cwd: Optional[Path] = None) -> bool:
    """Check if there are staged changes."""
    result = run_git(["diff", "--cached", "--quiet"], cwd=cwd, check=False)
    return result.returncode != 0


def is_working_directory_clean(cwd: Optional[Path] = None) -> bool:
    """Check if working directory is clean."""
    result = run_git(["status", "--porcelain"], cwd=cwd)
    return not result.stdout.strip()


def create_commit(
    message: str,
    author_date: Optional[str] = None,
    committer_date: Optional[str] = None,
    author_name: Optional[str] = None,
    author_email: Optional[str] = None,
    cwd: Optional[Path] = None,
) -> str:
    """
    Create a commit with optional backdated timestamps.

    Args:
        message: Commit message
        author_date: ISO 8601 date for author
        committer_date: ISO 8601 date for committer (defaults to author_date)
        author_name: Author name (uses git config if not specified)
        author_email: Author email (uses git config if not specified)
        cwd: Repository path

    Returns:
        SHA of created commit
    """
    env = os.environ.copy()

    if author_date:
        env["GIT_AUTHOR_DATE"] = author_date
        env["GIT_COMMITTER_DATE"] = committer_date or author_date

    args = ["commit", "-m", message]

    if author_name and author_email:
        args.extend(["--author", f"{author_name} <{author_email}>"])

    subprocess.run(
        ["git"] + args,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    return get_current_sha(cwd)


def cherry_pick(
    sha: str,
    author_date: Optional[str] = None,
    cwd: Optional[Path] = None,
) -> bool:
    """
    Cherry-pick a commit, preserving the original author.

    Args:
        sha: Commit SHA to cherry-pick
        author_date: Optional date to use for committer timestamp
        cwd: Repository path

    Returns:
        True if successful, False if conflict
    """
    # First, cherry-pick without committing
    result = run_git(["cherry-pick", "--no-commit", sha], cwd=cwd, check=False)

    if result.returncode != 0:
        # Conflict - abort
        run_git(["cherry-pick", "--abort"], cwd=cwd, check=False)
        return False

    # Commit with original authorship preserved
    env = os.environ.copy()
    if author_date:
        env["GIT_COMMITTER_DATE"] = author_date

    # Use -C to copy the original commit's message and authorship
    subprocess.run(
        ["git", "commit", "-C", sha],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    return True


def rebase_onto(
    new_base: str,
    old_base: str,
    branch: str,
    cwd: Optional[Path] = None,
) -> bool:
    """
    Rebase commits from old_base to branch onto new_base.

    git rebase --onto new_base old_base branch

    Args:
        new_base: New base commit
        old_base: Old base commit (exclusive)
        branch: Branch to rebase
        cwd: Repository path

    Returns:
        True if successful, False if conflict
    """
    result = run_git(
        ["rebase", "--onto", new_base, old_base, branch],
        cwd=cwd,
        check=False,
    )

    if result.returncode != 0:
        run_git(["rebase", "--abort"], cwd=cwd, check=False)
        return False

    return True


def get_changed_files(base_sha: str, head_sha: str, cwd: Optional[Path] = None) -> List[str]:
    """Get list of files changed between two commits."""
    result = run_git(
        ["diff", "--name-only", f"{base_sha}...{head_sha}"],
        cwd=cwd,
        check=False,
    )

    if result.returncode != 0 or not result.stdout.strip():
        return []

    return [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]


def get_new_files(base_sha: str, head_sha: str, cwd: Optional[Path] = None) -> List[str]:
    """Get list of newly added files between two commits."""
    result = run_git(
        ["diff", "--name-only", "--diff-filter=A", f"{base_sha}...{head_sha}"],
        cwd=cwd,
        check=False,
    )

    if result.returncode != 0 or not result.stdout.strip():
        return []

    return [f.strip() for f in result.stdout.strip().split("\n") if f.strip()]


def copy_files_to_repo(files: List[Tuple[Path, str]], cwd: Path) -> None:
    """
    Copy files to the repository.

    Args:
        files: List of (source_path, target_relative_path) tuples
        cwd: Repository path
    """
    for source, target in files:
        dest = cwd / target
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)


def get_remote_url(remote: str = "origin", cwd: Optional[Path] = None) -> Optional[str]:
    """Get the URL of a remote."""
    result = run_git(["remote", "get-url", remote], cwd=cwd, check=False)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def set_remote_url(remote: str, url: str, cwd: Optional[Path] = None) -> None:
    """Set the URL of a remote."""
    run_git(["remote", "set-url", remote, url], cwd=cwd)


def remove_remote(remote: str, cwd: Optional[Path] = None) -> None:
    """Remove a remote."""
    run_git(["remote", "remove", remote], cwd=cwd, check=False)


def add_remote(remote: str, url: str, cwd: Optional[Path] = None) -> None:
    """Add a new remote."""
    run_git(["remote", "add", remote, url], cwd=cwd)


def get_default_branch(cwd: Optional[Path] = None) -> str:
    """Get the default branch name."""
    result = run_git(
        ["symbolic-ref", "refs/remotes/origin/HEAD", "--short"],
        cwd=cwd,
        check=False,
    )

    if result.returncode == 0 and result.stdout.strip():
        return result.stdout.strip().replace("origin/", "")

    return "main"


def checkout_files_from_commit(sha: str, files: List[str], cwd: Optional[Path] = None) -> None:
    """Checkout specific files from a commit."""
    if not files:
        return
    run_git(["checkout", sha, "--"] + files, cwd=cwd)
