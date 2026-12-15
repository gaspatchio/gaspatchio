// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

//! The arithmetic of a read between a table's pivots (spec 11.1.44).
//!
//! An interpolated read is two exact reads of the table, at the pivot below
//! each key and the pivot above it, joined by the straight line between them.
//! This module holds the two halves that are not reads: [`interpolation_ends`]
//! turns each key into its two pivots and its weight, and [`interpolated_line`]
//! joins the two reads' answers. The reads themselves are the table's own
//! `lookup_series`, made by the caller between the two.
//!
//! **Every number is computed in the clause's own order** -- the weight as
//! `(x - lo) / (hi - lo)`, the answer as `v_lo + w * (v_hi - v_lo)` -- so the
//! answer is the same double the reference reader and the JAX engine compute.
//! Rust does not contract a multiply and an add into one fused operation
//! unless asked to, so no rounding is lost between the two.
//!
//! **A list key is rebuilt on its own offsets.** A streamed slice of a list
//! column keeps the whole column's inner values; iterating its rows reads
//! each through its own offsets, so the ends and the weight built here hold
//! exactly the slice's own periods.

use polars::prelude::*;

/// What an interpolated read does with a key past its first or last pivot.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Extrapolate {
    /// A miss: both ends are the key itself, which no row of the table holds.
    Miss,
    /// The key is held to the pivots first, so it reads the end pivot's value.
    Flat,
    /// The end segment carried on, with the weight outside `[0, 1]`.
    Linear,
}

impl Extrapolate {
    /// Read the attribute as the record writes it: absent, `flat` or `linear`.
    ///
    /// # Errors
    ///
    /// Returns a `ComputeError` naming the value for anything else.
    pub fn from_attribute(written: Option<&str>) -> PolarsResult<Self> {
        match written {
            None => Ok(Self::Miss),
            Some("flat") => Ok(Self::Flat),
            Some("linear") => Ok(Self::Linear),
            Some(other) => Err(polars_err!(
                ComputeError: "extrapolate is 'flat' or 'linear', or absent for a miss \
                past the pivots; it was given {other:?}"
            )),
        }
    }
}

/// A key no line answers, found while the ends are computed.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum UnreadableKey {
    /// A NaN lies between no two pivots and past neither end.
    NotANumber,
    /// An infinite key under `Linear` would read an infinite rate.
    InfiniteUnderLinear,
}

/// The two pivots and the weight one key is read at.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Ends {
    lo: f64,
    hi: f64,
    weight: f64,
}

/// Return the pivots below and above one key, and how far it lies between them.
///
/// The segment is the last one starting at or below the key -- under
/// `Flat` the key held to the pivots first -- and the last segment past the
/// last pivot: `i = clip(search_sorted(p, x, "right") - 1 - [x > p[n-1]],
/// 0, n - 1)`. A key on a pivot takes that pivot at both ends, so it reads
/// the stored value whatever its neighbour holds. Past the ends under `Miss`
/// both ends are the key itself.
fn ends_of(x: f64, pivots: &[f64], extrapolate: Extrapolate) -> Result<Ends, UnreadableKey> {
    if x.is_nan() {
        return Err(UnreadableKey::NotANumber);
    }
    let first = pivots[0];
    let last = pivots[pivots.len() - 1];
    let key = if extrapolate == Extrapolate::Flat {
        x.clamp(first, last)
    } else {
        x
    };
    if extrapolate == Extrapolate::Miss && (key < first || key > last) {
        return Ok(Ends {
            lo: key,
            hi: key,
            weight: 0.0,
        });
    }
    if extrapolate == Extrapolate::Linear && key.is_infinite() {
        return Err(UnreadableKey::InfiniteUnderLinear);
    }
    let top = pivots.len() - 1;
    let found = pivots.partition_point(|pivot| *pivot <= key);
    let past = usize::from(key > last);
    let below = found.saturating_sub(1 + past).min(top);
    let lo = pivots[below];
    let hi = if key == lo {
        lo
    } else {
        pivots[(below + 1).min(top)]
    };
    let weight = if hi == lo {
        0.0
    } else {
        (key - lo) / (hi - lo)
    };
    Ok(Ends { lo, hi, weight })
}

