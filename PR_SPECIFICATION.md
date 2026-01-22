# PR Folder Specification

This document describes the structure and requirements for creating backdated PR folders that pass SWE-Bench+ evaluation.

---

## Folder Structure

```
projects/
└── <project-name>/
    ├── config.yaml               # Project configuration (required)
    ├── base-tests/               # P2P tests inserted before PRs (required)
    │   └── 01/
    │       ├── commit.yaml
    │       └── files/
    │           └── <path matching target repo structure>
    └── PR-XXX/
        ├── pr.yaml               # PR definition
        └── commits/              # NEW commits (typically tests)
            └── 01/
                ├── commit.yaml
                └── files/
                    └── <path matching target repo structure>
```

### Folder Descriptions

| Folder | Required | Description |
|--------|----------|-------------|
| `config.yaml` | Yes | Project configuration with source/target repos |
| `base-tests/` | Yes | P2P tests that pass before and after all PRs |
| `PR-XXX/` | Yes | PR folders numbered sequentially (PR-001, PR-002, etc.) |
| `commits/` | Yes | New commits to add (typically F2P test files) |
| `files/` | Yes | Directory structure mirrors the target repository |

---

## config.yaml Format

```yaml
# Required: Source repository to clone
source_repo: "https://github.com/owner/original-repo"

# Required: New repository to create (must not exist)
new_repo: "https://github.com/owner/new-repo"

# Required: Base branch name (verify this matches source repo!)
base_branch: "main"

# Required: Default author for new test commits
default_author:
  name: "Developer Name"
  email: "developer@example.com"
```

**Important:** Always verify the correct `base_branch`:
```bash
gh repo view owner/repo --json defaultBranchRef -q '.defaultBranchRef.name'
```

---

## pr.yaml Format

```yaml
title: "type: Short description"
description: |
  Detailed description of what this PR does.

  ## Summary
  - What was added/changed
  - Why it was needed

  ## Changes
  - Specific changes made

branch_name: "type/feature-name"
insert_after_sha: "abc1234"          # Commit SHA to insert after
merge_date: "YYYY-MM-DDTHH:MM:SSZ"

# Required: existing commits to cherry-pick
include_commits:
  - "def5678901234567890123456789012345678901"
  - "ghi9012345678901234567890123456789012345"

# Optional
labels:
  - "enhancement"
```

| Field | Required | Description |
|-------|----------|-------------|
| title | Yes | PR title, format: `type: description` |
| description | Yes | Detailed PR description (10-6000 words) |
| branch_name | Yes | Git branch name for the PR |
| insert_after_sha | Yes | SHA of commit to insert after (must exist on base_branch) |
| include_commits | Yes | Array of existing commit SHAs to cherry-pick |
| merge_date | Yes | ISO 8601 timestamp for merge |
| labels | No | Array of label strings |

---

## commit.yaml Format

For commits in `commits/` or `base-tests/`:

```yaml
message: "test: add tests for feature X"

# For base-tests only:
insert_after_sha: "abc1234"    # Where to insert this base test
```

| Field | Required | Description |
|-------|----------|-------------|
| message | Yes | Commit message |
| insert_after_sha | Yes (base-tests only) | SHA to insert after |

---

## Key Concepts

### Existing vs New Commits

PRs consist of two parts:

1. **Existing commits** (`include_commits` in pr.yaml):
   - Commits already in the source repository
   - Cherry-picked into the PR branch
   - Contains the actual feature/fix code

2. **New commits** (`commits/` folder):
   - New files you create (F2P test files)
   - Proves the feature works

### Atomic Patches

**Critical:** The `include_commits` must ONLY contain commits directly related to the PR's stated purpose.

**Do NOT include commits that:**
- Add unrelated features or modules
- Change configuration unrelated to the feature
- Modify files not mentioned in the PR description

**Example of NON-atomic patch (bad):**
```
PR: "Add user search functionality"
include_commits contains:
  - User search implementation ✓
  - Unrelated config change (synchronize: true) ✗
  - Adding image fields to unrelated service ✗
```

---

## Test Requirements

### Overview

Each PR needs TWO types of tests:

| Type | Description | Where to Add |
|------|-------------|--------------|
| **P2P** (Pass-to-Pass) | Tests that pass before AND after the PR | `base-tests/` folder |
| **F2P** (Fail-to-Pass) | Tests that FAIL before and PASS after the PR | `PR-XXX/commits/` folder |

### P2P Tests (base-tests/) - REQUIRED

P2P tests ensure existing functionality still works. They:
- Pass when run BEFORE any PR is applied
- Pass when run AFTER all PRs are applied
- Test existing functionality in the codebase

### F2P Tests (commits/) - REQUIRED

F2P tests prove the PR adds working functionality. They:
- FAIL when run on codebase BEFORE the PR
- PASS when run on codebase AFTER the PR

---

## Writing Effective Tests

### The Problem with Existence-Only Tests

**DO NOT** write tests that only check if things exist:

```typescript
// BAD - These tests are nearly worthless for validation
it('should be defined', () => {
  expect(controller).toBeDefined();
});

it('should have findAll method', () => {
  expect(Service.prototype.findAll).toBeDefined();
});
```

**Why this is bad:**
- Doesn't validate actual functionality
- Doesn't test the behavior described in the issue
- Gets low "test to issue alignment" scores
- Provides no confidence the feature actually works

### Write Tests That Validate Core Functionality

Tests must validate the **actual behavior** described in the PR:

