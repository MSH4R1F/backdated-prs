"""
GitHub CLI operations for creating repos and PRs.

Requires: gh CLI installed and authenticated
"""

import json
import subprocess
from dataclasses import dataclass
from typing import Optional


class GitHubError(Exception):
    """Raised when a GitHub operation fails."""
    pass


def run_gh(args: list, check: bool = True, timeout: int = 60) -> subprocess.CompletedProcess:
    """
    Run a gh CLI command.

    Args:
        args: Command arguments (without 'gh' prefix)
        check: Raise exception on non-zero exit
        timeout: Command timeout in seconds

    Returns:
        CompletedProcess instance

    Raises:
        GitHubError: If command fails and check=True
    """
    cmd = ["gh"] + args

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        if check and result.returncode != 0:
            error_msg = result.stderr.strip() if result.stderr else f"Exit code {result.returncode}"
            raise GitHubError(f"gh {args[0]} failed: {error_msg}")

        return result

    except FileNotFoundError:
        raise GitHubError("gh CLI not found. Install from: https://cli.github.com/")
    except subprocess.TimeoutExpired:
        raise GitHubError(f"gh {args[0]} timed out after {timeout}s")


def is_gh_authenticated() -> bool:
    """Check if gh CLI is authenticated."""
    result = run_gh(["auth", "status"], check=False)
    return result.returncode == 0


@dataclass
class PRResult:
    """Result of creating a PR."""
    number: int
    url: str


def create_pr(
    title: str,
    body: str,
    head: str,
    base: str,
    labels: Optional[list] = None,
) -> PRResult:
    """
    Create a GitHub PR.

    Args:
        title: PR title
        body: PR body/description
        head: Head branch name
        base: Base branch name
        labels: Optional list of labels

    Returns:
        PRResult with number and URL
    """
    args = [
        "pr", "create",
        "--title", title,
        "--body", body,
        "--head", head,
        "--base", base,
    ]

    if labels:
        for label in labels:
            args.extend(["--label", label])

    result = run_gh(args)

    # Parse URL from output
    url = result.stdout.strip()

    # Extract PR number from URL
    # Format: https://github.com/owner/repo/pull/123
    try:
        number = int(url.split("/")[-1])
    except (ValueError, IndexError):
        raise GitHubError(f"Could not parse PR number from: {url}")

    return PRResult(number=number, url=url)


def merge_pr(number: int, method: str = "merge") -> None:
    """
    Merge a PR.

    Args:
        number: PR number
        method: Merge method (merge, squash, rebase)
    """
    run_gh([
        "pr", "merge", str(number),
        f"--{method}",
        "--delete-branch",
    ])


def close_pr(number: int) -> None:
    """Close a PR without merging."""
    run_gh(["pr", "close", str(number)])


def create_repo(
    name: str,
    private: bool = True,
    description: Optional[str] = None,
) -> str:
    """
    Create a new GitHub repository.

    Args:
        name: Repository name (owner/repo format)
        private: Whether the repo should be private
        description: Optional repository description

    Returns:
        URL of created repository
    """
    args = ["repo", "create", name]

    if private:
        args.append("--private")
    else:
        args.append("--public")

    if description:
        args.extend(["--description", description])

    result = run_gh(args, timeout=120)
    return result.stdout.strip()


def repo_exists(name: str) -> bool:
    """Check if a repository exists."""
    result = run_gh(["repo", "view", name], check=False)
    return result.returncode == 0


def delete_repo(name: str, confirm: bool = True) -> None:
    """
    Delete a GitHub repository.

    Args:
        name: Repository name (owner/repo format)
        confirm: If False, skip confirmation (dangerous!)
    """
    args = ["repo", "delete", name]
    if not confirm:
        args.append("--yes")
    run_gh(args)


def get_repo_info(name: str) -> dict:
    """Get repository information."""
    result = run_gh(["repo", "view", name, "--json", "name,owner,url,defaultBranchRef"])
    return json.loads(result.stdout)
