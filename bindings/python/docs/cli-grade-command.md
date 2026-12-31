# gspio grade - Can this model be relied on in place of its source?

**A preview.** The numbers, the idiom and speed are checked in this version, and the audit when `--audit` asks
for it. Nothing about the output, the JSON or the finding codes is promised in 1.0.0.

## Purpose

A model converted from a spreadsheet, a vendor model or an older Python model is only as good as its
reconciliation to the one it came from. `gspio grade` runs the model over its policy data and compares every
value it gives to the value the source gives, on every policy you have values for, and answers on its first line:
`YES`, `NO` or `NOT SHOWN`, with how many of the source's policies the answer rests on.

`YES` needs every value to match its source to rounding: one part in a million of the largest value on its
line. 1% is the line between a value that is close and one that is wrong. A value is held to 1% of itself, with
a floor of 1% of the largest value of the same variable on its policy's timeline -- a policy's claims are floored
by its largest claim, never by its reserve -- so a small early claim cannot hide inside a large one. Each
policy's total and the aggregate are held to 1% too. A value over 1% is `N1`; a value within 1% that does not
match to rounding is `N5`. Either makes the answer `NO`, because close and not equal is how a real error under
1% reads: a timeline one period out, on a series that moves less than 1% a period, is within 1% at every value,
and no correct model graded has had a single such value. So where `N5` is the only finding that decides, it
holds each variable's such values to the source one period earlier and one period later, and where every one
compared then matches to rounding it says so, with how many values that rests on -- `account_value matches the
source one period later at all 33 values compared` -- stating what the numbers show, not why. Otherwise it says
that close and not equal is how a timing or convention error under 1% reads, and to check them. A difference
that is a convention and not an error, a rounding tie taken the other way, still reads `NO`: say so beside the
grade, never instead of it.

## The expected table

One row for each value the source gives:

| column | what it holds |
|---|---|
| `policy` | the policy's id, as the policy data names it; empty for a total over the whole book |
| `variable` | the model's output column |
| `period` | the position in that column's timeline, from 0; empty for a column with one value a policy |
| `value` | the number the source gives |

Write it with `write_expected_table`, which numbers each timeline itself and records how many policies the
source holds, so the first line can say "12 of 31 policies":

```python
import polars as pl
from pathlib import Path
from gaspatchio.grading import write_expected_table

timelines = pl.DataFrame({
    "policy": ["P1", "P2"],
    "variable": ["reserve", "reserve"],
    "value": [[1_000.0, 980.5, 961.2], [2_000.0, 1_961.0, 1_922.4]],  # one timeline a policy
})
write_expected_table(
    timelines, Path("expected.parquet"),
    id_column="policy_id",      # the policy data's column `policy` names policies by
    source_policies=31,         # how many policies the source holds
    tool="my-workbook-reader", tool_version="1", source_digest=None,
)
```

A source that starts a timeline late, or leaves a period blank, gives `None` in that place of the list:
`[None, None, 5_000.0]` is a timeline the source states from period 2. The writer writes no row there, counts the
positions it left out, and the report says so on its breadth line ("the source states no value at 40 positions").
Only `None` means that: a NaN or an infinity is a broken number, and is refused.

A csv in the four columns works too; it carries no count, and the first line then says "N policies compared,
source count not stated". Nor does it say which column of the policy data its `policy` names policies by. Where
two columns could be the id, the grade refuses and names both; `--policy-id-column` says which.

A line the source gives as zero throughout -- no death benefit on this policy, say -- is held to rounding: the
model matches it or fails. There is nothing for 1% to be 1% of there, so nothing on it is "within tolerance".

## Book totals

A source often states its results for the whole book -- the reserve at each period summed over every policy --
and not for each policy. A row with an empty `policy` is such a total. The grade compares it with the model's
output summed over every policy in `POLICY_DATA`, compared or not, so the policy data given must be the book the
total covers. A total's timeline is checked as if the book were one policy: each total against itself, with the
floor taken from the largest total of that variable, and the differences summed along the timeline.

