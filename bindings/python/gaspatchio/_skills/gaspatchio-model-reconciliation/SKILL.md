---
name: gaspatchio-model-reconciliation
description: Use when matching a gaspatchio model to a source it must reproduce (an Excel workbook, lifelib, a vendor model) and success means the numbers match - writes the source's values into an expected table with `write_expected_table`, checks the model with `gspio grade` at 1%, fixes what the grade's findings name, and finishes only on YES or an honest NO with its cause; variable-by-variable diffs and diagnostics (regression, waterfall, PCA) locate a mismatch, never decide it.
allowed-tools: Bash(uv:*,gspio:*) Read Grep Glob
---

# Gaspatchio Model Reconciliation

## When to use this skill

Use it standalone, whenever a model must reproduce a source: the user says "reconcile",
"match Excel", "match lifelib", "replicate", or "compare to the existing model". It does
NOT need model-building or model-review to have run first.

You are building a **reproducer**, not a similar model. One tool decides whether it
reproduces the source: `gspio grade`. You do not decide it, and neither does a diff you
wrote.

- **You need the source's values.** The results it stored are enough: a workbook's cached
  values, a vendor run's output file. You need not run the source.
- **The tolerance is the grade's 1%**, per value, per policy total and book total. Nothing
  over 1% passes, and nothing over 1% is accepted with a justification.
- **The grade's report (`grade.json`) is the record.** A build log is working notes.

## The loop

Follow these seven steps in order. Each is complete here; the references are for when a
step needs more.

### 1. Find the source's values

For each output you will reconcile, write down:

- where the source holds it: the sheet and cell range, or the output file and column;
- the model's output column that should equal it;
- which policies it covers, and how many policies the source holds;
- which model period the source's first value belongs to (the model's period 0 is the
  projection start).

New to this model? Build it in the order [references/build-order.md](references/build-order.md) gives.

### 2. Write the expected table

Write the source's values with `write_expected_table`, the one writer. One row a policy and
variable; `value` is the timeline as a list, or one number for a variable with one value a
policy:

```python
from pathlib import Path
import polars as pl
from gaspatchio.grading import write_expected_table

timelines = pl.DataFrame({
    "policy": ["P1", "P2"],                  # ids as the policy data's id column holds them
    "variable": ["reserve", "reserve"],      # the model's own output column
    "value": [[1_000.0, 980.5, 961.2],       # one timeline a policy, period 0 first
              [None, 1_961.0, 1_922.4]],     # None: the source gives no value there
})
one_value = pl.DataFrame({
    "policy": ["P1", "P2"],
    "variable": ["pv_premium", "pv_premium"],
    "value": [1_230.0, 3_075.0],             # a variable with one value a policy
})
write_expected_table(
    [timelines, one_value], Path("expected.parquet"),
    id_column="policy_id",   # the policy data's column that `policy` names
    source_policies=31,      # how many policies the source holds
    tool="my-workbook-reader", tool_version="1", source_digest=None,
)
```

The table must be honest and complete. Another grader may build its own table from the
same source cells and grade your model against it; yours must give the same answer.

- **`variable` is the model's own output column name**, not the source's label.
- **`policy` matches the policy data's id column**, the one `id_column=` names.
- **Every source value you claim to reconcile is in the table.** Not a convenient subset:
  never leave out a policy, a variable or a period because it fails.
- **`None` marks a period the source gives no value for.** Nothing else does: never write a
  0, a NaN or a guess in its place. A source that starts late is `[None, None, 5_000.0]`.
- **Values are the source's, as it stores them.** Do not round, rescale or edit them.

A total the source gives for the whole book is a row with `policy` set to `None`; pass
`totals_policies=`. Read "Book Totals" on the grade's docs page first:
`uv run gspio docs "grade book totals"` finds the page
(concepts/governance/grading-a-converted-model.md); `--full` prints it whole.

### 3. Grade

```bash
uv run gspio grade model.py data.parquet --expected expected.parquet --json -o grade.json
```

`--json` prints the report as JSON; `-o grade.json` also stores it. Keep `grade.json` with
the model. `uv run gspio grade --help` lists every option.

### 4. Read the first line

The first line, and the JSON's `answer` and `reason`, say `YES`, `NO` or `NOT SHOWN`:

