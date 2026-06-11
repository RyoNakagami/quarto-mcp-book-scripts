---
version: 1.1
---

# Testing catalog v1.1 on Another Quarto Book

This guide explains how to integrate these scripts (v1.1.0) into another
Quarto book repository and verify the generation and linting of the
catalog v1.1 derived artifacts (overview / chapter digests / cheatsheet).
Expected time: 10-15 minutes.

When you finish, please report the results following the
"Reporting feedback" section at the end.

## Prerequisites

- `uv` is installed
- You have a target Quarto book repository (the "parent repository")
  - `quarto render` is NOT required. The scripts read `.qmd` files
    directly, so the catalog can be built and validated without Quarto
    itself

## 1. Add the scripts to the parent repository

From the root of the parent repository:

```bash
git submodule add <this-repo-url> scripts
```

If you prefer not to use a submodule, a plain clone works just as well
for testing purposes:

```bash
git clone <this-repo-url> scripts
```

Dependencies (pyyaml) are managed by this repository's own environment:

```bash
cd scripts && uv sync && cd ..
```

## 2. Place schema-config.yml at the root

This is the single source of truth for the linter. Save the following at
the root of the parent repository (adjust the values to fit your book).

```yaml
# schema-config.yml
phases: [init, packaging, develop, test, release, ci, docs]
severities: [required, recommended, forbidden]
rule_types: [convention, constraint, guideline, structural]
relation_types: [prerequisite, contrasts, see-also]
maturities: [draft, stable, deprecated]
categories: [PKG]          # allowed Rule ID prefixes
constraints:
  rule_id_pattern: "^[A-Z]+-[A-Z]+-\\d{3}$"
  statement_min_len: 8
  statement_max_len: 120
  tldr_max_len: 200
  slug_pattern: "^[a-z0-9]+(-[a-z0-9]+)*$"
  # ↓ token budgets added in v1.1 (the same defaults apply if omitted)
  overview_max_tokens: 4000
  chapter_digest_max_tokens: 1500
  block_max_tokens: 500
```

If a `_quarto.yml` exists and `book.site-url` is set, chapter URLs are
generated as absolute URLs based on it (it also works without one — the
URLs simply become relative paths).

## 3. Write chapter .qmd files

Under `book/` (subdirectories are allowed), place `.qmd` files whose
front matter contains `rules`. Files without `rules` (such as index
pages) are skipped automatically.

Minimal sample (`book/001_pkg/posts/src-layout.qmd`):

````markdown
---
title: "src layout vs flat layout"
slug: src-layout
phase: [init, packaging]
applies-to:
  primary:
    - pyproject.toml
    - "src/**"
  contextual:
    - tests/
rule-type: structural
rules:
  - id: PKG-LAYOUT-001
    statement: New packages must adopt the src/ layout
    severity: required
    rationale: Packaging omissions can be detected early.
  - id: PKG-LAYOUT-002
    statement: Place tests/ outside of src/
    severity: required
    rationale: Test code must not be included in the distributed package.
---

## TL;DR

- **PKG-LAYOUT-001** (required): New packages must adopt the src/ layout.
- **PKG-LAYOUT-002** (required): Place tests/ outside of src/.

## Body

:::{.allowed-mcp-read label="src-layout-structure" rules="PKG-LAYOUT-001,PKG-LAYOUT-002"}
```
my-pkg/
├── pyproject.toml
├── src/my_pkg/__init__.py
└── tests/test_basic.py
```
:::
````

Formatting notes:

- `## TL;DR` is recommended but not required (rules without one fall
  back to their `statement` and are still included in the derived
  artifacts; the linter emits a warning)
- An `allowed-mcp-read` block is the unit of content that can be
  expanded via `read_block`. Rules without any block trigger a lint
  warning (dead-end detection)

## 4. Run the build and validation

From the root of the parent repository:

```bash
uv run --project scripts python scripts/build-rules-catalog.py
uv run --project scripts python scripts/lint-rules.py
```

Expected output (build):

```text
Wrote 2 rules, 1 mcp_blocks, 3 phase_inference entries across 1 chapters
site_url: https://example.github.io/test-book
tokens (approx.): overview 190, cheatsheet 128, max chapter digest 206 (src-layout)
```

The linter exits with `lint: OK` and exit code 0 when there are no
violations. Token budget overruns, rules without blocks, etc. are
warnings (the exit code stays 0).

## 5. Inspect the derived artifacts (new fields in v1.1)

```bash
python3 - <<'EOF'
import json
cat = json.load(open("_book/rules-catalog.json"))
print("version:", cat["version"])
print("token_counts:", cat["token_counts"])
print()
print(cat["overview_md"])          # the body of the get_overview response
EOF
```

What to check:

- `version` is `1.1`
- `overview_md`: must/must-not rules up front, followed by the chapter
  index and the routing table
- `chapters[<slug>].digest_md`: details of the rules in each chapter.
  Blocks appear by label only, without their content (the content lives
  in `mcp_blocks[<label>].content`)
- `cheatsheet_md`: grouped by phase × severity
- Every chapter and block carries a `token_count`

## 6. (Optional) Quarto integration

To regenerate the catalog on every render, register a post-render hook
in `_quarto.yml`:

```yaml
project:
  post-render:
    - scripts/build-rules-catalog.py
```

## Known limitations

- The existing MCP server (python-guideline) only supports catalog v1.0.
  Serving this catalog as-is requires adding `"1.1"` to
  `supported_catalog_versions` on the server side and implementing the
  new tools (`get_overview` / `read_chapter` / `read_block` /
  `get_cheatsheet`) — Phase 3, outside the scope of this repository
- `estimate_tokens` is an approximation (ASCII ~4 chars/token,
  CJK ~1 token/char). It is not an exact tokenizer, so budget checks
  are indicative only

## Reporting feedback

Fill in the template below and report it via either of the following:

1. GitHub issue: `gh issue create --template feedback.yml`, or go to the
   repository's Issues → "📝 Test feedback" template
2. Paste it into the next Claude Code session (if the implementation
   side will continue addressing it)

```markdown
## catalog v1.1 test feedback

- Target book: <repository name / number of chapters / number of rules>
- Environment: <OS / uv version>

### Results

- [ ] build succeeded (token summary: <paste here>)
- [ ] lint succeeded (warnings: <count and content>)
- [ ] overview_md content was reasonable
- [ ] digest_md content was reasonable
- [ ] cheatsheet_md content was reasonable

### Observations / improvement requests

<Free-form. Excerpts of the generated markdown are appreciated>

### If an error occurred

<The command and the full stderr output>
```