```python
totals = pl.DataFrame({
    "policy": [None],                       # no policy: a total over the whole book
    "variable": ["reserve"],
    "value": [[3_000.0, 2_941.5, 2_883.6]],
})
write_expected_table(
    [timelines, totals], Path("expected.parquet"),
    id_column="policy_id", source_policies=31,
    totals_policies=31,                     # how many policies the totals cover
    tool="my-workbook-reader", tool_version="1", source_digest=None,
)
```

- A total is missing from the model's output -- and fails, `N4` -- wherever any policy of the book gives no value
  at a period its timeline reaches: a blank at that period, no timeline at all, or a policy the output does not
  hold, which the finding names. A timeline that ends early, or an empty one, adds nothing after its end.
- A total sees an error only when it is more than 1% of the book's figure, so on a large book it cannot see one
  policy's: the report says so wherever totals are compared. Give policies' own rows to see them.
- Where the table says how many policies its totals cover and the policy data holds a different number, the table
  is refused (2), naming both numbers.
- A table may hold totals only. The first line then says "on book totals only, no policy compared". Two errors
  that cancel in the sum pass a table of totals only: give some policies' own rows to see them.

## Command Syntax

```bash
gspio grade MODEL POLICY_DATA [--expected EXPECTED] [--only THEME]... [--book-size N]
                              [--audit] [--assumptions DIR]... [--json] [-o FILE]
```

| Option | Short | Description |
|---|---|---|
| `--assumptions` | | A further folder the audit checks look for assumption tables in, beside the model's own folder and the working folder. Given more than once, each. Refused without the audit |
| `--audit` | | Run the four audit checks (see "Audit"). One that fails or cannot be made turns the answer to `NO` |
| `--book-size` | | The policies in the whole book, where the policy data given is a sample of it: the speed line projects the book's time. Default: the policies given; fewer is refused |
| `--expected` | | The expected table (.parquet or .csv). Without it the numbers are not compared: `NOT SHOWN` |
| `--json` | `-j` | Print the report as one JSON document on stdout |
| `--only` | | Run this theme alone -- `numbers`, `idiom`, `speed` or `audit`; given more than once, those themes. A theme left out says "not checked: not asked for". Without the numbers the answer is `NOT SHOWN` |
| `--output` | `-o` | Also store the report `--json` prints in this file |
| `--policy-id-column` | | The policy data's column the expected table's `policy` names its policies by. A csv has no place to record it; a table `write_expected_table` wrote records it, and the two must agree |

The model runs once, as `gspio run -o` runs it: in batches sized to the machine's memory
(`GASPATCHIO_MEMORY_LIMIT` honoured), each batch compared as it finishes, so the grade needs about the run's
memory and reads the table a batch's policies at a time.

## The answer

```
YES  reconciles to its source on 12 of 31 policies, within 1% · 100.0% of values match to rounding · 0 idiom findings

numbers  reconciled      24,000 values · match 100.0% · within tolerance 0 · over tolerance 0
idiom    0 findings
speed    measured        model 41 s (trial batches 6.2 s · batches 35 s) · peak 2.1 GB · 10,000 policies
                         ran the 10,000-policy book in 3 batches of up to 4,000 policies
                         comparison 3.2 s · this machine: 16 cores, 62 GB
                         projected for gspio run -o of 100,000 policies: about 7 minutes, from the trial batches
audit    not checked     not asked for (--audit)
version  gaspatchio 1.0.0
```

The line after the theme lines names the gaspatchio that graded, and the JSON carries it as
`gaspatchio_version`: a grade is read against the build that made it, since two builds may grade one model
differently. A breakdown, when one is printed, follows it. A refused input (exit 2) is not a grade and prints
no version: `gspio --version` names the build.

