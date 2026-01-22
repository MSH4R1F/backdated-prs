"""
List command - shows available projects.
"""

from pathlib import Path

from ..config import discover_projects, load_project_config


def run_list(projects_dir: Path) -> None:
    """
    List all available projects.

    Args:
        projects_dir: Directory containing project folders
    """
    projects = discover_projects(projects_dir)

    if not projects:
        print(f"No projects found in {projects_dir}")
        print("\nTo create a project, add a folder with config.yaml:")
        print(f"  {projects_dir}/<project-name>/config.yaml")
        return

    print(f"Projects in {projects_dir}:\n")

    for project_name in projects:
        project_path = projects_dir / project_name
        try:
            config = load_project_config(project_path)

            # Count PRs
            pr_count = len(list(project_path.glob("PR-*")))

            # Count base tests
            base_tests_dir = project_path / "base-tests"
            base_test_count = 0
            if base_tests_dir.exists():
                base_test_count = len([
                    d for d in base_tests_dir.iterdir()
                    if d.is_dir() and (d / "commit.yaml").exists()
                ])

            print(f"  {project_name}")
            print(f"    Source: {config.source_repo}")
            print(f"    Target: {config.new_repo}")
            print(f"    PRs: {pr_count}, Base tests: {base_test_count}")
            print()

        except Exception as e:
            print(f"  {project_name}")
            print(f"    Error: {e}")
            print()
