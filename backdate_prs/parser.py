"""
Parser for PR and commit folder structures.

Expected folder structure:
    project/
    ├── config.yaml
    ├── base-tests/
    │   └── 01/
    │       ├── commit.yaml
    │       └── files/
    └── PR-001/
        ├── pr.yaml
        └── commits/
            └── 01/
                ├── commit.yaml
                └── files/
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple
import yaml


@dataclass
class FileEntry:
    """A file to be added or modified."""
    source_path: Path  # Absolute path in PR folder
    target_path: str   # Relative path in repository


@dataclass
class CommitData:
    """Data for a single commit."""
    message: str
    files: List[FileEntry] = field(default_factory=list)
    author_name: Optional[str] = None
    author_email: Optional[str] = None
    generated_date: Optional[datetime] = None


@dataclass
class BaseTestData:
    """Data for a base test commit (P2P test)."""
    id: str
    folder_path: Path
    message: str
    insert_after_sha: str  # Commit SHA to insert after
    files: List[FileEntry] = field(default_factory=list)
    author_name: Optional[str] = None
    author_email: Optional[str] = None


@dataclass
class PRData:
    """Data for a complete PR."""
    id: str
    folder_path: Path

    # PR metadata
    title: str
    description: str
    branch_name: str
    insert_after_sha: str  # Commit SHA to insert after
    include_commits: List[str] = field(default_factory=list)
    merge_date: str = ""
    labels: List[str] = field(default_factory=list)

    # Commits to add (new test files)
    commits: List[CommitData] = field(default_factory=list)

    # Parsed merge date
    merge_date_parsed: Optional[datetime] = None


def parse_pr_yaml(pr_yaml_path: Path) -> dict:
    """Parse pr.yaml file."""
    with open(pr_yaml_path, "r") as f:
        data = yaml.safe_load(f) or {}

    required = ["title", "description", "branch_name", "insert_after_sha", "merge_date"]
    for field_name in required:
        if field_name not in data:
            raise ValueError(f"pr.yaml missing required field: {field_name}")

    return data


def parse_commit_yaml(commit_yaml_path: Path) -> dict:
    """Parse commit.yaml file."""
    with open(commit_yaml_path, "r") as f:
        data = yaml.safe_load(f) or {}

    if "message" not in data:
        raise ValueError(f"commit.yaml missing required field: message")

    return data


def collect_files(files_dir: Path) -> List[FileEntry]:
    """
    Collect all files from a files/ directory.

    Args:
        files_dir: Path to files/ directory

    Returns:
        List of FileEntry with source and target paths
    """
    files = []

    if not files_dir.exists():
        return files

    for file_path in files_dir.rglob("*"):
        if file_path.is_file():
            # Target path is relative to files/
            target = str(file_path.relative_to(files_dir))
            files.append(FileEntry(source_path=file_path, target_path=target))

    return files


def parse_commit_folder(commit_path: Path) -> CommitData:
    """
    Parse a single commit folder.

    Args:
        commit_path: Path to commit folder (e.g., commits/01/)

    Returns:
        CommitData instance
    """
    commit_yaml = commit_path / "commit.yaml"
    if not commit_yaml.exists():
        raise FileNotFoundError(f"commit.yaml not found in {commit_path}")

    data = parse_commit_yaml(commit_yaml)
    files = collect_files(commit_path / "files")

    return CommitData(
        message=data["message"],
        files=files,
        author_name=data.get("author_name"),
        author_email=data.get("author_email"),
    )


def parse_pr_folder(pr_path: Path) -> PRData:
    """
    Parse a PR folder.

    Args:
        pr_path: Path to PR folder (e.g., PR-001/)

    Returns:
        PRData instance
    """
    pr_yaml = pr_path / "pr.yaml"
    if not pr_yaml.exists():
        raise FileNotFoundError(f"pr.yaml not found in {pr_path}")

    data = parse_pr_yaml(pr_yaml)

    # Parse merge date
    merge_date_parsed = None
    if data.get("merge_date"):
        try:
            merge_date_parsed = datetime.fromisoformat(
                data["merge_date"].replace("Z", "+00:00")
            )
        except ValueError:
            raise ValueError(f"Invalid merge_date format: {data['merge_date']}")

    # Parse commits
    commits = []
    commits_dir = pr_path / "commits"
    if commits_dir.exists():
        for commit_folder in sorted(commits_dir.iterdir()):
            if commit_folder.is_dir() and (commit_folder / "commit.yaml").exists():
                commits.append(parse_commit_folder(commit_folder))

    return PRData(
        id=pr_path.name,
        folder_path=pr_path,
        title=data["title"],
        description=data["description"],
        branch_name=data["branch_name"],
        insert_after_sha=data["insert_after_sha"],
        include_commits=data.get("include_commits", []),
        merge_date=data["merge_date"],
        labels=data.get("labels", []),
        commits=commits,
        merge_date_parsed=merge_date_parsed,
    )


def parse_base_test_folder(base_test_path: Path) -> BaseTestData:
    """
    Parse a base test folder.

    Args:
        base_test_path: Path to base test folder (e.g., base-tests/01/)

    Returns:
        BaseTestData instance
    """
    commit_yaml = base_test_path / "commit.yaml"
    if not commit_yaml.exists():
        raise FileNotFoundError(f"commit.yaml not found in {base_test_path}")

    with open(commit_yaml, "r") as f:
        data = yaml.safe_load(f) or {}

    if "message" not in data:
        raise ValueError(f"Base test commit.yaml missing: message")
    if "insert_after_sha" not in data:
        raise ValueError(f"Base test commit.yaml missing: insert_after_sha")

    files = collect_files(base_test_path / "files")

    return BaseTestData(
        id=base_test_path.name,
        folder_path=base_test_path,
        message=data["message"],
        insert_after_sha=data["insert_after_sha"],
        files=files,
        author_name=data.get("author_name"),
        author_email=data.get("author_email"),
    )


def parse_project(project_path: Path) -> Tuple[List[PRData], List[BaseTestData]]:
    """
    Parse all PRs and base tests in a project.

    Args:
        project_path: Path to project folder

    Returns:
        Tuple of (PRs, BaseTests)
    """
    prs = []
    base_tests = []

    # Parse PRs (folders starting with PR-)
    for item in sorted(project_path.iterdir()):
        if item.is_dir() and item.name.startswith("PR-"):
            try:
                prs.append(parse_pr_folder(item))
            except Exception as e:
                raise ValueError(f"Error parsing {item.name}: {e}")

    # Parse base tests
    base_tests_dir = project_path / "base-tests"
    if base_tests_dir.exists():
        for item in sorted(base_tests_dir.iterdir()):
            if item.is_dir() and (item / "commit.yaml").exists():
                try:
                    base_tests.append(parse_base_test_folder(item))
                except Exception as e:
                    raise ValueError(f"Error parsing base-tests/{item.name}: {e}")

    # Sort PRs by merge date
    prs.sort(key=lambda p: p.merge_date_parsed or datetime.min)

    return prs, base_tests


def get_all_pr_files(pr: PRData) -> List[FileEntry]:
    """Get all files from all commits in a PR."""
    files = []
    for commit in pr.commits:
        files.extend(commit.files)
    return files


def count_files(pr: PRData) -> int:
    """Count total files changed by a PR (including include_commits)."""
    # New files from commits folder
    new_file_count = sum(len(c.files) for c in pr.commits)
    # Files from include_commits will be counted separately using git
    return new_file_count