| Exit | First line | Means |
|---|---|---|
| 0 | `YES` | every value matches to rounding; every policy's total and the book's within 1% |
| 1 | `NO` | something over 1%, a value within 1% not matching to rounding, a value the model does not give, or the model did not run |
| 4 | `NOT SHOWN` | no expected table was given: nothing was compared |
| 2 | none | the table or the policy data was refused; the message says why |

From real runs on the repository's grading fixtures (`tests/grading/fixtures/increment-1/`, in
`bindings/python`; tables written with `write_expected_table`):

```text
# 01-clean: the model gives every value the source does
YES  reconciles to its source on 3 of 3 policies, within 1% · 100.0% of values match to rounding · 0 idiom findings

# 05-shift-fast: one policy's claims are one period early
NO  12 values over tolerance: claims, policy 102, period 4 · on 3 of 3 policies, within 1% · 66.6% of values match to rounding · 0 idiom findings
```

`NOT SHOWN` and exit 2 are not passes. On exit 2, fix the table so it says what the source
says (a variable the model does not produce, a policy the data does not hold), and grade
again. The idiom findings are counted beside the answer; they never change it.

### 5. On NO, read the findings

`grade.json` holds `findings` (each with `code`, `where`, `count` and `decides`) and
`values` (the values that do not match, largest share first). From the same
05-shift-fast run:

```json
{"code": "N1", "name": "over-tolerance", "theme": "numbers", "decides": true,
 "where": "claims, policy 102, period 4", "count": 12, "message": "12 values over tolerance: ..."}
```

```json
{"policy": "102", "variable": "claims", "period": 4, "expected": 204.07,
 "model": 220.4, "share": 0.08002156122899011, "scale": 349.75, "class": "over"}
```

Take the first finding where `decides` is true. Its `where` names the variable, policy and
period. Read that policy's rows in `values`: here every period is 8% high, and the model's
value at each period is the source's next one, so the model's claims run one period ahead of the source's. Find
what in the model makes that variable differ, and fix that one thing.

How to locate a cause (the finding codes, the variable-by-variable method, `gspio audit
trace`, the Polars diffs, the techniques):
[references/diagnosing-a-no.md](references/diagnosing-a-no.md).

### 6. Re-grade

Run the same command again, with the same table. Change one thing between grades, so the
answer says what that one change did.

Change the table only to correct a misreading of the source (a wrong cell, a period
misaligned), and say so in the build log. Never change it to make the model pass.

### 7. Finish

Finish in one of two ways:

- **`YES`**, on a table holding every source value you claim to reconcile. Report the
  first line and where `grade.json` is kept.
- **`NO`, reported honestly.** Give the first line, each finding that decides, and its
  cause in plain words: which variable, which policies, from which period, and why. Do
  not call it reconciled, close, or acceptable.

## What the grade decides

- **The bar.** A value is held to 1% of itself, with a floor of 1% of the largest value of
  the same variable on its policy's timeline: claims are floored by the largest claim, never
  by the reserve. Each policy's total and the book's are held to 1% too. A line the source
  gives as zero throughout is held to rounding.
- **Within 1% is still a `NO`.** A value within 1% that does not match to rounding is
  `N5`, and it decides: close and not equal is how a timing or convention error under 1%
  reads. `YES` needs every value to match to rounding. Where a difference is a convention
  and not an error, say so beside the `NO`, with its cause; never call it reconciled.
- **A diff is not a verdict.** Polars diffs, `gspio audit trace`, the build log and the
  techniques help you find a mismatch. None of them says the model reconciles.
- **Grade with `--audit` before you call the model done.** It adds four checks on the
  model's audit file: the file is sealed and unaltered; it names this model, policy data,
  assumption tables and results; every number has a source; a second run gives the same
  file. A check that fails, or cannot be made, turns the answer to `NO`, and the line says
  why. It runs the model again, so a model built from long Python loops can take minutes.
  A sign-off or governance review is a separate step, taken only when the user asks.
- **`--book-size N`** projects `gspio run -o`'s time for a whole book of N policies when
  the policy data is a sample. The speed line is facts; it never changes the answer.

## An unstable step: the sheet's order first

A recurrence whose multiplier passes −1 grows every rounding difference each period. The
usual case is an explicit Euler step `x + h * (c - mu * x)` once `h * mu` passes 2, as a
multi-state sheet's does at extreme ages. `accumulate()` multiplies, then adds; where the
sheet's row is in another order, late values part by percent.

