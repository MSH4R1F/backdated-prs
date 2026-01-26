# Backdate PRs Tool

A tool to create backdated pull requests with F2P/P2P test validation. Designed for creating SWE-Bench+ compatible PR samples.

## Features

- **Multi-project support**: Manage multiple projects with separate configurations
- **F2P/P2P test validation**: Validates PRs have proper Fail-to-Pass and Pass-to-Pass tests
- **Docker testing**: Checks if projects can be dockerized
- **Automated export**: Creates new GitHub repositories with properly backdated PRs

## Installation

### Option 1: Using uv (recommended)

[uv](https://docs.astral.sh/uv/) is a fast Python package manager. It creates a lightweight virtual environment without pip.

```bash
git clone <repo-url>
cd backdate-prs-tool
uv sync
uv run backdate-prs  # Run the tool
```

### Option 2: Using pip

Use standard Python tooling if you prefer not to install uv.

```bash
git clone <repo-url>
cd backdate-prs-tool
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e .
python -m backdate_prs.cli  # Run the tool
```

## Authentication

The tool uses the GitHub CLI (`gh`) for GitHub operations. Authenticate with:

```bash
gh auth login
```

## Quick Start

### 1. Create a project folder

```
projects/
└── my-project/
    ├── config.yaml          # Project configuration
    ├── base-tests/          # Optional: P2P tests to insert before PRs
    │   └── 01/
    │       ├── commit.yaml
    │       └── files/
    └── PR-001/              # PR definitions
        ├── pr.yaml
        └── commits/
            └── 01/
                ├── commit.yaml
                └── files/
```

### 2. Create config.yaml

```yaml
# Required
source_repo: "https://github.com/owner/original-repo"
new_repo: "https://github.com/owner/new-repo"

# Optional
base_branch: "main"           # Default: "main"
default_author:               # For new commits only (test files)
  name: "Developer Name"
  email: "dev@example.com"
```

### 3. Test your PRs

```bash
# List available projects
python -m backdate_prs.cli list

# Test PRs in a temporary clone
python -m backdate_prs.cli test --project=my-project --verbose
```

### 4. Export to new repository

```bash
# Export requires 5+ valid PRs
python -m backdate_prs.cli export --project=my-project --verbose
```

## Commands

### `list`

Lists all available projects in the projects directory.

```bash
python -m backdate_prs.cli list
python -m backdate_prs.cli --projects-dir=/path/to/projects list
```

### `test`

Tests PRs in a temporary clone with F2P/P2P validation.

```bash
python -m backdate_prs.cli test --project=my-project [--verbose]
```

**What it does:**
1. Clones the source repository to a temp directory
2. For each PR, simulates applying commits and runs F2P/P2P analysis
3. Checks for Dockerfile and attempts build
4. Reports results
5. Cleans up temp directory

**Output:**
```
PR           F2P   P2P  Verdict         Title
----------------------------------------------------------------------
PR-001         3     5  VALID           Add authentication module
PR-002         0     2  NO_F2P          Fix login bug
PR-003         2     4  VALID           Add user dashboard
```

### `export`

Creates a new GitHub repository with backdated PRs.

```bash
python -m backdate_prs.cli export --project=my-project [--verbose]
```

**Requirements:**
- GitHub CLI (`gh`) must be installed and authenticated
- At least 5 valid PRs (pass F2P/P2P validation)
- Target repository must not already exist

**What it does:**
1. Validates all PRs can be applied
2. Creates the new GitHub repository
3. Clones source and repoints origin
4. Processes base tests (if any)
5. Creates each PR with backdated commits
6. Pushes to the new repository

## File Formats

### pr.yaml

```yaml
# Required
title: "feat: Add user authentication"
description: |
  Implements user authentication with JWT tokens.

  Changes:
  - Added login endpoint
  - Added JWT token handling

  Closes #42
branch_name: "feature/authentication"
insert_after_sha: "abc123def456..."  # Commit SHA to insert after
merge_date: "2024-06-15T14:30:00Z"

# Required: existing commits to cherry-pick
include_commits:
  - "def456789012..."
  - "789xyz012abc..."

# Optional
labels:
  - "enhancement"
  - "security"
```

### commit.yaml (for new commits)

```yaml
# Required
message: "test: add authentication unit tests"

# Optional (uses default_author from config.yaml if not set)
author_name: "Developer Name"
author_email: "dev@example.com"
```

### commit.yaml (for base-tests)

```yaml
# Required
message: "test: add base test suite"
insert_after_sha: "abc123def456..."  # Commit SHA to insert after

# Optional
author_name: "Developer Name"
author_email: "dev@example.com"
```

## F2P/P2P Testing

For SWE-Bench+ compatibility, each PR needs:

- **F2P (Fail-to-Pass)**: At least 1 test that FAILS before the PR and PASSES after
- **P2P (Pass-to-Pass)**: At least 1 test that PASSES both before and after

### Writing F2P Tests

Use dynamic `require()` instead of static imports:

```typescript
// Good - F2P test using dynamic require
describe('NewFeatureService', () => {
  it('should export NewFeatureService', () => {
    const { NewFeatureService } = require('./new-feature.service');
    expect(NewFeatureService).toBeDefined();
  });
});

// Bad - static import fails to load, not a valid F2P test
import { NewFeatureService } from './new-feature.service';
```

## Requirements

- Python 3.10+
- Git
- GitHub CLI (`gh`) for export command
- Docker (optional, for docker testing)

## Supported Test Frameworks

- **JavaScript/TypeScript**: Jest, Vitest, Mocha, Node.js test runner
- **Python**: pytest, unittest
- **Go**: go test
- **Rust**: cargo test
- **Java/Scala**: Maven, Gradle, sbt
- **Ruby**: RSpec, Minitest
- **C/C++**: CMake, Make, GoogleTest
- **.NET**: dotnet test

## Project Structure

```
backdate-prs-tool/
├── backdate_prs/
│   ├── __init__.py
│   ├── cli.py              # Main CLI entry point
│   ├── config.py           # Project configuration
│   ├── parser.py           # PR/commit folder parsing
│   ├── git_ops.py          # Git operations
│   ├── github_ops.py       # GitHub CLI operations
│   ├── repo_evaluator_helpers.py
│   ├── commands/
│   │   ├── __init__.py
│   │   ├── test.py         # Test command
│   │   ├── export.py       # Export command
│   │   └── list.py         # List command
│   └── test_runners/       # F2P/P2P test runners
│       ├── __init__.py
│       ├── base.py
│       ├── analyzer.py
│       ├── registry.py
│       ├── javascript.py
│       ├── python.py
│       └── ...
├── projects/          # Your project folders go here
│   └── example-project/
│       ├── config.yaml
│       └── PR-001/
├── pyproject.toml
└── README.md
```