/// The ends and weights of a column of keys, each in the keys' own shape.
#[derive(Debug, Clone)]
pub struct EndsAndWeights {
    /// The pivot below each key (the key itself past the ends under `Miss`).
    pub lo: Series,
    /// The pivot above each key.
    pub hi: Series,
    /// How far each key lies from `lo` towards `hi`; zero on a pivot.
    pub weight: Series,
}

/// Return each key's two pivots and its weight, in the key's own shape.
///
/// `keys` is one value per policy or a list per policy, of any numeric type;
/// it is read as `f64`. A null key, or a null period of a list, has null
/// ends and a zero weight, so both reads miss at it and the read's own policy
/// answers it. A null list is null throughout.
///
/// # Errors
///
/// Returns the first unreadable key found -- a NaN, or an infinity under
/// `Linear` -- or a `ComputeError` when `keys` is not numeric or `pivots`
/// holds fewer than two values.
pub fn interpolation_ends(
    keys: &Series,
    pivots: &[f64],
    extrapolate: Extrapolate,
) -> PolarsResult<Result<EndsAndWeights, UnreadableKey>> {
    if pivots.len() < 2 {
        return Err(polars_err!(
            ComputeError: "an interpolated read needs two pivots or more; it was given {}",
            pivots.len()
        ));
    }
    // The pivots are a key column's distinct values; a NaN or an unsorted run
    // would make the clamp and the search below mean nothing.
    if pivots.iter().any(|p| !p.is_finite()) || pivots.windows(2).any(|w| w[0] >= w[1]) {
        return Err(polars_err!(
            ComputeError: "an interpolated read's pivots must be finite and ascending; it \
            was given {pivots:?}"
        ));
    }
    let name = keys.name().clone();
    // A key read between pivots is a number. Text or a flag is never cast to
    // one: "32.5" is a label, and reading it as an age is a meaning the model
    // never stated.
    // A decimal is a number too, read by its value, as the frame reads one.
    let a_number =
        |dtype: &DataType| dtype.is_primitive_numeric() || dtype.is_null() || dtype.is_decimal();
    let numeric = match keys.dtype() {
        DataType::List(inner) => a_number(inner),
        other => a_number(other),
    };
    if !numeric {
        return Err(polars_err!(
            ComputeError: "an interpolated read's key '{}' holds {}, not numbers, and a \
            read between pivots is a line between numbers. Read a text or flag key \
            exactly, without interpolate=, or convert it with .to_float() first if its \
            values are quantities.",
            name,
            keys.dtype()
        ));
    }
    if let DataType::List(_) = keys.dtype() {
        let keys = keys.cast(&DataType::List(Box::new(DataType::Float64)))?;
        let lists = keys.list()?;
        let rows = lists.len();
        let mut lo = Vec::with_capacity(rows);
        let mut hi = Vec::with_capacity(rows);
        let mut weight = Vec::with_capacity(rows);
        for row in lists.amortized_iter() {
            let Some(row) = row else {
                lo.push(None);
                hi.push(None);
                weight.push(None);
                continue;
            };
            let values = row.as_ref().f64()?;
            let mut row_lo = Vec::with_capacity(values.len());
            let mut row_hi = Vec::with_capacity(values.len());
            let mut row_weight = Vec::with_capacity(values.len());
            for x in values {
                match x.map(|x| ends_of(x, pivots, extrapolate)) {
                    None => {
                        row_lo.push(None);
                        row_hi.push(None);
                        row_weight.push(Some(0.0));
                    }
                    Some(Err(unreadable)) => return Ok(Err(unreadable)),
                    Some(Ok(ends)) => {
                        row_lo.push(Some(ends.lo));
                        row_hi.push(Some(ends.hi));
                        row_weight.push(Some(ends.weight));
                    }
                }
            }
            lo.push(Some(row_lo));
            hi.push(Some(row_hi));
            weight.push(Some(row_weight));
        }
        return Ok(Ok(EndsAndWeights {
            lo: f64_lists(name.clone(), lo)?,
            hi: f64_lists(name.clone(), hi)?,
            weight: f64_lists(name, weight)?,
        }));
    }
    let keys = keys.cast(&DataType::Float64)?;
    let values = keys.f64()?;
    let mut lo = Vec::with_capacity(values.len());
    let mut hi = Vec::with_capacity(values.len());
    let mut weight = Vec::with_capacity(values.len());
    for x in values {
        match x.map(|x| ends_of(x, pivots, extrapolate)) {
            None => {
                lo.push(None);
                hi.push(None);
                weight.push(Some(0.0));
            }
            Some(Err(unreadable)) => return Ok(Err(unreadable)),
            Some(Ok(ends)) => {
                lo.push(Some(ends.lo));
                hi.push(Some(ends.hi));
                weight.push(Some(ends.weight));
            }
        }
    }
    Ok(Ok(EndsAndWeights {
        lo: Series::new(name.clone(), lo),
        hi: Series::new(name.clone(), hi),
        weight: Series::new(name, weight),
    }))
}