| Exit | First line | When |
|---|---|---|
| 0 | `YES` | every value matches to rounding, and every policy's total and the book's total is within 1% |
| 1 | `NO` | something over tolerance, a value within 1% that does not match to rounding, a value the model does not give, the model did not run, or an audit check asked for failed or could not be made |
| 4 | `NOT SHOWN` | no expected table was given |
| 2 | none | the table or the policy data could not be read, or the table was refused |

In the report `--json` prints and `-o` stores, `answer` is the same word in lower case: `"yes"`, `"no"` or
`"not_shown"`. Compare against those, not against the first line's `YES`, `NO` or `NOT SHOWN`.

Its `values` list is every value that does not match to rounding, within tolerance as well as over, largest share
first and up to 10,000 of them: `non_matches` counts them all and `non_matches_listed` how many are listed. Each
entry has `policy`, `variable`, `period`, `expected`, `model`, `share` (the difference as a share of what the value
is held to; null where the model gives nothing), `scale` and `class` -- `within`, `over` or `missing`. Every
entry fails; `class` tells a close value (`within`, `N5`) from a wrong one (`over`, `N1`) or an absent one
(`missing`, `N4`).

A table is refused, naming the rows, where it has no rows, a position given twice, a policy the policy data does
not hold, a value that is missing or not a number, or a variable the model does not produce. The model's output
is refused where it cannot be matched to the table: without the id column, or holding a policy twice.

## Findings

| Code | Finding | Decides |
|---|---|---|
| N1 | a value over tolerance | yes |
| N2 | a policy's total over tolerance: a bias that leans one way | yes |
| N3 | the compared policies' total over tolerance, at a value | yes |
| N4 | a value the table expects and the model does not give | yes |
| N5 | a value within tolerance but not equal to rounding; where it is the only finding that decides, a variable whose such values all match the source one period out is named | yes |
| N6 | one policy compared | no: a warning |
| N7 | a policy-data column with one value across every policy compared | no: a warning |
| N8 | a book total over tolerance | yes |
| N9 | a book total's timeline leaning over tolerance in sum | yes |
| N10 | the compared policies' total leaning over tolerance in sum along its timeline | yes |

Each finding counts one kind of thing -- values for N1, N3, N4, N5 and N8; lines for N2; variables for N9 and
N10 -- and the first line never states a number larger than what its finding counts.

## Idiom

The idiom line lists the code a reviewer of the model would ask to have changed, read from the model's source --
the entry file and the local modules it imports -- and never by running it. So `--only idiom` answers in the
time it takes to read a few files, which suits an agent fixing findings on a model whose run takes minutes. The
findings are counted beside the first line (`· 2 idiom findings`) and never change the answer.

| Code | Finding | What to write instead |
|---|---|---|
| I1 | a step the engine cannot see into: `map_elements`, `map_batches`, `apply`, `rolling_map`, `map_rows`, `map_groups` | column expressions, so the calculation record can say what made the numbers. If the step moves several states together as one recursion, gaspatchio has no primitive for it yet, and the sentence says so |
| I2 | a loop over data: a `for` over `iter_rows` or a column's `to_list`, or over a `range` whose body reads data by its count -- a projection shift, or a value picked out by the count | `projection.accumulate` for a recursion of one column, one `accumulate` per state in order for a chain of states that never reads back, a cumulative sum for a sum over periods, a column of all the rows at once for a row at a time. The one exception, still counted: a sweep matching a source's unstable step (a multiplier past -1) in the sheet's own order |

I2 does not name a loop that is a recursion the engine has no primitive for -- two states the loop assigns each
reading the other, a loop that assigns and reads columns by names it builds as it goes (an f-string key, a name
taken from a list of names, `pl.col` of a name), or a body that takes a floor with `clip`, `max` or `min` -- nor a loop inside a function I1
already names, nor a `range` loop that only names columns (`af[f"p{s}"] = ...`). A column that only holds another's
value in the same period (`af.av = af.av_prev * 1.01`) is that state under a second name, not a second state, and a
chain of states that never reads back is one `accumulate` per state, so I2 names both. A reviewer cannot ask for what
the product does not have, and where the source cannot say which column reads which, the scan does not guess. Each finding gives its file and line:

```
idiom    2 findings      I1 1 · I2 1
  I1  listed   model.py:23 -- a step the engine cannot see into: map_elements hands values to Python, ...
  I2  listed   recursion.py:6 -- a loop over data, where a column expression belongs: ...
```

Only files inside the model's directory are read: a symlinked helper or a relative import that leads outside it
is not followed. A local module that is outside, or does not parse, is named in the JSON's `themes.idiom.not_read`
with why, and counted on the line (`(1 file not read)`). If the model's own file does not parse, the line says
`not checked: model.py does not parse (line N)`, not `0 findings`. A module imported by a route the reading
cannot follow -- `importlib`, `exec` -- is not seen at all, so the line says what was found, not that nothing
else is. Whatever goes wrong reading the source, idiom says not checked and why, and the numbers are graded.

The grade says how wide its evidence is -- which values of each policy-data column the compared policies cover
-- and never rules on whether that is enough: it does not know which branches the source model has.

## Speed

The speed line is facts, never a finding, and never changes the first line. Its measured figures are the grade's own
run, said as such; the projected time, below, is `gspio run -o`'s, and says so:

- **model** is the run's time less the comparison's, with the trial batches the run sized itself on and the
  batches after them apart;
- **peak** is the process's peak memory, the figure `/usr/bin/time` reports for the grade, beside how the run cut
  the book in its own words -- the batches, or the read across rows that sent the book through as one batch;
- **comparison** is the time spent comparing the batches to the table, on a line of its own, with the machine's
  cores and memory, since seconds mean nothing without them.

**The projected time.** With `--book-size N` larger than the policies given, the line projects the time `gspio run
-o` would take over the whole book -- the run you would make in production -- from the trial batches. The grade runs
the trial batches `run -o` would run on a book of N policies, up to half the policies it was given: a grade of 10,000
for a book of 100,000 runs 25, 100 and on toward 4,096, each at least twice the last, where on its own 10,000 it
would stop at 100. Its trial batches
write their rows to a scratch results file and remove it, as `run -o`'s do, so its batches are the size `run -o` would
cut; the grade itself writes nothing, so its own measured time is shorter than the projection's would be at the same
size. Each trial batch is timed over a batch's whole cycle, so a batch costs a fixed time whatever its rows and a time
a policy, from the line through the last two. The book is the process's start-up -- the interpreter, the imports,
loading the model and reading the policy data, about a second and a half, which `run -o`'s time includes -- plus the
trial batches' own time, plus that fixed time for each batch the book would take at the size the run would choose for
it, plus the time a policy for each of its policies. It is given to one figure -- "about 3 minutes", "about 8 hours"
-- because it tells minutes from hours and no more.

Measured from 10,000 policies against `gspio run -o` at 100,000, on 130 models: 109 were projected, and 104 of them
were in the right band (under a minute, minutes, hours), with `run -o` taking 1.26 times the projection at the median.
**It falls short on a tail**: a model whose batches slow as they grow can be projected short, and 8 of those 109
were more than twice short, at worst about three times; none was twice long. The 5 out of band took 75-91 seconds
and were projected at 31-58. Where the trial batches show no time a
policy -- the model costs less a policy than they can see, as on a model `run -o` itself runs whole -- the line says
"time not projected: the trial batches gave no time per policy" rather than make one up; 20 of the 130 said so, and
all but one of them took under a minute. Nor does a model that reads across rows project, which runs as one batch and
has no batches to price. Where nothing is projected the line says "time not projected" and why; the JSON's
`startup_seconds` is there either way. With no `--book-size`, or one equal to the policies given, the time printed is
the book's own and nothing is projected.

