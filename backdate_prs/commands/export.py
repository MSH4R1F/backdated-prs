"""
Export command - creates a new GitHub repository with backdated PRs.

This command:
1. Runs the test command to validate PRs
2. Requires at least 5 valid PRs to proceed
3. Creates a new GitHub repository
4. Clones the source repo and repoints origin
5. Applies all PRs with proper backdating
6. Pushes to the new repository
"""

import shutil
import tempfile
from pathlib import Path
from typing import Optional
import logging

from ..config import load_project_config, get_project_path, ProjectConfig
from ..parser import parse_project, PRData, BaseTestData
from ..git_ops import (
    clone, checkout, checkout_force, create_branch, delete_branch,
    hard_reset, clean, fetch, pull, push, force_push,
    get_current_sha, get_commit_message, get_commit_author_date,
    cherry_pick, stage_all, has_staged_changes, create_commit,
    commit_exists, rebase_onto, remove_remote, add_remote,
    copy_files_to_repo, get_changed_files,
)
from ..github_ops import (
    is_gh_authenticated, create_repo, repo_exists,
    create_pr, merge_pr, close_pr,
)
from ..test_runners import analyze_f2p_p2p, preflight_check

from .test import run_test as run_test_command, generate_commit_dates

logger = logging.getLogger(__name__)

MIN_VALID_PRS = 5


def process_base_tests(
    base_tests: list[BaseTestData],
    config: ProjectConfig,
    repo_path: Path,
    verbose: bool = False,
) -> tuple[bool, str]:
    """
    Process base test commits (P2P tests).

    Returns:
        Tuple of (success, error_message)
    """
    if not base_tests:
        return True, ""

    print(f"\nProcessing {len(base_tests)} base test(s)...")

    for bt in base_tests:
        if verbose:
            print(f"  Adding base test: {bt.id}")

        # Use SHA directly
        insert_sha = bt.insert_after_sha

        if not commit_exists(insert_sha, cwd=repo_path):
            return False, f"Base test {bt.id}: insert_after_sha not found: {insert_sha}"

        # Save current state
        saved_sha = get_current_sha(cwd=repo_path)

        # Reset to insert point
        checkout_force(config.base_branch, cwd=repo_path)
        hard_reset(insert_sha, cwd=repo_path)

        # Copy files
        if bt.files:
            files_to_copy = [(f.source_path, f.target_path) for f in bt.files]
            copy_files_to_repo(files_to_copy, repo_path)

        stage_all(cwd=repo_path)

        if not has_staged_changes(cwd=repo_path):
            if verbose:
                print(f"    No changes for base test {bt.id}")
            hard_reset(saved_sha, cwd=repo_path)
            continue

        # Determine author
        author_name = bt.author_name or (config.default_author.name if config.default_author else None)
        author_email = bt.author_email or (config.default_author.email if config.default_author else None)

        # Commit
        insert_date = get_commit_author_date(insert_sha, cwd=repo_path)
        # Add 30-60 minutes to insert date
        from datetime import datetime, timedelta
        import random
        base_date = datetime.fromisoformat(insert_date.replace("Z", "+00:00"))
        commit_date = base_date + timedelta(minutes=30 + random.random() * 30)

        create_commit(
            message=bt.message,
            author_date=commit_date.isoformat(),
            author_name=author_name,
            author_email=author_email,
            cwd=repo_path,
        )

        new_sha = get_current_sha(cwd=repo_path)

        # Rebase remaining commits
        if saved_sha != insert_sha:
            temp_branch = f"temp-base-test-{bt.id}"
            checkout(saved_sha, cwd=repo_path)
            create_branch(temp_branch, cwd=repo_path)

            success = rebase_onto(new_sha, insert_sha, temp_branch, cwd=repo_path)
            if not success:
                delete_branch(temp_branch, force=True, cwd=repo_path)
                return False, f"Base test {bt.id}: rebase conflict"

            checkout(config.base_branch, cwd=repo_path)
            hard_reset(temp_branch, cwd=repo_path)
            delete_branch(temp_branch, force=True, cwd=repo_path)

        if verbose:
            print(f"    Added base test commit")

    return True, ""