/// Build a list column of `f64` from rows, keeping a null row null.
fn f64_lists(name: PlSmallStr, rows: Vec<Option<Vec<Option<f64>>>>) -> PolarsResult<Series> {
    let values: usize = rows.iter().flatten().map(Vec::len).sum();
    let mut builder = ListPrimitiveChunkedBuilder::<Float64Type>::new(
        name,
        rows.len(),
        values,
        DataType::Float64,
    );
    for row in rows {
        match row {
            None => builder.append_null(),
            Some(row) => builder.append_series(&Series::new(PlSmallStr::EMPTY, row))?,
        }
    }
    Ok(builder.finish().into_series())
}

/// Return `v_lo + w * (v_hi - v_lo)` element by element, in the reads' shape.
///
/// `v_lo` and `v_hi` are the two reads' answers, one per policy or a list
/// per policy, with a miss as NaN. `weight` is in the key's shape: a list
/// per policy where the key is per period, or one value per policy beside a
/// read per period where another key is. A unit-length weight stands for
/// every policy, as a literal key does. A NaN at either end -- a miss -- is a
/// NaN answer, which the caller's miss policy then decides.
///
/// # Errors
///
/// Returns a `ComputeError` when the shapes do not line up.
pub fn interpolated_line(v_lo: &Series, v_hi: &Series, weight: &Series) -> PolarsResult<Series> {
    let name = v_lo.name().clone();
    let line = |lo: f64, hi: f64, w: f64| lo + w * (hi - lo);
    let weight_at = |row: usize| -> usize {
        if weight.len() == 1 {
            0
        } else {
            row
        }
    };
    if !matches!(v_lo.dtype(), DataType::List(_)) {
        let (lo, hi, w) = (v_lo.f64()?, v_hi.f64()?, weight.f64()?);
        let answer: Float64Chunked = lo
            .into_iter()
            .zip(hi)
            .enumerate()
            .map(|(row, (lo, hi))| match (lo, hi, w.get(weight_at(row))) {
                (Some(lo), Some(hi), Some(w)) => Some(line(lo, hi, w)),
                _ => Some(f64::NAN),
            })
            .collect();
        return Ok(answer.with_name(name).into_series());
    }
    let (lo_lists, hi_lists) = (v_lo.list()?, v_hi.list()?);
    let weight_lists = match weight.dtype() {
        DataType::List(_) => Some(weight.list()?),
        _ => None,
    };
    let weight_values = if weight_lists.is_none() {
        Some(weight.f64()?)
    } else {
        None
    };
    let mut rows: Vec<Option<Vec<Option<f64>>>> = Vec::with_capacity(lo_lists.len());
    for row in 0..lo_lists.len() {
        let (Some(lo), Some(hi)) = (lo_lists.get_as_series(row), hi_lists.get_as_series(row))
        else {
            rows.push(None);
            continue;
        };
        let (lo, hi) = (lo.f64()?.clone(), hi.f64()?.clone());
        if lo.len() != hi.len() {
            return Err(polars_err!(
                ComputeError: "the two reads of an interpolated lookup answered {} and {} \
                periods for one policy",
                lo.len(),
                hi.len()
            ));
        }
        let periods: Vec<Option<f64>> = match (&weight_lists, &weight_values) {
            (Some(lists), _) => {
                let Some(w) = lists.get_as_series(weight_at(row)) else {
                    rows.push(None);
                    continue;
                };
                let w = w.f64()?.clone();
                if w.len() != lo.len() {
                    return Err(polars_err!(
                        ComputeError: "an interpolated lookup's key holds {} periods for one \
                        policy and its reads answered {}",
                        w.len(),
                        lo.len()
                    ));
                }
                lo.into_iter()
                    .zip(hi.into_iter())
                    .zip(w.into_iter())
                    .map(|((lo, hi), w)| match (lo, hi, w) {
                        (Some(lo), Some(hi), Some(w)) => Some(line(lo, hi, w)),
                        _ => Some(f64::NAN),
                    })
                    .collect()
            }
            (None, Some(values)) => {
                let w = values.get(weight_at(row));
                lo.into_iter()
                    .zip(hi.into_iter())
                    .map(|(lo, hi)| match (lo, hi, w) {
                        (Some(lo), Some(hi), Some(w)) => Some(line(lo, hi, w)),
                        _ => Some(f64::NAN),
                    })
                    .collect()
            }
            (None, None) => unreachable!("the weight is a list or a value"),
        };
        rows.push(Some(periods));
    }
    f64_lists(name, rows)
}

