# Building in reconciliation order

How to build a model so each `gspio grade` you run names one small thing. The grade
decides at every step; this file only orders the steps.

## Before any code: the source's values

Answer these first:

1. **Where are the source's values?** Excel: the file, sheet and cell range of each output;
   its cached values are the source's values. lifelib or a vendor model: the stored output
   file. You need not run the source.
2. **What policies does the source hold?** Count them. That count is `source_policies` in
   the expected table.
3. **How does the policy data name a policy?** That column is `id_column`, and the source's
   policy ids must be written in it.
4. **What is the source's period 0?** The model's timeline starts at the projection start.
   If the source's first row is a later period, its earlier positions are `None`.

## Assumptions first

- Load every assumption table into gaspatchio before any calculation.
- Check each table's dimensions and keys, and spot-check values against the source.
- If the assumptions differ, everything downstream is noise.
- If the source uses a calculation gaspatchio does not have (a custom mortality adjustment,
  a particular rate conversion), use the `gaspatchio-extending` skill to add it as an
  accessor. Do not write it inline with `map_elements` or Python loops.

## A small model, graded early

Build the simplest model that gives the first one or two variables: the timeline
(`month`, `duration`, `age`, `policy_year`). Put those variables in an expected table and
grade. Fix until the grade says `YES` on them.

Then add one logical group at a time, add its source values to the table, and re-grade:

- timing scaffolding: `month`, `duration`, `age`, `policy_year`;
- deaths: `q_x`, `pols_if`, `pols_death`, the death benefit cashflow;
- premiums: gross premium, modal premium, premium cashflows.

A `YES` on a part of the table is a step, not the finish. The finish is a `YES` on a table
holding every source value you claim to reconcile.

## Test across policy space

Once one policy matches, put more in the table:

- young and old ages;
- short and long terms;
- new business and in force;
- edges: duration 0, the maturity month, a start or end near the valuation date, a partial
  first period.

Edge cases find the cracks. The grade's breadth line says which values of each policy-data
column the compared policies cover; it does not say whether that is enough.
