// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

// ABOUTME: A stepped recurrence: each period applies named steps to the running state in order
// ABOUTME: Multiply, add and divide as single IEEE operations, then a floor and a cap by comparison

use polars::prelude::*;
use polars_arrow::array::PrimitiveArray;
use polars_arrow::bitmap::MutableBitmap;
use polars_arrow::offset::OffsetsBuffer;
use serde::Deserialize;

use super::slices::{rows_per_policy, same_periods};

/// The steps one call applies each period, and the names a refusal quotes.
#[derive(Deserialize)]
pub struct AccumulateStepsKwargs {
    /// One of `"multiply"`, `"add"`, `"divide"`, `"floor"` or `"cap"` per
    /// operand after the opening state, in the order they are applied.
    pub steps: Vec<String>,
    /// The column a floor was read from, where it was one, for a refusal.
    #[serde(default)]
    pub floor_name: Option<String>,
    /// The column a cap was read from, where it was one, for a refusal.
    #[serde(default)]
    pub cap_name: Option<String>,
    /// Whether the operands arrive reversed within each policy, as a run
    /// back from the last period hands them over; a refusal then counts
    /// the period in the policy's own order.
    #[serde(default)]
    pub reverse: bool,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Step {
    Multiply,
    Add,
    Divide,
    Floor,
    Cap,
}

impl Step {
    fn parse(name: &str) -> PolarsResult<Self> {
        match name {
            "multiply" => Ok(Self::Multiply),
            "add" => Ok(Self::Add),
            "divide" => Ok(Self::Divide),
            "floor" => Ok(Self::Floor),
            "cap" => Ok(Self::Cap),
            other => Err(PolarsError::ComputeError(
                format!("accumulate_steps names no step {other:?}").into(),
            )),
        }
    }

    /// A bound is one of the clamps; the others move the value.
    fn is_bound(self) -> bool {
        matches!(self, Self::Floor | Self::Cap)
    }

    fn role(self) -> &'static str {
        match self {
            Self::Multiply => "multiplier",
            Self::Add => "addend",
            Self::Divide => "divisor",
            Self::Floor => "floor",
            Self::Cap => "cap",
        }
    }

    /// One step, as one IEEE operation or one comparison.
    ///
    /// The clamps are comparisons on purpose: `state < floor` is false for a
    /// NaN state and for a NaN floor, so a NaN step stays NaN and a NaN bound
    /// leaves the value alone, and a `-0.0` state against a `0.0` floor is
    /// not below it and keeps its sign. A maximum would leave all three to
    /// the platform.
    fn apply(self, state: f64, operand: f64) -> f64 {
        match self {
            Self::Multiply => state * operand,
            Self::Add => state + operand,
            Self::Divide => state / operand,
            Self::Floor => {
                if state < operand {
                    operand
                } else {
                    state
                }
            }
            Self::Cap => {
                if state > operand {
                    operand
                } else {
                    state
                }
            }
        }
    }
}

/// One operand's lists, read once as flat doubles with their offsets.
struct Operand {
    step: Step,
    offsets: Vec<i64>,
    present: Option<Vec<bool>>,
    values: Float64Chunked,
}

impl Operand {
    fn read(step: Step, series: &Series) -> PolarsResult<Self> {
        let list = series.list().map_err(|_| {
            PolarsError::ComputeError(
                format!("the {} of accumulate_steps must be a list", step.role()).into(),
            )
        })?;
        let list = list.rechunk();
        let array = list.downcast_iter().next().ok_or_else(|| {
            PolarsError::ComputeError("accumulate_steps read an empty list column".into())
        })?;
        let offsets: Vec<i64> = array.offsets().iter().copied().collect();
        let present = array
            .validity()
            .map(|bits| bits.iter().collect::<Vec<bool>>());
        let values = Series::from_arrow(PlSmallStr::EMPTY, array.values().clone())?
            .cast(&DataType::Float64)?;
        let values = values.f64()?.rechunk().into_owned();
        Ok(Self {
            step,
            offsets,
            present,
            values,
        })
    }

    fn rows(&self) -> usize {
        self.offsets.len().saturating_sub(1)
    }