**Reproduce the sheet's order of operations before you call it a NO.** Sweep the step in
the sheet's order over the policies you reconcile: the sweep in `gaspatchio-model-building`,
`references/recursive-patterns.md`. It is a Python loop over periods, the one case the
pre-write gate allows: it reconciles a sheet and does not run a book. Name it in the build
log; a review counts it.

**If the sheet's order still leaves a NO, the grade's NO on those values stands.** Do not
pass it, do not drop those values from the table, do not widen the tolerance, and do not
explain it away. Report the NO with its cause: the variable, the period from which the
multiplier passes −1, and that the step is unstable there.

## Build log (working notes)

Keep a build log in the model folder (`model_build.md`): one entry a fix, each naming the
finding it chased, the cause, the fix, and the grade's first line after it. It is how the
work stays teachable and fast to debug later. It never says the model reconciles; it cites
`grade.json`. Template and evidence rules:
[references/build-log-template.md](references/build-log-template.md).

## References

| Need | Read |
|---|---|
| Build the model in an order that grades well | [build-order.md](references/build-order.md) |
| Locate the cause of a NO | [diagnosing-a-no.md](references/diagnosing-a-no.md) |
| Run the model, diff its output, see what a fix moved | [running-comparisons.md](references/running-comparisons.md) |
| A multi-state reserve against a triangle | [multi-state-triangle.md](references/multi-state-triangle.md) |
| Diagnostic techniques (quick checks, patterns, regression, cohorts, time series, waterfall, PCA, heatmap) | `references/technique-*.md`, chosen from [diagnosing-a-no.md](references/diagnosing-a-no.md) |
| The working-notes template | [build-log-template.md](references/build-log-template.md) |
| The grade's full contract | `uv run gspio grade --help`; the grade's docs page, concepts/governance/grading-a-converted-model.md, found with `uv run gspio docs "grade book totals"` |

## Red flags

If you think one of these, stop: the grade decides.

| Thought | Reality |
|---|---|
| "My own comparison shows it matches" | A diff is not the verdict. Run `gspio grade`. |
| "It's over 1%, but I can explain it" | Nothing over 1% passes. Fix it, or report the NO with its cause. |
| "I'll leave out the policies (or periods) that fail" | The table holds every value you claim. A subset that passes is a false YES. |
| "I'll put 0 where the source is blank" | A blank is `None`. A 0 is a value the model is then held to. |
| "I'll nudge the expected value" | The table holds the source's values, as stored. |
| "It's probably rounding" | Rounding matches to one part in a million. A value close and not equal is a `NO`: find its cause. |
| "The step is unstable, so the NO doesn't count" | The NO stands. Report it with its cause. |
| "`NOT SHOWN` / exit 2 is good enough" | Neither is a pass: nothing was compared. |
| "The build log says it reconciles" | The build log is notes. `grade.json` is the record. |
| "I changed ten things and now it's YES" | Change one thing per grade, so each answer is attributable. |

## Integration

**Called after:**
- `gaspatchio-model-discovery`: when a source model is identified during discovery.
- `gaspatchio-model-building`: when the model is built and needs numerical verification.
- `gaspatchio-workbook-conversion`: its proof three is this loop against the cached values.

**Recommended next step (optional):**
- `gaspatchio-model-review`: after `YES`, review code quality and methodology.

**Routes to when needed:**
- `gaspatchio-extending`: when a fix needs a calculation gaspatchio lacks.
- `gaspatchio-model-building`: when a fix needs model code changes.

## Completion gate

Reconciliation is complete only when one of these holds:

- [ ] `gspio grade --audit` answers `YES` on an expected table, written with
      `write_expected_table`, holding every source value you claim to reconcile: the
      specimen policy, a spread of other policies, and the edge cases; and `grade.json`
      is kept with the model.
- [ ] Or the grade answers `NO`, and you report it as `NO`: the first line, each finding
      that decides, and its cause.

The last grade runs with `--audit`: step 3's command with `--audit` added. A sign-off or
governance review beyond its four checks is optional. Where the user asks for one, the
identities to record are in
[../gaspatchio-model-review/references/audit-record.md](../gaspatchio-model-review/references/audit-record.md).