#[cfg(test)]
mod tests {
    use super::*;

    const PIVOTS: [f64; 4] = [30.0, 35.0, 40.0, 45.0];

    fn ends(x: f64, extrapolate: Extrapolate) -> Ends {
        ends_of(x, &PIVOTS, extrapolate).expect("a readable key")
    }

    #[test]
    fn a_key_between_pivots_lies_on_their_segment() {
        let e = ends(32.5, Extrapolate::Miss);
        assert_eq!((e.lo, e.hi, e.weight), (30.0, 35.0, 0.5));
    }

    #[test]
    fn a_key_on_a_pivot_takes_it_at_both_ends() {
        for pivot in PIVOTS {
            let e = ends(pivot, Extrapolate::Miss);
            assert_eq!((e.lo, e.hi, e.weight), (pivot, pivot, 0.0));
        }
    }

    #[test]
    fn past_the_ends_under_miss_both_ends_are_the_key() {
        for x in [28.0, 47.0, f64::INFINITY, f64::NEG_INFINITY] {
            let e = ends(x, Extrapolate::Miss);
            assert_eq!(e.lo.to_bits(), x.to_bits());
            assert_eq!(e.hi.to_bits(), x.to_bits());
            assert_eq!(e.weight, 0.0);
        }
    }

    #[test]
    fn flat_holds_the_key_to_the_end_pivot() {
        for (x, pivot) in [
            (28.0, 30.0),
            (47.0, 45.0),
            (f64::INFINITY, 45.0),
            (f64::NEG_INFINITY, 30.0),
        ] {
            let e = ends(x, Extrapolate::Flat);
            assert_eq!((e.lo, e.hi, e.weight), (pivot, pivot, 0.0));
        }
    }

    #[test]
    fn linear_carries_the_end_segments_on() {
        let above = ends(47.0, Extrapolate::Linear);
        assert_eq!((above.lo, above.hi), (40.0, 45.0));
        assert_eq!(above.weight, (47.0 - 40.0) / (45.0 - 40.0));
        let below = ends(28.0, Extrapolate::Linear);
        assert_eq!((below.lo, below.hi), (30.0, 35.0));
        assert_eq!(below.weight, (28.0 - 30.0) / (35.0 - 30.0));
    }

    #[test]
    fn a_nan_key_and_an_infinite_one_under_linear_are_unreadable() {
        assert_eq!(
            ends_of(f64::NAN, &PIVOTS, Extrapolate::Flat),
            Err(UnreadableKey::NotANumber)
        );
        assert_eq!(
            ends_of(f64::INFINITY, &PIVOTS, Extrapolate::Linear),
            Err(UnreadableKey::InfiniteUnderLinear)
        );
    }