    /// The row's start and length, or None for a null list.
    fn span(&self, row: usize) -> Option<(usize, usize)> {
        if let Some(present) = &self.present {
            if !present[row] {
                return None;
            }
        }
        let start = self.offsets[row] as usize;
        let end = self.offsets[row + 1] as usize;
        Some((start, end - start))
    }
}

/// Run a recurrence whose period is a sequence of named steps.
///
/// For each policy the state opens at `initial` and, at each period `t`,
/// each step in `steps` is applied to it in order: a multiply, an add or a
/// divide is one IEEE operation, never fused with its neighbour, and a floor
/// or a cap replaces the state by its bound only where the comparison says
/// so. The state after the last step is position `t` of the answer, and it
/// is what period `t + 1` opens with.
///
/// # Nulls
///
/// A null initial gives a null at every position. A null at period `t` of
/// any operand makes position `t` and every later one null. A null list of a
/// multiplier, an addend or a divisor gives an empty list for that row, as
/// the plain recurrence does; a null list of a floor or a cap is a floor or
/// cap missing at every period, so the row is null throughout.
///
/// # Errors
///
/// Refuses an operand whose period count differs from the first one's in
/// the same policy, and a floor above its cap at any period, naming the
/// columns, the policy's row and the period.
pub fn accumulate_steps(inputs: &[Series], kwargs: &AccumulateStepsKwargs) -> PolarsResult<Series> {
    let operands = rows_per_policy(inputs, false)?;
    let Some((initial, rest)) = operands.split_first() else {
        return Err(PolarsError::ComputeError(
            "accumulate_steps takes an opening state and its steps".into(),
        ));
    };
    if rest.len() != kwargs.steps.len() || rest.is_empty() {
        return Err(PolarsError::ComputeError(
            format!(
                "accumulate_steps names {} steps and was handed {} operands for them",
                kwargs.steps.len(),
                rest.len()
            )
            .into(),
        ));
    }
    let steps = kwargs
        .steps
        .iter()
        .map(|name| Step::parse(name))
        .collect::<PolarsResult<Vec<Step>>>()?;
    let read = steps
        .iter()
        .zip(rest)
        .map(|(step, series)| Operand::read(*step, series))
        .collect::<PolarsResult<Vec<Operand>>>()?;

    let initial = initial.cast(&DataType::Float64)?;
    let initial = initial.f64()?;
    let broadcast = initial.len() == 1;
    let rows = read[0].rows();

    let mut values: Vec<f64> = Vec::new();
    let mut validity = MutableBitmap::new();
    let mut offsets: Vec<i64> = Vec::with_capacity(rows + 1);
    offsets.push(0);

    for row in 0..rows {
        let spans: Vec<Option<(usize, usize)>> = read.iter().map(|op| op.span(row)).collect();
        // A null list of a step that moves the value leaves the row empty,
        // as the plain recurrence leaves it.
        if read
            .iter()
            .zip(&spans)
            .any(|(op, span)| span.is_none() && !op.step.is_bound())
        {
            offsets.push(values.len() as i64);
            continue;
        }
        let length = spans
            .iter()
            .flatten()
            .map(|(_, len)| *len)
            .next()
            .unwrap_or(0);
        let first_role = read[0].step.role();
        for (op, span) in read.iter().zip(&spans) {
            if let Some((_, len)) = span {
                same_periods(first_role, length, op.step.role(), *len)?;
            }
        }
        let opening = initial.get(if broadcast { 0 } else { row });
        let mut state = opening.unwrap_or(f64::NAN);
        let mut lost = opening.is_none() || spans.iter().any(Option::is_none);
        for t in 0..length {
            refuse_a_floor_above_its_cap(&read, &spans, t, length, kwargs)?;
            if !lost {
                for (op, span) in read.iter().zip(&spans) {
                    let at = span.map(|(start, _)| start + t);
                    match at.and_then(|at| op.values.get(at)) {
                        Some(operand) => state = op.step.apply(state, operand),
                        None => {
                            lost = true;
                            break;
                        }
                    }
                }
            }
            values.push(if lost { 0.0 } else { state });
            validity.push(!lost);
        }
        offsets.push(values.len() as i64);
    }

    let offsets = OffsetsBuffer::try_from(offsets)
        .map_err(|e| PolarsError::ComputeError(format!("invalid offsets: {e}").into()))?;
    let values = PrimitiveArray::new(ArrowDataType::Float64, values.into(), Some(validity.into()));
    let list = LargeListArray::new(
        ArrowDataType::LargeList(Box::new(ArrowField::new(
            PlSmallStr::from_static("item"),
            ArrowDataType::Float64,
            true,
        ))),
        offsets,
        Box::new(values),
        None,
    );
    Series::from_arrow(PlSmallStr::EMPTY, Box::new(list))
}