**If PR adds search functionality:**
```typescript
// GOOD - Tests actual search behavior
describe('AssetService.search', () => {
  it('should find assets by name', () => {
    const result = service.search({ query: 'laptop' });
    expect(result).toContainEqual(
      expect.objectContaining({ name: expect.stringContaining('laptop') })
    );
  });

  it('should find assets by serial number', () => {
    const result = service.search({ query: 'SN-12345' });
    expect(result[0].serialNumber).toBe('SN-12345');
  });

  it('should return empty array when no matches', () => {
    const result = service.search({ query: 'nonexistent' });
    expect(result).toEqual([]);
  });
});
```

**If PR adds CRUD operations:**
```typescript
// GOOD - Tests actual CRUD behavior
describe('WorkUpdateService', () => {
  it('should create a work update entry', () => {
    const entry = service.create({
      description: 'Completed task X',
      hours: 4
    });
    expect(entry.id).toBeDefined();
    expect(entry.description).toBe('Completed task X');
  });

  it('should retrieve work updates by user', () => {
    const updates = service.findByUser(userId);
    expect(updates.length).toBeGreaterThan(0);
    expect(updates[0].userId).toBe(userId);
  });

  it('should filter by date range', () => {
    const updates = service.findByDateRange(startDate, endDate);
    updates.forEach(update => {
      expect(new Date(update.date)).toBeGreaterThanOrEqual(startDate);
      expect(new Date(update.date)).toBeLessThanOrEqual(endDate);
    });
  });
});
```

**If PR adds filtering/query functionality:**
```typescript
// GOOD - Tests filter behavior
describe('ProjectService.searchProjects', () => {
  it('should filter by status', () => {
    const results = service.searchProjects({ status: 'active' });
    results.forEach(project => {
      expect(project.status).toBe('active');
    });
  });

  it('should handle nullable dates', () => {
    const project = service.create({
      name: 'Test',
      startDate: null,
      endDate: null
    });
    expect(project.startDate).toBeNull();
    expect(project.endDate).toBeNull();
  });
});
```

### Test Alignment Checklist

Before finalizing tests, verify they cover:

- [ ] **Core functionality** described in the PR
- [ ] **All new methods/endpoints** with actual behavior tests
- [ ] **Input validation** if applicable
- [ ] **Error cases** and edge cases
- [ ] **Query/filter logic** if applicable
- [ ] **Relationships/constraints** if database entities are involved

### F2P Pattern: Dynamic Requires

For F2P tests to work, use dynamic `require()` so tests can load even when modules don't exist yet:

```typescript
describe('NewFeature', () => {
  it('should create and save a new record', () => {
    // Dynamic require - allows test file to load
    const { NewFeatureService } = require('./new-feature.service');
    const service = new NewFeatureService();

    // Test actual functionality, not just existence
    const result = service.create({ name: 'Test', value: 100 });
    expect(result.id).toBeDefined();
    expect(result.name).toBe('Test');
    expect(result.value).toBe(100);
  });
});
```

---

## File Count Requirements

| Requirement | Min | Max | Notes |
|-------------|-----|-----|-------|
| Total files changed | 6 | - | Required for "hard" difficulty |
| Test files | 1 | 15 | Must have meaningful tests |
| Non-test files | 1 | 100 | Source code files |

### Test File Identification

Files are identified as test files if they match:

**Path patterns:** `/test/`, `/tests/`, `/__tests__/`, `/spec/`

**Filename patterns:**
- `*.test.*`, `*.spec.*`
- `*_test.*`, `test_*.*`
- `*Test.*`, `*_spec.*`

---

## Validation Checklist

Before submitting:

- [ ] `insert_after_sha` exists on `base_branch`
- [ ] `include_commits` are atomic (only related changes)
- [ ] Total files changed ≥6
- [ ] F2P tests validate **core functionality**, not just existence
- [ ] P2P tests exist in `base-tests/`
- [ ] PR description matches what the code actually does
- [ ] No unrelated changes in the patch

### All Rejection Reasons

| Rejection | Cause | Fix |
|-----------|-------|-----|
| `empty_f2p` | Tests pass before AND after | Write tests that fail before the PR code exists |
| `empty_p2p` | No tests pass both before and after | Add base tests or ensure some tests pass at both stages |
| `fewer_than_min_test_files` | PR has 0 test files | Add at least 1 test file |
| `too_many_test_files` | PR has > 15 test files | Reduce test files to ≤ 15 |
| `too_many_non_test_files` | PR has > 100 non-test files | Split into smaller PRs |
| `too_many_code_files` | PR has > 50 code files | Split into smaller PRs |
| `difficulty_not_hard` | PR has < 6 files total | Ensure PR changes at least 6 files |
| `description_too_short` | Description has < 10 words | Write a longer description (10-6000 words) |
| `description_too_long` | Description has > 6000 words | Shorten description to ≤ 6000 words |
| `content_not_in_english` | Content is < 90% ASCII | Use English for title and description |

### Common Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| Low test alignment | Tests only check `toBeDefined()` | Write tests that validate actual behavior |
| Non-atomic patch | Unrelated commits included | Remove commits not related to PR description |

---

## Finding Valid SHAs

```bash
# List commits on a branch
gh api "repos/owner/repo/commits?sha=main&per_page=50" \
  --jq '.[] | "\(.sha[0:7]) \(.commit.message | split("\n")[0])"'

# Check if SHA exists
gh api "repos/owner/repo/commits/abc1234" --jq '.sha'

# Get parent of a commit
gh api "repos/owner/repo/commits/abc1234" --jq '.parents[0].sha'
```
