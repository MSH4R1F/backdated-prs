# Standard Operating Procedure: Creating Backdated PRs

This document outlines the step-by-step process for creating SWE-Bench+ compatible PR samples.

## Prerequisites

- Python 3.10+
- Git
- GitHub CLI (`gh`)
- Docker (for final validation)

---

## Step 1: Authenticate with GitHub

```bash
gh auth login
```

Follow the prompts to authenticate. Verify with:

```bash
gh auth status
```

---

## Step 2: Create Project Folder

Create a new project folder under `projects/`:

```
projects/
└── my-project/
    ├── config.yaml
    ├── base-tests/       # Optional
    └── PR-001/
```

You can copy from `_template`:

```bash
cp -r projects/_template projects/my-project
```

---

## Step 3: Configure the Project

Edit `projects/my-project/config.yaml`:

```yaml
# Required: Source repository to clone
source_repo: "https://github.com/owner/original-repo"

# Required: New repository to create (must not exist yet)
new_repo: "https://github.com/owner/new-repo"

# Optional: Base branch (check the source repo's default branch!)
base_branch: "main"  # or "master", "develop", "production", etc.

# Optional: Default author for test commits
default_author:
  name: "Your Name"
  email: "your@email.com"
```

**Important:** Verify the correct `base_branch` by checking the source repo:

```bash
gh repo view owner/original-repo --json defaultBranchRef -q '.defaultBranchRef.name'
```

---

## Step 4: Find Commits for PRs

Browse the source repository's commit history to identify:

1. **Commits to include in PR** - The actual feature/fix commits
2. **Insert point** - The SHA after which to insert the PR

```bash
# List recent commits on a branch
gh api "repos/owner/repo/commits?sha=main&per_page=50" \
  --jq '.[] | "\(.sha[0:7]) \(.commit.message | split("\n")[0])"'

# Get details of a specific commit
gh api "repos/owner/repo/commits/abc1234" --jq '.commit.message'
```

---

## Step 5: Create PR Definition

Create `projects/my-project/PR-001/pr.yaml`:

```yaml
title: "feat: Add new feature"
description: |
  Description of what this PR does.

  ## Changes
  - Change 1
  - Change 2

branch_name: "feature/my-feature"
insert_after_sha: "abc1234"  # Must exist on base_branch!
merge_date: "2024-06-15T14:30:00Z"

# Commits to cherry-pick from source repo
include_commits:
  - "def5678"
  - "ghi9012"

# Optional labels
labels:
  - "enhancement"
```

---

## Step 6: Add F2P Tests

Each PR needs **Fail-to-Pass (F2P)** tests - tests that FAIL before the PR and PASS after.

Create test files in `projects/my-project/PR-001/commits/01/`:

```
PR-001/
└── commits/
    └── 01/
        ├── commit.yaml
        └── files/
            └── src/
                └── feature.spec.ts
```

`commit.yaml`:
```yaml
message: "test: add tests for new feature"
```

**F2P Test Pattern** - Use dynamic imports so tests fail gracefully before the feature exists:

```typescript
describe('NewFeature', () => {
  it('should have NewFeature exported', () => {
    // Dynamic require - fails before PR, passes after
    const { NewFeature } = require('./new-feature');
    expect(NewFeature).toBeDefined();
  });
});
```

---

## Step 7: Add Base Tests (Required for P2P)

P2P (Pass-to-Pass) tests are **required** - tests that pass both before and after the PR. Add base tests that exist before all PRs:

Create `projects/my-project/base-tests/01/`:

```
base-tests/
└── 01/
    ├── commit.yaml
    └── files/
        └── src/
            └── existing.spec.ts
```

`commit.yaml`:
```yaml
message: "test: add base test suite"
insert_after_sha: "xyz789"  # Insert before first PR's insert point
```

---

## Step 8: Run Tests

Test your PRs locally before export:

```bash
# List projects
uv run backdate-prs list

# Test with verbose output
uv run backdate-prs -v test --project=my-project

# Test without verbose (cleaner output)
uv run backdate-prs test --project=my-project
```

### Understanding Results

```
PR             F2P   P2P Verdict                   Title
--------------------------------------------------------------------------------
PR-001           3     5 VALID                     feat: Add new feature
PR-002           0     8 REJECTED:empty_f2p        fix: Bug fix (no F2P!)

Rejection breakdown:
  empty_f2p: 1
```

**Verdicts:**

| Verdict | Meaning |
|---------|---------|
| `VALID` | Has both F2P and P2P tests |
| `REJECTED:empty_f2p` | No tests fail before PR (need F2P tests) |
| `REJECTED:empty_p2p` | No tests pass both before and after |
| `REJECTED:fewer_than_min_test_files` | PR has < 1 test file |
| `REJECTED:too_many_test_files` | PR has > 15 test files |
| `REJECTED:too_many_non_test_files` | PR has > 100 non-test files |
| `REJECTED:too_many_code_files` | PR has > 50 code files |
| `REJECTED:difficulty_not_hard` | PR has < 6 files total |
| `REJECTED:description_too_short` | Description has < 10 words |
| `REJECTED:description_too_long` | Description has > 6000 words |
| `REJECTED:content_not_in_english` | Content is < 90% ASCII |

---

## Step 9: Iterate and Fix

Common issues and fixes:

### "insert_after_sha not found"
The SHA doesn't exist on `base_branch`. Find valid SHAs:
```bash
gh api "repos/owner/repo/commits?sha=BRANCH&per_page=100" --jq '.[].sha[0:7]'
```

### "rebase conflict"
The insert point causes conflicts. Try a different SHA closer to HEAD.

### "REJECTED:empty_f2p"
Your tests pass both before and after. Make tests that:
- Import/require the new code (fails before, passes after)
- Test new functionality that doesn't exist before the PR

### Docker build fails
Add or fix the Dockerfile in the source repo or base-tests.

---

## Step 10: Verify Readiness

Run test and check the final verdict:

```
READY FOR EXPORT (5+ valid PRs, Docker builds)
```

Requirements:
- Minimum 5 valid PRs
- Dockerfile exists and builds

If you see:
- `NEEDS DOCKERFILE` - Add a Dockerfile via base-tests
- `NEEDS DOCKER FIX` - Fix the Docker build errors
- `NOT READY: Need X more valid PR(s)` - Add more PRs or fix failing ones

---

## Step 11: Export

Only export when tests pass:

```bash
uv run backdate-prs -v export --project=my-project
```

This will:
1. Create the new GitHub repository
2. Clone the source repo
3. Apply base-tests
4. Create each PR with backdated commits
5. Push to the new repository

---

## Checklist

- [ ] `gh auth login` completed
- [ ] `config.yaml` has correct `source_repo`, `new_repo`, `base_branch`
- [ ] All `insert_after_sha` values exist on `base_branch`
- [ ] Each PR has F2P tests (tests that fail before, pass after)
- [ ] Base tests added for P2P coverage (required)
- [ ] `uv run backdate-prs test` shows 5+ VALID PRs
- [ ] Docker builds successfully
- [ ] Export target repo does not already exist
- [ ] Repository transferred to aptura-sourcing

---

## Step 12: Transfer Repository Ownership

After export, transfer the repository to `aptura-sourcing` org (preferred) or `repo-sourcing` user:

### Option A: Command Line

```bash
# Transfer to organization (preferred):
gh repo edit YOUR_USERNAME/repo-name --transfer aptura-sourcing

# Or transfer to user (if org doesn't work):
gh repo edit YOUR_USERNAME/repo-name --transfer repo-sourcing
```

### Option B: GitHub Web UI

1. Go to repository Settings
2. Scroll to "Danger Zone"
3. Click "Transfer ownership"
4. Enter `aptura-sourcing` (or `repo-sourcing` if org doesn't work)
5. Confirm the transfer