def process_single_pr(
    pr: PRData,
    config: ProjectConfig,
    repo_path: Path,
    remote: str = "origin",
    verbose: bool = False,
) -> tuple[bool, Optional[str], Optional[str]]:
    """
    Process a single PR - create branch, commits, PR, merge.

    Returns:
        Tuple of (success, pr_url, error_message)
    """
    if verbose:
        print(f"  Processing {pr.id}: {pr.title}")

    branch_name = pr.branch_name
    base_branch = config.base_branch

    try:
        # Use SHA directly
        insert_sha = pr.insert_after_sha

        if not commit_exists(insert_sha, cwd=repo_path):
            return False, None, f"insert_after_sha not found: {insert_sha}"

        # Save current state
        saved_sha = get_current_sha(cwd=repo_path)

        # Reset base branch to insert point
        checkout(base_branch, cwd=repo_path)
        hard_reset(insert_sha, cwd=repo_path)

        # Force push rewound base
        force_push(remote, base_branch, cwd=repo_path)

        # Create feature branch
        create_branch(branch_name, cwd=repo_path)

        # Generate commit dates
        total_commits = len(pr.include_commits) + len(pr.commits)
        commit_dates = generate_commit_dates(total_commits, pr.merge_date_parsed)

        # Cherry-pick include_commits (preserving original authors)
        for i, sha in enumerate(pr.include_commits):
            if not commit_exists(sha, cwd=repo_path):
                return False, None, f"Referenced commit not found: {sha}"

            success = cherry_pick(sha, author_date=commit_dates[i], cwd=repo_path)
            if not success:
                checkout(base_branch, cwd=repo_path)
                hard_reset(saved_sha, cwd=repo_path)
                delete_branch(branch_name, force=True, cwd=repo_path)
                return False, None, f"Cherry-pick conflict: {sha}"

        # Add new commits (test files)
        for i, commit in enumerate(pr.commits):
            if commit.files:
                files_to_copy = [(f.source_path, f.target_path) for f in commit.files]
                copy_files_to_repo(files_to_copy, repo_path)

            stage_all(cwd=repo_path)

            if has_staged_changes(cwd=repo_path):
                author_name = commit.author_name or (config.default_author.name if config.default_author else None)
                author_email = commit.author_email or (config.default_author.email if config.default_author else None)

                date_idx = len(pr.include_commits) + i
                create_commit(
                    message=commit.message,
                    author_date=commit_dates[date_idx] if date_idx < len(commit_dates) else None,
                    author_name=author_name,
                    author_email=author_email,
                    cwd=repo_path,
                )

        # Push feature branch
        push(remote, branch_name, cwd=repo_path)

        # Create GitHub PR
        pr_result = create_pr(
            title=pr.title,
            body=pr.description,
            head=branch_name,
            base=base_branch,
            labels=pr.labels,
        )

        if verbose:
            print(f"    Created PR #{pr_result.number}: {pr_result.url}")

        # Merge PR
        merge_pr(pr_result.number)

        if verbose:
            print(f"    Merged PR #{pr_result.number}")

        # Pull merged changes
        feature_tip = get_current_sha(cwd=repo_path)
        checkout(base_branch, cwd=repo_path)
        pull(remote, base_branch, cwd=repo_path)

        new_base_sha = get_current_sha(cwd=repo_path)

        # Rebase remaining commits
        if saved_sha != insert_sha:
            if verbose:
                print(f"    Rebasing commits...")

            temp_branch = f"temp-rebase-{pr.id}"
            checkout(saved_sha, cwd=repo_path)
            create_branch(temp_branch, cwd=repo_path)

            success = rebase_onto(new_base_sha, insert_sha, temp_branch, cwd=repo_path)
            if not success:
                # Conflict - close PR and restore
                if verbose:
                    print(f"    Rebase conflict, skipping PR")
                delete_branch(temp_branch, force=True, cwd=repo_path)
                checkout(base_branch, cwd=repo_path)
                hard_reset(saved_sha, cwd=repo_path)
                force_push(remote, base_branch, cwd=repo_path)
                return False, pr_result.url, "Rebase conflict"

            checkout(base_branch, cwd=repo_path)
            hard_reset(temp_branch, cwd=repo_path)
            delete_branch(temp_branch, force=True, cwd=repo_path)

        # Force push final state
        force_push(remote, base_branch, cwd=repo_path)

        # Cleanup feature branch
        try:
            delete_branch(branch_name, force=True, cwd=repo_path)
        except:
            pass

        return True, pr_result.url, None

    except Exception as e:
        return False, None, str(e)


