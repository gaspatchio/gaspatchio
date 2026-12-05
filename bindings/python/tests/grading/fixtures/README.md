# Planted flaws for `gspio grade`, increments 1 and 2

Written from the grading design's "Planted flaws the command must catch". Every figure is made up: three
invented term policies, nothing from a workbook or a graded model.

Each case: `model.py` (a `main(af)` that joins the output the case wants onto the policy data),
`policy_data.parquet`, the expected values as `timelines.parquet` (handed to `write_expected_table` with
`answer.json`'s `writer`) or `expected.csv`, and `answer.json` -- what the grade must say, and the counts
an independent reading of the rule gives (`reference`). `test_planted_flaws.py` runs each.
The cases are generated; do not edit them here.

`increment-2/` holds 29 cases on book totals (rows with an empty `policy`), on the same made-up book.
`answer.json`'s `writer` carries `totals_policies` for the parquet cases, and `reference.totals` the counts the
independent reading gives the totals, which the test holds the report's `themes.numbers.totals` to.

Every case with a full result also states `counts` (each finding's count; N7 a list of {column, count}) and
`first_line` (its policies phrase, "within 1%", the rounded-down share, and the deciding finding with its
count), and the test holds the report to both (ruled 2026-11-19). A case the writer itself refuses is checked
against its `names`.

Since 2026-11-29 a value within 1% that does not match to rounding decides: seven cases that
graded `YES` on such values now state `NO` with `N5` deciding -- increment-1 06, 12, 13 and 14, increment-2 03, 10
and 25. Two of them, 13-rounding-ties and 12-crosses-zero-a-cent-out, are conventions rather than errors: the
cost the ruling accepts.
