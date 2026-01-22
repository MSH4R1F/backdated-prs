#!/usr/bin/env python3
"""
Backdate PRs Tool - CLI Entry Point

Commands:
    test    - Test PRs in a temporary clone with F2P/P2P validation
    export  - Export PRs to a new GitHub repository (requires 5+ passing PRs)
    list    - List available projects
"""

import argparse
import sys
from pathlib import Path

from .commands.test import run_test
from .commands.export import run_export
from .commands.list import run_list


def main():
    parser = argparse.ArgumentParser(
        prog="backdate-prs",
        description="Create backdated PRs with F2P/P2P test validation",
    )
    parser.add_argument(
        "--projects-dir",
        type=Path,
        default=Path("./projects"),
        help="Directory containing project folders (default: ./projects)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose output",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Test command
    test_parser = subparsers.add_parser(
        "test",
        help="Test PRs in a temporary clone with F2P/P2P validation",
    )
    test_parser.add_argument(
        "--project",
        required=True,
        help="Project name (folder name under projects-dir)",
    )

    # Export command
    export_parser = subparsers.add_parser(
        "export",
        help="Export PRs to a new GitHub repository",
    )
    export_parser.add_argument(
        "--project",
        required=True,
        help="Project name (folder name under projects-dir)",
    )

    # List command
    subparsers.add_parser(
        "list",
        help="List available projects",
    )

    args = parser.parse_args()

    # Resolve projects directory
    projects_dir = args.projects_dir.resolve()
    if not projects_dir.exists():
        print(f"Error: Projects directory not found: {projects_dir}", file=sys.stderr)
        sys.exit(1)

    # Dispatch to command
    try:
        if args.command == "test":
            success = run_test(
                projects_dir=projects_dir,
                project_name=args.project,
                verbose=args.verbose,
            )
            sys.exit(0 if success else 1)

        elif args.command == "export":
            success = run_export(
                projects_dir=projects_dir,
                project_name=args.project,
                verbose=args.verbose,
            )
            sys.exit(0 if success else 1)

        elif args.command == "list":
            run_list(projects_dir=projects_dir)
            sys.exit(0)

    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
