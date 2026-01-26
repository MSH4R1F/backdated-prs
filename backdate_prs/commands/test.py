"""
Test command - validates PRs with F2P/P2P testing in a temporary clone.

This command:
1. Clones the source repository to a temp directory
2. For each PR, simulates applying it and runs F2P/P2P tests
3. Validates file counts, content, and other SWE-Bench+ criteria
4. Checks for Dockerfile and attempts build
5. Reports results
6. Cleans up the temp directory
"""

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple
import logging
import re

# Validation constants (matching repo_evaluator)
MIN_TEST_FILES = 1
MAX_TEST_FILES = 15
MAX_NON_TEST_FILES = 100
MAX_CODE_FILES = 50
MIN_TOTAL_FILES = 6  # "hard" difficulty requirement
MIN_CODE_CHANGES = 1
MIN_DESCRIPTION_WORDS = 10
MAX_DESCRIPTION_WORDS = 6000

# Test file patterns
TEST_PATH_PATTERNS = ["/test/", "/tests/", "/__tests__/", "/spec/", "/specs/"]
TEST_FILE_PATTERNS = [".test.", ".spec.", "_test.", "test_", "_spec.", "Test."]

# Config/non-code file patterns
CONFIG_EXTENSIONS = [
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".config",
    ".md", ".markdown", ".rst", ".txt", ".lock", ".gitignore", ".env",
    ".prettierrc", ".eslintrc", ".babelrc", ".editorconfig",
]

from ..config import load_project_config, get_project_path, ProjectConfig
from ..parser import parse_project, PRData, BaseTestData
from ..git_ops import (
    clone, checkout, checkout_force, create_branch, delete_branch,
    hard_reset, clean, get_current_sha, get_commit_message,
    get_commit_author_date, cherry_pick, stage_all, has_staged_changes,
    create_commit, get_changed_files, copy_files_to_repo, commit_exists,
    rebase_onto,
)
from ..test_runners import analyze_f2p_p2p, preflight_check, F2PP2PResult

logger = logging.getLogger(__name__)


def is_test_file(filepath: str) -> bool:
    """Check if a file is a test file based on path/name patterns."""
    filepath_lower = filepath.lower()

    # Check path patterns
    for pattern in TEST_PATH_PATTERNS:
        if pattern in filepath_lower:
            return True

    # Check filename patterns
    filename = filepath.split("/")[-1].lower()
    for pattern in TEST_FILE_PATTERNS:
        if pattern.lower() in filename:
            return True

    return False


def is_config_file(filepath: str) -> bool:
    """Check if a file is a config/non-code file."""
    filepath_lower = filepath.lower()
    for ext in CONFIG_EXTENSIONS:
        if filepath_lower.endswith(ext):
            return True
    return False


def is_english_content(text: str) -> bool:
    """Check if text is mostly English (>=90% ASCII)."""
    if not text:
        return True
    ascii_count = sum(1 for c in text if ord(c) < 128)
    return (ascii_count / len(text)) >= 0.9


def count_words(text: str) -> int:
    """Count words in text."""
    if not text:
        return 0
    return len(text.split())


def validate_pr_content(pr) -> Tuple[bool, Optional[str]]:
    """
    Validate PR content meets SWE-Bench+ criteria.

    Returns:
        Tuple of (is_valid, rejection_reason)
    """
    # Check description word count
    word_count = count_words(pr.description)
    if word_count < MIN_DESCRIPTION_WORDS:
        return False, f"description_too_short:{word_count}_words"
    if word_count > MAX_DESCRIPTION_WORDS:
        return False, f"description_too_long:{word_count}_words"

    # Check English content (title + description)
    combined_text = f"{pr.title} {pr.description}"
    if not is_english_content(combined_text):
        return False, "content_not_in_english"

    return True, None