/// Refuse a period whose floor stands above its cap: no value satisfies both.
///
/// The kernel is handed one batch of rows and no offset, so the row it could
/// count is the batch's; it names no row, and the error report names the
/// policy from the frame. The period is the policy's own: under `reverse`
/// position `t` of the reversed operands is period `length - 1 - t`.
fn refuse_a_floor_above_its_cap(
    read: &[Operand],
    spans: &[Option<(usize, usize)>],
    t: usize,
    length: usize,
    kwargs: &AccumulateStepsKwargs,
) -> PolarsResult<()> {
    let bound = |wanted: Step| {
        read.iter()
            .zip(spans)
            .find(|(op, _)| op.step == wanted)
            .and_then(|(op, span)| span.and_then(|(start, _)| op.values.get(start + t)))
    };
    if let (Some(floor), Some(cap)) = (bound(Step::Floor), bound(Step::Cap)) {
        if floor > cap {
            let floor_name = kwargs.floor_name.as_deref().unwrap_or("the floor");
            let cap_name = kwargs.cap_name.as_deref().unwrap_or("the cap");
            let period = if kwargs.reverse { length - 1 - t } else { t };
            return Err(PolarsError::ComputeError(
                format!(
                    "accumulate(): floor above its cap in one policy -- {floor_name} \
                     is {floor} and {cap_name} is {cap} at period {period} of that \
                     policy, so no value lies between them. Check the two columns, \
                     or set only the bound that applies."
                )
                .into(),
            ));
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lists(rows: Vec<Vec<Option<f64>>>) -> Series {
        ListChunked::from_iter(
            rows.into_iter()
                .map(|row| Some(Series::new("".into(), row))),
        )
        .into_series()
    }

    fn run(
        initial: Vec<Option<f64>>,
        steps: &[&str],
        operands: Vec<Series>,
    ) -> Vec<Vec<Option<f64>>> {
        let mut inputs = vec![Series::new("".into(), initial)];
        inputs.extend(operands);
        let kwargs = AccumulateStepsKwargs {
            steps: steps.iter().map(|s| (*s).to_string()).collect(),
            floor_name: None,
            cap_name: None,
            reverse: false,
        };
        let out = accumulate_steps(&inputs, &kwargs).unwrap();
        out.list()
            .unwrap()
            .into_iter()
            .map(|row| row.unwrap().f64().unwrap().into_iter().collect())
            .collect()
    }

    #[test]
    fn multiply_then_add_is_the_plain_recurrence_to_the_bit() {
        let got = run(
            vec![Some(100.0)],
            &["multiply", "add"],
            vec![
                lists(vec![vec![Some(1.01), Some(1.01), Some(1.01)]]),
                lists(vec![vec![Some(10.0), Some(10.0), Some(10.0)]]),
            ],
        );
        let mut state = 100.0_f64;
        let want: Vec<Option<f64>> = (0..3)
            .map(|_| {
                state = state * 1.01 + 10.0;
                Some(state)
            })
            .collect();
        assert_eq!(got, vec![want]);
    }

    #[test]
    fn the_clamped_value_is_what_the_next_period_reads() {
        // 10 - 30 = -20 floored to 0; 0 - 5 = -5 floored to 0; 0 + 7 = 7.
        let got = run(
            vec![Some(10.0)],
            &["multiply", "add", "floor"],
            vec![
                lists(vec![vec![Some(1.0); 3]]),
                lists(vec![vec![Some(-30.0), Some(-5.0), Some(7.0)]]),
                lists(vec![vec![Some(0.0); 3]]),
            ],
        );
        assert_eq!(got, vec![vec![Some(0.0), Some(0.0), Some(7.0)]]);
    }

    #[test]
    fn a_cap_holds_the_value_at_its_bound() {
        let got = run(
            vec![Some(90.0)],
            &["multiply", "add", "cap"],
            vec![
                lists(vec![vec![Some(1.0); 3]]),
                lists(vec![vec![Some(5.0); 3]]),
                lists(vec![vec![Some(100.0); 3]]),
            ],
        );
        assert_eq!(got, vec![vec![Some(95.0), Some(100.0), Some(100.0)]]);
    }

    #[test]
    fn nan_and_negative_zero_are_compared_not_maximised() {
        // A NaN step stays NaN; a NaN floor leaves the value alone; -0.0 is
        // not below a floor of 0.0 and keeps its sign.
        let got = run(
            vec![Some(-0.0), Some(f64::NAN), Some(-3.0)],
            &["multiply", "add", "floor"],
            vec![
                lists(vec![vec![Some(1.0)]; 3]),
                lists(vec![vec![Some(-0.0)]; 3]),
                lists(vec![vec![Some(0.0)], vec![Some(0.0)], vec![Some(f64::NAN)]]),
            ],
        );
        let first = got[0][0].unwrap();
        assert!(first == 0.0 && first.is_sign_negative());
        assert!(got[1][0].unwrap().is_nan());
        assert_eq!(got[2][0], Some(-3.0));
    }

    #[test]
    fn a_null_bound_loses_that_period_and_every_later_one() {
        let got = run(
            vec![Some(1.0)],
            &["multiply", "add", "floor"],
            vec![
                lists(vec![vec![Some(1.0); 3]]),
                lists(vec![vec![Some(1.0); 3]]),
                lists(vec![vec![Some(0.0), None, Some(0.0)]]),
            ],
        );
        assert_eq!(got, vec![vec![Some(2.0), None, None]]);
    }

    #[test]
    fn a_floor_above_its_cap_is_refused_naming_both_and_the_period() {
        let inputs = vec![
            Series::new("".into(), vec![1.0_f64]),
            lists(vec![vec![Some(1.0); 2]]),
            lists(vec![vec![Some(0.0); 2]]),
            lists(vec![vec![Some(0.0), Some(5.0)]]),
            lists(vec![vec![Some(9.0), Some(4.0)]]),
        ];
        let kwargs = AccumulateStepsKwargs {
            steps: ["multiply", "add", "floor", "cap"]
                .map(String::from)
                .to_vec(),
            floor_name: Some("'cv_floor'".into()),
            cap_name: Some("'cv_cap'".into()),
            reverse: false,
        };
        let err = accumulate_steps(&inputs, &kwargs).unwrap_err().to_string();
        assert!(
            err.contains("'cv_floor' is 5 and 'cv_cap' is 4 at period 1"),
            "{err}"
        );
        assert!(err.contains("in one policy"), "{err}");
        assert!(!err.contains("row"), "{err}");
    }

    #[test]
    fn under_reverse_the_period_is_the_policy_s_own_not_the_reversed_index() {
        // Three periods handed over reversed: the bad bound sits at reversed
        // position 0, which is the policy's own period 2.
        let inputs = vec![
            Series::new("".into(), vec![1.0_f64]),
            lists(vec![vec![Some(1.0); 3]]),
            lists(vec![vec![Some(0.0); 3]]),
            lists(vec![vec![Some(5.0), Some(0.0), Some(0.0)]]),
            lists(vec![vec![Some(4.0), Some(9.0), Some(9.0)]]),
        ];
        let kwargs = AccumulateStepsKwargs {
            steps: ["multiply", "add", "floor", "cap"]
                .map(String::from)
                .to_vec(),
            floor_name: None,
            cap_name: None,
            reverse: true,
        };
        let err = accumulate_steps(&inputs, &kwargs).unwrap_err().to_string();
        assert!(err.contains("at period 2 of that policy"), "{err}");
    }

    #[test]
    fn steps_of_different_lengths_in_one_policy_are_refused() {
        let inputs = vec![
            Series::new("".into(), vec![1.0_f64]),
            lists(vec![vec![Some(1.0); 3]]),
            lists(vec![vec![Some(1.0); 2]]),
        ];
        let kwargs = AccumulateStepsKwargs {
            steps: ["multiply", "add"].map(String::from).to_vec(),
            floor_name: None,
            cap_name: None,
            reverse: false,
        };
        assert!(accumulate_steps(&inputs, &kwargs).is_err());
    }
}