def run_export(
    projects_dir: Path,
    project_name: str,
    verbose: bool = False,
) -> bool:
    """
    Export a project to a new GitHub repository.

    Args:
        projects_dir: Directory containing projects
        project_name: Name of project to export
        verbose: Enable verbose output

    Returns:
        True if export succeeds, False otherwise
    """
    # Set up logging
    if verbose:
        logging.basicConfig(level=logging.INFO)
    else:
        logging.basicConfig(level=logging.WARNING)

    print(f"\n{'='*60}")
    print(f"  Exporting project: {project_name}")
    print(f"{'='*60}\n")

    # Check gh authentication
    if not is_gh_authenticated():
        print("ERROR: GitHub CLI not authenticated. Run: gh auth login")
        return False

    # Load project config
    project_path = get_project_path(projects_dir, project_name)
    config = load_project_config(project_path)

    print(f"Source repo: {config.source_repo}")
    print(f"Target repo: {config.new_repo}")
    print()

    # Step 1: Run full F2P/P2P tests (Bug 3 fix)
    print("Step 1: Running F2P/P2P tests...")
    print("-" * 40)

    # Import here to avoid circular imports
    from .test import run_test_and_get_results

    test_results = run_test_and_get_results(
        projects_dir=projects_dir,
        project_name=project_name,
        verbose=verbose,
    )

    if test_results is None:
        print("ERROR: Test run failed.")
        return False

    # Check we have enough valid PRs
    valid_count = test_results.valid_prs
    total_prs = test_results.total_prs

    print(f"\nTest Results: {valid_count}/{total_prs} PRs valid")

    if valid_count < MIN_VALID_PRS:
        print(f"\nERROR: Need at least {MIN_VALID_PRS} valid PRs, found {valid_count}")
        return False

    print(f"Tests passed! Proceeding with export...")

    # Re-parse for export (test already validated everything)
    prs, base_tests = parse_project(project_path)

    # Step 2: Create new repository
    print(f"\nStep 2: Creating repository {config.new_repo}...")
    print("-" * 40)

    if repo_exists(config.new_repo):
        print(f"ERROR: Repository already exists: {config.new_repo}")
        print("Please delete it first or use a different name.")
        return False

    try:
        repo_url = create_repo(config.new_repo, private=True)
        print(f"Created: {repo_url}")
    except Exception as e:
        print(f"ERROR: Failed to create repository: {e}")
        return False

    # Step 3: Clone source and repoint
    print(f"\nStep 3: Cloning source repository...")
    print("-" * 40)

    work_dir = tempfile.mkdtemp(prefix="backdate-export-")
    repo_path = Path(work_dir) / "repo"

    try:
        clone(config.source_repo, repo_path)

        # Repoint origin to new repo
        remove_remote("origin", cwd=repo_path)
        add_remote("origin", config.new_repo, cwd=repo_path)

        # Push initial state
        print("Pushing initial state...")
        push("origin", config.base_branch, cwd=repo_path)

        # Step 4: Process base tests
        if base_tests:
            print(f"\nStep 4: Processing {len(base_tests)} base test(s)...")
            print("-" * 40)

            success, error = process_base_tests(base_tests, config, repo_path, verbose)
            if not success:
                print(f"ERROR: {error}")
                return False

            force_push("origin", config.base_branch, cwd=repo_path)

        # Step 5: Process PRs
        print(f"\nStep 5: Processing {len(prs)} PR(s)...")
        print("-" * 40)

        successful = 0
        failed = 0

        for i, pr in enumerate(prs):
            print(f"\n[{i+1}/{len(prs)}] {pr.id}: {pr.title}")

            success, pr_url, error = process_single_pr(pr, config, repo_path, "origin", verbose)

            if success:
                successful += 1
                print(f"  SUCCESS: {pr_url}")
            else:
                failed += 1
                print(f"  FAILED: {error}")

        # Summary
        print(f"\n{'='*60}")
        print("  Export Complete")
        print(f"{'='*60}\n")

        print(f"Repository: {config.new_repo}")
        print(f"PRs created: {successful}")
        print(f"PRs failed: {failed}")

        if failed > 0:
            print("\nWARNING: Some PRs failed. Check the repository.")
            return False

        print("\nSUCCESS! Repository is ready.")
        return True

    except Exception as e:
        print(f"\nERROR: Export failed: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return False

    finally:
        print(f"\nCleaning up {work_dir}...")
        shutil.rmtree(work_dir, ignore_errors=True)