def validate_pr_files(changed_files: List[str]) -> Tuple[bool, Optional[str], dict]:
    """
    Validate PR file counts meet SWE-Bench+ criteria.

    Returns:
        Tuple of (is_valid, rejection_reason, file_stats)
    """
    test_files = [f for f in changed_files if is_test_file(f)]
    non_test_files = [f for f in changed_files if not is_test_file(f)]
    code_files = [f for f in non_test_files if not is_config_file(f)]

    stats = {
        "total": len(changed_files),
        "test_files": len(test_files),
        "non_test_files": len(non_test_files),
        "code_files": len(code_files),
    }

    # Check minimum test files
    if len(test_files) < MIN_TEST_FILES:
        return False, "fewer_than_min_test_files", stats

    # Check maximum test files
    if len(test_files) > MAX_TEST_FILES:
        return False, f"too_many_test_files:{len(test_files)}", stats

    # Check maximum non-test files
    if len(non_test_files) > MAX_NON_TEST_FILES:
        return False, f"too_many_non_test_files:{len(non_test_files)}", stats

    # Check total files (hard difficulty)
    if len(changed_files) < MIN_TOTAL_FILES:
        return False, f"difficulty_not_hard:{len(changed_files)}_files", stats

    # Check maximum code files
    if len(code_files) > MAX_CODE_FILES:
        return False, f"too_many_code_files:{len(code_files)}", stats

    return True, None, stats


def apply_base_tests(
    base_tests: list,
    config,
    repo_path: Path,
    verbose: bool = False,
) -> tuple[bool, str, str]:
    """
    Apply base test commits to the repository.

    Returns:
        Tuple of (success, error_message, final_sha)
    """
    if not base_tests:
        return True, "", get_current_sha(cwd=repo_path)

    if verbose:
        print(f"  Applying {len(base_tests)} base test(s)...")

    for bt in base_tests:
        # Use SHA directly
        insert_sha = bt.insert_after_sha

        if not commit_exists(insert_sha, cwd=repo_path):
            return False, f"Base test {bt.id}: insert_after_sha not found: {insert_sha}", ""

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

        # Commit with date after insert point
        insert_date = get_commit_author_date(insert_sha, cwd=repo_path)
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

        # Rebase remaining commits on top
        if saved_sha != insert_sha:
            temp_branch = f"temp-base-test-{bt.id}"
            checkout(saved_sha, cwd=repo_path)
            create_branch(temp_branch, cwd=repo_path)

            success = rebase_onto(new_sha, insert_sha, temp_branch, cwd=repo_path)
            if not success:
                delete_branch(temp_branch, force=True, cwd=repo_path)
                return False, f"Base test {bt.id}: rebase conflict", ""

            checkout(config.base_branch, cwd=repo_path)
            hard_reset(temp_branch, cwd=repo_path)
            delete_branch(temp_branch, force=True, cwd=repo_path)

        if verbose:
            print(f"    Applied base test: {bt.id}")

    final_sha = get_current_sha(cwd=repo_path)
    return True, "", final_sha


@dataclass
class PRTestResult:
    """Result of testing a single PR."""
    pr_id: str
    pr_title: str
    success: bool
    f2p_count: int = 0
    p2p_count: int = 0
    verdict: str = ""
    error: Optional[str] = None
    skipped: bool = False
    skip_reason: Optional[str] = None


@dataclass
class TestResults:
    """Overall test results."""
    project_name: str
    total_prs: int
    valid_prs: int
    failed_prs: int
    skipped_prs: int
    pr_results: List[PRTestResult]
    docker_exists: bool = False
    docker_builds: bool = False
    docker_error: Optional[str] = None


def generate_commit_dates(num_commits: int, merge_date) -> List[str]:
    """Generate backdated commit dates 30-60 min before merge."""
    from datetime import timedelta
    import random

    dates = []
    window_start = merge_date - timedelta(hours=1)
    window_end = merge_date - timedelta(minutes=30)
    window_seconds = (window_end - window_start).total_seconds()

    for _ in range(num_commits):
        offset = random.random() * window_seconds
        date = window_start + timedelta(seconds=offset)
        dates.append(date.isoformat())

    return sorted(dates)


