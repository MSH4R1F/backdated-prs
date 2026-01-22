"""
Project configuration loading and validation.

Each project folder must contain a config.yaml with:
- source_repo: URL of the source repository to clone
- new_repo: URL of the new repository to create/push to

Optional:
- base_branch: Branch to use as base (default: "main")
- default_author: Default author for new commits (test files)
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, List
import yaml


@dataclass
class AuthorConfig:
    """Author configuration for new commits."""
    name: str
    email: str


@dataclass
class ProjectConfig:
    """Configuration for a single project."""
    # Project identity
    name: str
    path: Path

    # Repository URLs
    source_repo: str
    new_repo: str

    # Git settings
    base_branch: str = "main"

    # Optional author for new commits (test files only)
    default_author: Optional[AuthorConfig] = None


def load_project_config(project_path: Path) -> ProjectConfig:
    """
    Load and validate project configuration from config.yaml.

    Args:
        project_path: Path to the project folder

    Returns:
        ProjectConfig instance

    Raises:
        FileNotFoundError: If config.yaml doesn't exist
        ValueError: If required fields are missing
    """
    config_file = project_path / "config.yaml"

    if not config_file.exists():
        raise FileNotFoundError(f"config.yaml not found in {project_path}")

    with open(config_file, "r") as f:
        data = yaml.safe_load(f) or {}

    # Validate required fields
    if "source_repo" not in data:
        raise ValueError(f"config.yaml missing required field: source_repo")
    if "new_repo" not in data:
        raise ValueError(f"config.yaml missing required field: new_repo")

    # Parse default author if present
    default_author = None
    if "default_author" in data:
        author_data = data["default_author"]
        if "name" in author_data and "email" in author_data:
            default_author = AuthorConfig(
                name=author_data["name"],
                email=author_data["email"],
            )

    return ProjectConfig(
        name=project_path.name,
        path=project_path,
        source_repo=data["source_repo"],
        new_repo=data["new_repo"],
        base_branch=data.get("base_branch", "main"),
        default_author=default_author,
    )


def discover_projects(projects_dir: Path) -> List[str]:
    """
    Discover all project folders in the projects directory.

    A valid project folder must contain a config.yaml file.

    Args:
        projects_dir: Root directory containing project folders

    Returns:
        List of project names (folder names)
    """
    projects = []

    if not projects_dir.exists():
        return projects

    for item in sorted(projects_dir.iterdir()):
        if item.is_dir() and (item / "config.yaml").exists():
            projects.append(item.name)

    return projects


def get_project_path(projects_dir: Path, project_name: str) -> Path:
    """
    Get the path to a project folder.

    Args:
        projects_dir: Root directory containing project folders
        project_name: Name of the project

    Returns:
        Path to the project folder

    Raises:
        FileNotFoundError: If project doesn't exist
    """
    project_path = projects_dir / project_name

    if not project_path.exists():
        raise FileNotFoundError(f"Project not found: {project_name}")

    if not (project_path / "config.yaml").exists():
        raise FileNotFoundError(
            f"Project {project_name} is missing config.yaml"
        )

    return project_path