    #[test]
    fn the_line_is_the_clause_s_order_of_operations() {
        // 0.010 to 0.015 at 32.75 between 30 and 35: rounding the product
        // before the sum gives 0x3f8a1cac083126ea; a fused multiply-add would
        // give 0x3f8a1cac083126e9, one unit lower. Pinned as bits, so a build
        // that fused the two would fail here.
        let w = (32.75_f64 - 30.0) / (35.0 - 30.0);
        let v_lo = Series::new("v".into(), [0.010_f64]);
        let v_hi = Series::new("v".into(), [0.015_f64]);
        let weight = Series::new("w".into(), [w]);
        let got = interpolated_line(&v_lo, &v_hi, &weight).unwrap();
        assert_eq!(
            got.f64().unwrap().get(0).unwrap().to_bits(),
            0x3f8a_1cac_0831_26ea
        );
    }

    #[test]
    fn a_text_or_flag_key_is_refused_never_cast() {
        let text = Series::new("age".into(), ["32.5"]);
        assert!(interpolation_ends(&text, &PIVOTS, Extrapolate::Miss).is_err());
        let flags = Series::new("age".into(), [true]);
        assert!(interpolation_ends(&flags, &PIVOTS, Extrapolate::Miss).is_err());
        let text_lists =
            ListChunked::from_iter([Some(Series::new("".into(), ["32.5"]))]).into_series();
        assert!(interpolation_ends(&text_lists, &PIVOTS, Extrapolate::Miss).is_err());
    }

    #[test]
    fn a_pivot_run_that_is_not_finite_and_ascending_is_refused() {
        let keys = Series::new("age".into(), [32.5]);
        assert!(interpolation_ends(&keys, &[30.0, f64::NAN], Extrapolate::Flat).is_err());
        assert!(interpolation_ends(&keys, &[35.0, 30.0], Extrapolate::Flat).is_err());
    }

    #[test]
    fn a_list_key_keeps_its_slice_s_own_periods() {
        let keys = ListChunked::from_iter([
            Some(Series::new("".into(), [28.0, 30.0])),
            Some(Series::new("".into(), [32.5, 45.0, 47.0])),
            None,
            Some(Series::new("".into(), Vec::<f64>::new())),
        ])
        .into_series();
        let sliced = keys.slice(1, 3);
        let got = interpolation_ends(&sliced, &PIVOTS, Extrapolate::Flat)
            .unwrap()
            .unwrap();
        let lo = got.lo.list().unwrap();
        assert_eq!(lo.len(), 3);
        let first: Vec<Option<f64>> = lo
            .get_as_series(0)
            .unwrap()
            .f64()
            .unwrap()
            .into_iter()
            .collect();
        assert_eq!(first, vec![Some(30.0), Some(45.0), Some(45.0)]);
        assert!(lo.get_as_series(1).is_none());
        assert_eq!(lo.get_as_series(2).unwrap().len(), 0);
    }

    #[test]
    fn a_null_key_has_null_ends_and_a_zero_weight() {
        let keys = Series::new("age".into(), [Some(32.5), None]);
        let got = interpolation_ends(&keys, &PIVOTS, Extrapolate::Miss)
            .unwrap()
            .unwrap();
        assert_eq!(got.lo.f64().unwrap().get(1), None);
        assert_eq!(got.weight.f64().unwrap().get(1), Some(0.0));
    }

    #[test]
    fn a_weight_per_policy_beside_reads_per_period() {
        let v_lo =
            ListChunked::from_iter([Some(Series::new("".into(), [0.01, 0.015]))]).into_series();
        let v_hi =
            ListChunked::from_iter([Some(Series::new("".into(), [0.02, 0.03]))]).into_series();
        let weight = Series::new("w".into(), [0.5]);
        let got = interpolated_line(&v_lo, &v_hi, &weight).unwrap();
        let row: Vec<Option<f64>> = got
            .list()
            .unwrap()
            .get_as_series(0)
            .unwrap()
            .f64()
            .unwrap()
            .into_iter()
            .collect();
        assert_eq!(
            row,
            vec![
                Some(0.01 + 0.5 * (0.02 - 0.01)),
                Some(0.015 + 0.5 * (0.03 - 0.015))
            ]
        );
    }
}