def simulate_pr_application(
    pr: PRData,
    config: ProjectConfig,
    repo_path: Path,
    verbose: bool = False,
) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Simulate applying a PR to get base_sha and head_sha.

    Returns:
        Tuple of (base_sha, head_sha, error) - error is set if failed
    """
    try:
        # Use SHA directly
        base_sha = pr.insert_after_sha

        if not commit_exists(base_sha, cwd=repo_path):
            return None, None, f"insert_after_sha not found: {base_sha}"

        # Create a temp branch for this PR
        branch_name = f"test-{pr.id}-{base_sha[:8]}"

        # Checkout base commit
        checkout_force(base_sha, cwd=repo_path)
        clean(cwd=repo_path)
        create_branch(branch_name, cwd=repo_path)

        # Cherry-pick include_commits
        if pr.include_commits:
            commit_dates = generate_commit_dates(
                len(pr.include_commits) + len(pr.commits),
                pr.merge_date_parsed,
            )

            for i, sha in enumerate(pr.include_commits):
                if not commit_exists(sha, cwd=repo_path):
                    delete_branch(branch_name, force=True, cwd=repo_path)
                    return None, None, f"Referenced commit not found: {sha}"

                success = cherry_pick(sha, author_date=commit_dates[i], cwd=repo_path)
                if not success:
                    delete_branch(branch_name, force=True, cwd=repo_path)
                    return None, None, f"Cherry-pick conflict for: {sha}"

        # Apply new commits (test files)
        for i, commit in enumerate(pr.commits):
            if commit.files:
                files_to_copy = [(f.source_path, f.target_path) for f in commit.files]
                copy_files_to_repo(files_to_copy, repo_path)

            stage_all(cwd=repo_path)

            if has_staged_changes(cwd=repo_path):
                # Determine author
                author_name = commit.author_name or (
                    config.default_author.name if config.default_author else None
                )
                author_email = commit.author_email or (
                    config.default_author.email if config.default_author else None
                )

                date_idx = len(pr.include_commits) + i
                commit_date = generate_commit_dates(1, pr.merge_date_parsed)[0] if pr.merge_date_parsed else None

                create_commit(
                    message=commit.message,
                    author_date=commit_date,
                    author_name=author_name,
                    author_email=author_email,
                    cwd=repo_path,
                )

        head_sha = get_current_sha(cwd=repo_path)

        # Clean up branch (but stay at head_sha)
        checkout_force(head_sha, cwd=repo_path)
        delete_branch(branch_name, force=True, cwd=repo_path)

        return base_sha, head_sha, None

    except Exception as e:
        return None, None, str(e)


def test_single_pr(
    pr: PRData,
    config: ProjectConfig,
    repo_path: Path,
    verbose: bool = False,
) -> PRTestResult:
    """Test a single PR with F2P/P2P analysis."""
    if verbose:
        print(f"  Testing {pr.id}: {pr.title}")

    # Simulate PR application to get base/head SHAs
    base_sha, head_sha, error = simulate_pr_application(pr, config, repo_path, verbose)

    if error:
        return PRTestResult(
            pr_id=pr.id,
            pr_title=pr.title,
            success=False,
            error=error,
        )

    if verbose:
        print(f"    Base: {base_sha[:8]}, Head: {head_sha[:8]}")

    # Get changed files
    changed_files = get_changed_files(base_sha, head_sha, cwd=repo_path)

    if verbose:
        print(f"    Changed files: {len(changed_files)}")

    # Validate PR content (description, English)
    content_valid, content_reason = validate_pr_content(pr)
    if not content_valid:
        return PRTestResult(
            pr_id=pr.id,
            pr_title=pr.title,
            success=False,
            verdict=f"REJECTED:{content_reason}",
            error=content_reason,
        )

    # Validate file counts
    files_valid, files_reason, file_stats = validate_pr_files(changed_files)
    if not files_valid:
        return PRTestResult(
            pr_id=pr.id,
            pr_title=pr.title,
            success=False,
            verdict=f"REJECTED:{files_reason}",
            error=f"{files_reason} (test:{file_stats['test_files']}, non-test:{file_stats['non_test_files']}, total:{file_stats['total']})",
        )

    # Run F2P/P2P analysis
    try:
        result = analyze_f2p_p2p(
            repo_path=str(repo_path),
            base_sha=base_sha,
            head_sha=head_sha,
            pr_number=int(pr.id.replace("PR-", "")) if pr.id.startswith("PR-") else 0,
            pr_title=pr.title,
        )

        return PRTestResult(
            pr_id=pr.id,
            pr_title=pr.title,
            success=result.success,
            f2p_count=len(result.f2p_tests),
            p2p_count=len(result.p2p_tests),
            verdict=result.verdict,
            error=result.error,
        )

    except Exception as e:
        return PRTestResult(
            pr_id=pr.id,
            pr_title=pr.title,
            success=False,
            error=str(e),
        )


def check_docker(repo_path: Path, verbose: bool = False) -> tuple[bool, bool, Optional[str]]:
    """
    Check for Dockerfile and attempt build.

    Returns:
        Tuple of (dockerfile_exists, build_succeeds, error_message)
    """
    dockerfile = repo_path / "Dockerfile"

    if not dockerfile.exists():
        return False, False, None

    if verbose:
        print("  Found Dockerfile, attempting build...")

    try:
        result = subprocess.run(
            ["docker", "build", "-t", "backdate-test-image", "."],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=600,  # 10 minute timeout
        )

        if result.returncode == 0:
            # Clean up test image
            subprocess.run(
                ["docker", "rmi", "backdate-test-image"],
                capture_output=True,
                timeout=30,
            )
            return True, True, None
        else:
            return True, False, result.stderr[:500] if result.stderr else "Build failed"

    except FileNotFoundError:
        return True, False, "Docker not installed"
    except subprocess.TimeoutExpired:
        return True, False, "Docker build timed out"
    except Exception as e:
        return True, False, str(e)


def run_test_and_get_results(
    projects_dir: Path,
    project_name: str,
    verbose: bool = False,
) -> Optional[TestResults]:
    """
    Run tests for a project and return detailed results.

    Args:
        projects_dir: Directory containing projects
        project_name: Name of project to test
        verbose: Enable verbose output

    Returns:
        TestResults object or None if failed
    """
    # Set up logging
    if verbose:
        logging.basicConfig(level=logging.INFO)
    else:
        logging.basicConfig(level=logging.WARNING)

    print(f"\n{'='*60}")
    print(f"  Testing project: {project_name}")
    print(f"{'='*60}\n")

    # Load project config
    project_path = get_project_path(projects_dir, project_name)
    config = load_project_config(project_path)

    print(f"Source repo: {config.source_repo}")
    print(f"Target repo: {config.new_repo}")
    print()

    # Parse PRs and base tests
    prs, base_tests = parse_project(project_path)

    if not prs:
        print("No PRs found in project.")
        return None

    print(f"Found {len(prs)} PR(s), {len(base_tests)} base test(s)")

    # Preflight check - detect test runner
    print("\nPreflight check...")
    # We'll do this after cloning

    # Clone to temp directory
    temp_dir = tempfile.mkdtemp(prefix="backdate-test-")
    repo_path = Path(temp_dir) / "repo"

    try:
        print(f"\nCloning {config.source_repo}...")
        clone(config.source_repo, repo_path)
        print(f"  Cloned to: {temp_dir}")

        # Preflight check
        check = preflight_check(str(repo_path))
        if check["detected"]:
            print(f"  Detected: {check['detected'].get('framework', 'unknown')} ({check['detected'].get('language', 'unknown')})")

        if not check["can_run"]:
            print("\nCannot run tests:")
            for blocker in check["blockers"]:
                print(f"  - {blocker['message']}")
                if "install_hint" in blocker:
                    print(f"    Hint: {blocker['install_hint']}")
            return None

        if check["warnings"]:
            print("\nWarnings:")
            for warning in check["warnings"]:
                print(f"  - {warning['message']}")

        # Apply base-tests first (Bug 1 fix)
        if base_tests:
            print(f"\n{'='*60}")
            print("  Applying Base Tests")
            print(f"{'='*60}\n")

            success, error, base_state_sha = apply_base_tests(
                base_tests, config, repo_path, verbose
            )
            if not success:
                print(f"ERROR: Failed to apply base tests: {error}")
                return None

            print(f"  Base tests applied. State SHA: {base_state_sha[:12]}")
        else:
            base_state_sha = get_current_sha(cwd=repo_path)

        # Test each PR
        print(f"\n{'='*60}")
        print("  Testing PRs")
        print(f"{'='*60}\n")

        pr_results = []
        for pr in prs:
            result = test_single_pr(pr, config, repo_path, verbose)
            pr_results.append(result)

            # Reset repo state to base-tests state for next PR (Bug 2 fix)
            checkout_force(config.base_branch, cwd=repo_path)
            clean(cwd=repo_path)
            hard_reset(base_state_sha, cwd=repo_path)

        # Check Docker
        print("\nChecking Docker...")
        docker_exists, docker_builds, docker_error = check_docker(repo_path, verbose)

        # Build results
        results = TestResults(
            project_name=project_name,
            total_prs=len(prs),
            valid_prs=sum(1 for r in pr_results if r.verdict == "VALID"),
            failed_prs=sum(1 for r in pr_results if not r.success and not r.skipped),
            skipped_prs=sum(1 for r in pr_results if r.skipped),
            pr_results=pr_results,
            docker_exists=docker_exists,
            docker_builds=docker_builds,
            docker_error=docker_error,
        )

        # Print results
        print_results(results)

        return results

    except Exception as e:
        print(f"ERROR: {e}")
        if verbose:
            import traceback
            traceback.print_exc()
        return None

    finally:
        # Cleanup
        print(f"\nCleaning up {temp_dir}...")
        shutil.rmtree(temp_dir, ignore_errors=True)


def run_test(
    projects_dir: Path,
    project_name: str,
    verbose: bool = False,
) -> bool:
    """
    Run tests for a project.

    Returns:
        True if all PRs pass, False otherwise
    """
    results = run_test_and_get_results(projects_dir, project_name, verbose)
    if results is None:
        return False
    return results.valid_prs == results.total_prs


def print_results(results: TestResults) -> None:
    """Print test results in a nice format."""
    print(f"\n{'='*70}")
    print("  Results")
    print(f"{'='*70}\n")

    # PR results table
    print(f"{'PR':<12} {'F2P':>5} {'P2P':>5} {'Verdict':<25} {'Title'}")
    print("-" * 80)

    for r in results.pr_results:
        title = r.pr_title[:25] + "..." if len(r.pr_title) > 25 else r.pr_title
        if r.skipped:
            verdict = f"SKIP:{r.skip_reason[:20]}" if r.skip_reason else "SKIPPED"
        else:
            verdict = r.verdict[:25] if r.verdict else "ERROR"

        print(f"{r.pr_id:<12} {r.f2p_count:>5} {r.p2p_count:>5} {verdict:<25} {title}")
        if r.error and not r.success:
            print(f"             Error: {r.error}")

    print()

    # Summary
    print(f"Total PRs:    {results.total_prs}")
    print(f"Valid:        {results.valid_prs}")
    print(f"Failed:       {results.failed_prs}")
    print(f"Skipped:      {results.skipped_prs}")

    # Rejection breakdown
    rejection_counts = {}
    for r in results.pr_results:
        if r.verdict and r.verdict.startswith("REJECTED:"):
            reason = r.verdict.replace("REJECTED:", "").split(":")[0]
            rejection_counts[reason] = rejection_counts.get(reason, 0) + 1

    if rejection_counts:
        print()
        print("Rejection breakdown:")
        for reason, count in sorted(rejection_counts.items(), key=lambda x: -x[1]):
            print(f"  {reason}: {count}")

    print()

    # Docker status
    if results.docker_exists:
        if results.docker_builds:
            print("Docker:       Dockerfile found, build PASSED")
        else:
            print(f"Docker:       Dockerfile found, build FAILED")
            if results.docker_error:
                print(f"              Error: {results.docker_error}")
    else:
        print("Docker:       No Dockerfile found")

    print()

    # Overall verdict
    if results.valid_prs >= 5:
        if not results.docker_exists:
            print("NEEDS DOCKERFILE (5+ valid PRs, but no Dockerfile)")
        elif not results.docker_builds:
            print("NEEDS DOCKER FIX (5+ valid PRs, but Docker build fails)")
        else:
            print("READY FOR EXPORT (5+ valid PRs, Docker builds)")
    else:
        print(f"NOT READY: Need {5 - results.valid_prs} more valid PR(s)")
