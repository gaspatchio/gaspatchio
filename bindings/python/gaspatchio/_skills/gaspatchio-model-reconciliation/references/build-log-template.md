# <Model Name> Build Log

This document details the step-by-step process of building and reconciling the `<model_name>` gaspatchio model against a <source system> source model. It is working notes: the record of whether the model reconciles is the `gspio grade` report (`grade.json`). Nothing in this log says the model reconciles; it cites the grade.

Copy this template into the model folder as `model_build.md` and add an entry for each reconciliation change, as you make it.

## Evidence rules

- **Every Fix cites a concrete mismatch**: the grade's finding (code and `where`), with the variable, policy, period, source value, model value and share from `grade.json`'s `values`.
- **Every Fix names how you located it**: a Polars diff, a traced Excel formula, `gspio audit trace`, a technique.
- **A timing claim gives the formula**: t vs t−1, beginning vs end of period.
- **A diagnostic technique gives its key output**: a regression slope, PCA variance explained, a heatmap observation.
- **Before → after**: the grade's first line before and after the fix.
- **Minimum content**: the specimen policy row; the source's cells or file the expected table was written from; explicit timing conventions (beginning or end of period, month 0); assumption parity notes (offsets, corrupted values, dimension mapping, rounding).
- Short, factual entries with numbers. Code snippets of the actual fix, not pseudo-code.
- The tolerance is the grade's 1%; record no other.

## Objective

State the exact reconciliation target(s) for the primary specimen policy:
- Primary headline metric(s): <e.g. PV profit / BEL / reserve> with target number(s)
- Tolerance: the grade's 1% per value, per policy and in aggregate; nothing wider
- Specimen policy ID + key point attributes

---

## Phase 1: Initial Model Structure

### Step 1: Identify Target Policy
Show how you found it, and include the model point row as a table.

### Step 2: Understand Assumption Tables
List each assumption file/table, key columns/dimensions, and any non-obvious mappings.
Include any `gspio describe ...` findings that matter.

### Step 3: Create Initial Model Skeleton
Describe the build order (assumptions → timeline → indexing → lookups → decrements → cashflows → outputs).
Record the first "wrong-but-running" metric result for the specimen policy.

---

## Phase 2: Reconciliation Fixes

For each fix, use this EXACT narrative template:

### Fix N: <short name>
**Problem**: What the grade said did not match: its finding code and `where`, the variable, policy, period(s) and share.

**Investigation**: What you compared and how (diff output, traced Excel formula, inspected assumption values).
Include a small table of before/after or a couple of key rows/periods.
Include any Tier 2/3 diagnostic results (regression stats, PCA loadings, heatmap observations).

**Root Cause**: The single concrete reason for the mismatch (timing convention, offset, rounding, data quality, etc.).

**Fix**: The exact code change (small snippet) + where it lives (file/function).

**Result**: What moved numerically (old → new), and the grade's first line after the fix.
Paste the `gspio audit diff before.audit.json after.audit.json` lines: the edited line `(self)`, what it moved `(inherited)`.

Add `---` separators between fixes.

---

## Phase 3: Code Cleanup (after numbers match)
Summarize refactors that did NOT change results (structure, naming, removing debugging hacks).
Use a small before/after table if useful.

---

## Final Model Statistics
- Lines of code (rough)
- Projection length and frequency
- Output columns (rough)
- The grade's first line (`YES`/`NO`, policies compared, share matching to rounding) and where its report `grade.json` is kept
- Optional, where an audit was run: the reconciled run's identity (`graph_fingerprint`, `formulas_fingerprint` and `book.digest` from its audit file, and the results file's `model.results.fingerprint`), and `gspio audit verify <audit file> --model … --model-points … --assumptions … --results …`: exit status (0 is the only pass) and any line that was not `agrees`

---

## Improvements

### Things I Wish I Had Known Earlier
Bullet list of gotchas (timing conventions, assumption quirks, target-data structure pitfalls).

### What I Learned
Bullet list: reconciliation process improvements and reusable patterns.

### How Gaspatchio Could Improve (optional)
Only include if you found genuine framework friction (APIs, docs, ergonomics).

---

## Appendix: Key Formulas
Put the core formulas and timing conventions in one place.