**The book's memory.** With `--book-size` larger than the policies given and a run that did not cut them, the line
says why the book's memory is not projected. A model that reads across rows runs as one batch, and a line through
two of its peaks missed the book's memory both ways on a made-up model -- under half of it on one shape, 18% short
on another -- so the grade does not draw one: "memory for the book not projected: the model runs as one batch".
Policies that simply fit one batch cannot say whether the book would be cut: "not known whether the book runs in
batches: too few policies given". Where a time is projected for such a book, the sentence goes on: "; the time
projected assumes it does" -- a model that reads across rows can't be cut, and 10,000 policies run whole never tried.
On the 130-model corpus 102 of the 112 times projected came from policies run whole, and one model of 130 reads
across rows. The JSON's `memory_not_projected` carries the same sentence. Neither is a finding.

`--only speed` runs the book and compares nothing; `--only idiom` runs nothing, and speed says it was not asked for.

## Audit

With `--audit` (or `--only audit`) the grade runs the four audit checks ruled for it: the record is sealed and has
not been altered; the model, the policy data, the assumption tables and the results are the ones it names; every
number has a source; and a second run gives the same record. It holds no copy of any of them. It exports the
model's audit file as `gspio audit export MODEL POLICY_DATA --profile executable --results R -o A` writes it, into a
temporary folder removed afterwards, and reads each check off the function the `audit` command calls:

| Check | Read from | Passes when |
|---|---|---|
| 1 sealed | `gspio audit validate A --deep` | no error, and no warning but the remark every model carries, that a leaf has no operation tree. A column of values handed over at a line (one that came back changed or new through `continue_from=`, or a Series assigned) has none either: it passes where check 3's graph rebuild agrees, and the audit line counts such columns |
| 2 files | `gspio audit verify`: `results`, `book`, `source_sha`, `modules`, each table | each agrees. A table the model handed by path is held to its file; a table built from a frame, a reshaped table and a join name no file, and pass where `graph` agrees. A pass says how many tables it held to their files, or "no table recorded" |
| 3 sources | `gspio audit verify`: `holes` and `graph` | both agree. A step the engine cannot see into is also the idiom finding `I1`, and this check points at its line |
| 4 repeat | `gspio audit diff` on a second export | no calculation, table, policy data, source or results differs, and the graph fingerprint is the same |

The tables are looked for in the model's own folder, the working folder and each `--assumptions` folder. The
checks run after the grade's own run, so the speed line is still that run's; the audit's own time and peak are in
the JSON's `themes.audit`. Each export runs the whole book in debug mode, in one pass, and is not held to the memory
budget the grade's run keeps to. So the grade projects the export's peak first -- 2.0 times the
run's own cost line at the book's size, or its peak where it took no trial batches -- and
where that is over the budget the run was sized to it does not run the audit: the line says "audit not checked: its
export runs the N-policy book whole and would need about X GB against a Y GB budget; grade the
audit on a sample with --only audit" (on a one-policy book, "it needs a machine with more free memory"),
and the answer is `NO` (the factor is 2.0). `--only audit`, which makes no run,
projects from the sizer's trial batches alone.

A check that does not pass is a finding, `A1` to `A4`, named `<check>-failed` or `<check>-not-checked`, and it
decides: the first line turns to `NO` with or without an expected table, after the numbers' own reason where they
failed too. A model handing the engine a Python function, graded with `--audit`:

```
audit    failed          1 of 4 checks not passed: 3 sources (not checked)
```

and the same model written in the framework's own expressions:

```
audit    passed          4 of 4 checks · no table recorded
```

A model that takes its values out of the frame, adds a column drawn from a seeded generator and comes back through
`continue_from=` passes too, and the line says so:

```
audit    passed          4 of 4 checks · no table recorded · 1 column of values handed over at a line, tied by the graph rebuild
```

The pass says the model run again produces the same values, not where they came from. An unseeded draw does not
rebuild the graph, so it fails check 3.

`--only audit` runs the two exports and not the grade's run; the numbers say they were not asked for, so the
answer is `NOT SHOWN` when the four checks pass and `NO` when one does not.
