// SPDX-FileCopyrightText: 2026 Opio Inc.
//
// SPDX-License-Identifier: Apache-2.0

// ABOUTME: Forward and backward fold over a state graph whose states may count their periods
// ABOUTME: Occupancy, cashflows, held reserves and starting values per policy

//! The fold over a state graph whose states may count the periods spent in them.
//!
//! One policy is one life. It starts in the `given` state and, in each period
//! `t = 0 .. T-1`, leaves its state along an edge with that edge's probability
//! or stays. A state may carry a clock: the periods `d` a life has spent in it,
//! which its exit rates and payments may read. Lives entering a clocked state
//! start at `d = 0`; lives that stay move from `d` to `d + 1`, or, when the
//! clock is pooled at `K`, to `min(d + 1, K)`.
//!
//! For each period:
//!
//! 1. lives are in their cells at the start of `t`;
//! 2. beginning-of-period payments go to the lives in a state at the start of `t`;
//! 3. transitions happen during `t` and their payments are made at its end;
//!    exits from one state are dependent, so the stay is `1 - sum(exits)`;
//! 4. end-of-period payments go to the lives in a state at the start of `t`,
//!    discounted one period;
//! 5. mid-period payments go to the mean of the lives in a state at the start
//!    of `t` and those still in it at its end, discounted half a period at
//!    `sqrt(v(t))`.
//!
//! Values fold backward from `V(T) = 0`:
//!
//! ```text
//! V(t, c) = bop(t, c) + v(t) * ( eop(t, c)
//!           + sum_e p_e(t, c) * (b_e(t) + V(t+1, entry(e)))
//!           + p_stay(t, c) * V(t+1, next(c)) )
//!           + sqrt(v(t)) * ( (1 + p_stay(t, c)) / 2 * mid(t, c) )
//! ```
//!
//! the last term added only where the payment is mid-period.
//!
//! and the reserve held in a state at the start of `t` is the sum over its
//! cells of the lives there times their value.
//!
//! # Layout
//!
//! A clocked state's per-cell inputs come as one list per policy in grid
//! layout: period by period, and within a period by the periods in the state. The full
//! grid has `t + 1` cells at period `t` (`T(T+1)/2` over the horizon); a clock
//! pooled at `K` has `K + 1` (`T(K+1)`). An unclocked state's inputs have one
//! value per period. See [`row_width`], [`grid_len`] and [`grid_idx`].
//!
//! # The seed lane
//!
//! A life that starts in a clocked state `seed_d` periods into it runs on
//! its own lane: at period `t` it is at `seed_d + t` (`min(seed_d + t, K)` when
//! pooled), and it never shares a cell with a claim the projection opened,
//! even once both have reached the pooled rung. Its rates and payments come
//! as one value per period. A life that leaves the lane and later re-enters
//! the state lands on the grid at `d = 0`.
//!
//! # Reached cells
//!
//! The layout has cells no life can be in: a state before the first period an
//! edge path from `given` can bring a life there, and more periods in the state
//! than the state has been reachable. With `first(s)` the edge distance from
//! `given` to `s` (for a clocked `given`, whose life starts on the lane, the
//! shortest cycle back to it), the cells of `s` a life can reach at period `t`
//! are those with `t >= first(s)` and `d <= min(t - first(s), K)`; the seed
//! lane is reached at every period. Only reached cells are checked, folded
//! and summed -- whether or not any life is in them -- so a rate or pattern in
//! a cell no life can reach is never read.
//!
//! The caller lays each state's inputs out from its own count of `first(s)`,
//! putting a cell no life reaches in the place of one that is, and sends that
//! count as `first_periods`. The fold refuses a count that is not its own: a
//! cell laid out for another would be read as this one. A state no life is in
//! yet holds `+0.0` lives.
//!
//! # Inputs and outputs
//!
//! [`multistate_clock`] reads, per row: the horizon `T`; the seed's
//! count of periods in the state; the discount factors `v(t)` (one per period); then per
//! edge its probabilities on the grid of its source state, per edge its
//! seed-lane probabilities (empty unless its source is the clocked given
//! state), per payment its pattern, and per payment its seed-lane pattern
//! (empty unless it is paid while in the clocked given state), and then the
//! same four groups past a pooled rung. Every payment is valued at a unit
//! amount; amounts are applied by the caller. It returns a struct of
//! per-period lists over `t = 0 .. T`: occupancy per state, cashflow per
//! payment, held reserve per state and payment, and per payment the value at
//! the starting cell.
//!
//! # The pooled check
//!
//! A clock pooled at `K` puts every life `K` or more periods into the state
//! on one rung, `d = K`, whose rates and payments stand for them all. That
//! is exact only where nothing they read changes from `K` on (the
//! graph-artifact specification, section 17).
//! Where the caller cannot show that from the rates themselves, it also
//! sends the rates past the rung: per edge and per payment, the cells
//! `d = K+1 ..= t` at each period `t > K` (see [`tail_len`] and
//! [`tail_idx`]), and on the seed lane the value at the uncapped periods in
//! the state. In every cell a life can reach, each must equal the rung's value
//! at the same period within [`POOL_TOLERANCE`]; the first that does not is
//! refused, naming the cell. An empty list asks for no check.
//!
//! # Refusals
//!
//! A refusal a model can reach -- a rate outside `[0, 1]`, exits above one, a
//! pooled rung its rates do not stand for, a count of periods below zero or
//! too large to count a projection past -- names the rate, the state and the
//! cell as the model declared them, and no kernel; the caller names the
//! product and the policies. What only a caller can send wrong -- the wrong
//! number of inputs, a list off its layout, a reach that is not the fold's --
//! is the caller's fault, and opens with `multistate_clock: `.

use std::collections::VecDeque;
use std::fmt;
use std::ops::Range;

use polars::prelude::*;
use polars_arrow::array::PrimitiveArray;
use polars_arrow::offset::OffsetsBuffer;
use serde::Deserialize;

use super::slices::{null_for_one_policy, rows_per_policy};

/// Dependent exits that sum to one can leave a stay of -1e-17 by rounding
/// alone; a stay below minus this is exits that sum above one.
const STAY_TOLERANCE: f64 = 1e-12;

/// Rates past a pooled rung that differ from the rung's by more than this
/// mean the rate still reads the periods in the state, or the entry period, past
/// the pool.
///
/// The bound is absolute. Doubles of 8 or more lie more than this apart, so a
/// rate or a payment's pattern of that size past the rung must equal the
/// rung's to the bit; below 8, a few units in the last place pass. A value the
/// caller computes past the rung by the same tree, from the same inputs, as on
/// the rung is equal to the bit whatever its size.
pub const POOL_TOLERANCE: f64 = 1e-15;

/// When a payment while in a state is made within the period.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Timing {
    /// To the lives in the state at the start of the period, undiscounted.
    BeginningOfPeriod,
    /// To the lives in the state at the start of the period, discounted one
    /// period.
    EndOfPeriod,
    /// To the mean of the lives in the state at the start of the period and
    /// those still in it at its end, discounted half a period: `sqrt(v)`, the
    /// force constant within the period.
    MidPeriod,
}

/// The share a mid-period payment is made on: the mean of the lives at the
/// period's start (1) and those still in the state at its end (`stay`).
fn mid_share(stay: f64) -> f64 {
    0.5 * (1.0 + stay)
}

/// One payment stream, valued at a unit amount.
#[derive(Clone, Debug, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum PaymentSpec {
    /// Paid while in `state`; its pattern is laid out like the state's cells.
    Sojourn { state: usize, timing: Timing },
    /// Paid at the end of the period on `edge`; its pattern has one value per
    /// period.
    Transition { edge: usize },
}

/// The graph the fold walks, as the Python side sends it.
#[derive(Clone, Debug, Deserialize)]
pub struct MultistateClockKwargs {
    /// Number of states; states are named by index `0 .. n_states`.
    pub n_states: usize,
    /// Per state: -1 unclocked, 0 full grid, K > 0 pooled from K periods in the state.
    pub clock: Vec<i64>,
    /// Edges as `[from, to]` state indexes, in input order.
    pub edges: Vec<[usize; 2]>,
    /// Payment streams, in input order.
    pub payments: Vec<PaymentSpec>,
    /// The state every policy starts in.
    pub given: usize,
    /// State names in index order, for refusals; empty names them by index.
    #[serde(default)]
    pub state_names: Vec<String>,
    /// Payment names in input order, for refusals; empty names them by index.
    #[serde(default)]
    pub payment_names: Vec<String>,
    /// Per state, the first period a life can be on its grid as the caller
    /// laid the cells out, `None` for no period; empty asks for no check. The
    /// fold walks the edges itself and refuses a count that is not its own
    /// (see the module's reached cells).
    #[serde(default)]
    pub first_periods: Vec<Option<usize>>,
}

/// How a state counts the periods a life has spent in it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Clock {
    /// No clock: one cell per period.
    None,
    /// Every count of periods in the state from 0 to `t` at period `t`.
    Full,
    /// Counts `d >= K` share one pooled rung `d = K`.
    Pooled(usize),
}

impl Clock {
    /// Read a state's kwargs setting; `state` is the state as a refusal names it.
    fn from_setting(state: &str, setting: i64) -> PolarsResult<Self> {
        match setting {
            -1 => Ok(Self::None),
            0 => Ok(Self::Full),
            k => usize::try_from(k).map(Self::Pooled).map_err(|_| {
                refused(format!(
                    "{state} has clock setting {k}; use -1 for no clock, 0 for the full \
                     grid of periods in the state, or K > 0 to pool from K periods in the \
                     state"
                ))
            }),
        }
    }

    /// The periods in the state at `t + 1` of a life at `d` that stays.
    fn next(self, d: usize) -> usize {
        match self {
            Self::None => 0,
            Self::Full => d + 1,
            Self::Pooled(k) => (d + 1).min(k),
        }
    }

    /// The periods in the state at period `t` on the seed lane that starts at `seed_d`.
    fn lane_d(self, seed_d: usize, t: usize) -> usize {
        match self {
            Self::Pooled(k) => (seed_d + t).min(k),
            Self::None | Self::Full => seed_d + t,
        }
    }

    /// What a list in this layout over `horizon` periods holds, for refusals.
    fn layout(self, horizon: usize) -> String {
        match self {
            Self::None => format!("one value per period over {horizon} periods"),
            Self::Full => {
                format!("the grid of periods in the state over {horizon} periods, T(T+1)/2 cells,")
            }
            Self::Pooled(k) => format!(
                "the grid of periods in the state pooled at {k} over {horizon} periods, \
                 T(K+1) cells,"
            ),
        }
    }
}

/// Cells at period t for a clocked state: t + 1 (full) or K + 1 (pooled).
///
/// An unclocked state has one cell per period.
pub fn row_width(clock: &Clock, t: usize) -> usize {
    match *clock {
        Clock::None => 1,
        Clock::Full => t + 1,
        Clock::Pooled(k) => k + 1,
    }
}

/// Length of a grid-layout list over periods 0..T-1.
///
/// `T(T+1)/2` for the full grid, `T(K+1)` pooled at `K`, `T` unclocked.
pub fn grid_len(clock: &Clock, horizon: usize) -> usize {
    match *clock {
        Clock::None => horizon,
        Clock::Full => horizon * (horizon + 1) / 2,
        Clock::Pooled(k) => horizon * (k + 1),
    }
}

/// Index of cell (t, d) in a grid-layout list; d is already capped at K when pooled.
///
/// `t(t+1)/2 + d` for the full grid, `t(K+1) + d` pooled at `K`, and `t` for
/// an unclocked state, whose only cell is `d = 0`. The cells of period `t`
/// start at `grid_len(clock, t)`.
pub fn grid_idx(clock: &Clock, t: usize, d: usize) -> usize {
    match *clock {
        Clock::None => t,
        Clock::Full => t * (t + 1) / 2 + d,
        Clock::Pooled(k) => t * (k + 1) + d,
    }
}

/// Length of a list of the cells past a rung pooled at `K`, over periods 0..T-1.
///
/// The cells `d = K+1 ..= t` at each period `t > K`: `(T-K-1)(T-K)/2` when
/// `T > K + 1`, none otherwise; a clock that does not pool has none.
pub fn tail_len(clock: &Clock, horizon: usize) -> usize {
    match *clock {
        Clock::Pooled(k) if horizon > k + 1 => (horizon - k - 1) * (horizon - k) / 2,
        _ => 0,
    }
}

/// Index of cell (t, d) past a rung pooled at `k`, for `t > k` and `k < d <= t`.
pub fn tail_idx(k: usize, t: usize, d: usize) -> usize {
    (t - k - 1) * (t - k) / 2 + (d - k - 1)
}

/// One policy's inputs, borrowed from the columns.
pub struct RowInputs<'a> {
    /// Number of periods `T`.
    pub horizon: usize,
    /// Periods in the state at `t = 0` of a life that starts in a clocked state.
    pub seed_d: usize,
    /// One-period discount factor per period, length `T`.
    pub v: &'a [f64],
    /// Per edge: length `T` (unclocked source) or `grid_len` of its source.
    pub edge_grid: Vec<&'a [f64]>,
    /// Per edge: length `T` if its source is the clocked given state, else 0.
    pub edge_seed: Vec<&'a [f64]>,
    /// Per payment: `grid_len` of its state for a sojourn, else length `T`.
    pub pay_grid: Vec<&'a [f64]>,
    /// Per payment: length `T` if a sojourn on the clocked given state, else 0.
    pub pay_seed: Vec<&'a [f64]>,
}

/// One policy's answers, each per-period list over `t = 0 .. T`.
#[derive(Debug)]
pub struct RowOutputs {
    /// `[state][t]`: lives in the state at the start of `t`.
    pub occ: Vec<Vec<f64>>,
    /// `[payment][t]`: undiscounted cash paid for period `t`; 0 at `T`.
    pub cf: Vec<Vec<f64>>,
    /// `[state * n_payments + payment][t]`: reserve held in the state at the
    /// start of `t`, including that period's beginning-of-period payments; 0 at `T`.
    pub held: Vec<Vec<f64>>,
    /// `[payment]`: the value at the starting cell, `t = 0`.
    pub v0: Vec<f64>,
}

/// One policy's cells, unreduced: the lives in every cell and, per payment,
/// the value of every cell at a unit amount.
///
/// Layout, with `T` the row's horizon:
///
/// - `lives_grid[s]` has length [`grid_len`]`(clock_s, T + 1)`, covering
///   periods `t = 0 ..= T`; cell `(t, d)` sits at [`grid_idx`]`(clock_s, t, d)`
///   for `d < `[`row_width`]`(clock_s, t)` (`d` capped at `K` when pooled, so
///   the pooled rung `d = K` holds every life `K` or more periods in; an
///   unclocked state has the one cell `d = 0` per period). There is no
///   separate tail past a pooled rung: the fold keeps none.
/// - `lives_lane` has length `T + 1` when the life starts in a clocked state
///   (the seed lane: the starting cohort, `lane_d(seed_d, t)` periods into the
///   given state at `t`), and is empty otherwise. It belongs to the given
///   state, beside that state's grid.
/// - `value_grid[p][s]` and `value_lane[p]` lay out payment `p`'s values
///   exactly as `lives_grid[s]` and `lives_lane`. A value is the cell's
///   reserve at the start of `t`, including that period's beginning-of-period
///   payments; every value at `t = T` is 0.
///
/// A cell no life can reach holds 0 lives and 0 value. So, bit for bit,
/// `occ[s][t]` is the sum of `lives_grid[s]` over period `t`'s cells (from
/// `+0.0`, in `d` order) plus `lives_lane[t]` when `s` is the seeded given
/// state, and `held[s * n_payments + p][t]` is the same sum of lives times
/// values.
#[derive(Clone, Debug, PartialEq)]
pub struct RowCells {
    /// `[state][grid_idx(t, d)]`: lives in the cell at the start of `t`.
    pub lives_grid: Vec<Vec<f64>>,
    /// `[t]`: lives on the seed lane at the start of `t`; empty if unseeded.
    pub lives_lane: Vec<f64>,
    /// `[payment][state][grid_idx(t, d)]`: the cell's value at a unit amount.
    pub value_grid: Vec<Vec<Vec<f64>>>,
    /// `[payment][t]`: the seed lane's value at a unit amount; empty if unseeded.
    pub value_lane: Vec<Vec<f64>>,
}

/// One policy's values past each pooled rung, borrowed from the columns: per
/// edge and per payment, its cells past the rung and its seed lane at the
/// uncapped periods in the state. An empty list asks for no check.
pub struct PoolInputs<'a> {
    /// Per edge: [`tail_len`] of its source, or empty.
    pub edge_grid: Vec<&'a [f64]>,
    /// Per edge: length `T` when its source is the pooled given state, or empty.
    pub edge_seed: Vec<&'a [f64]>,
    /// Per payment: [`tail_len`] of its state for a sojourn, or empty.
    pub pay_grid: Vec<&'a [f64]>,
    /// Per payment: length `T` for a sojourn on the pooled given state, or empty.
    pub pay_seed: Vec<&'a [f64]>,
}

/// Fold one policy forward (occupancy) and backward (values).
///
/// # Errors
///
/// Refuses, as the caller's fault (the refusal opens `multistate_clock: `):
/// kwargs that name a state, an edge or a payment outside the graph, an edge
/// declared twice, a clock setting other than -1, 0 or K > 0, state or payment
/// names that do not name every one, first periods that are not the fold's
/// own walk of the edges from the given state (see the module's reached
/// cells), a list whose length does not match its layout, and a seed on an
/// unclocked given state. Refuses in the model's words: in any cell a life can
/// reach, a probability outside `[0, 1]` or exits that sum above `1` (beyond
/// rounding), naming the edge, the period `t` and the periods in the state `d`
/// (or the seed lane); and a seeded count of periods in the state with no room
/// left to count the projection's periods on from it.
pub fn fold_row(spec: &MultistateClockKwargs, row: &RowInputs) -> PolarsResult<RowOutputs> {
    fold(&Graph::new(spec)?, row)
}

/// [`fold_row`], and the cells it summed: every cell's lives and every
/// cell's value per payment (see [`RowCells`] for the layout).
///
/// The same forward and backward passes as [`fold_row`], so the first member
/// equals its answer field for field.
///
/// # Errors
///
/// Everything [`fold_row`] refuses, in the same words.
pub fn fold_row_cells(
    spec: &MultistateClockKwargs,
    row: &RowInputs,
) -> PolarsResult<(RowOutputs, RowCells)> {
    fold_cells(&Graph::new(spec)?, row)
}

/// The fold over every row of a frame.
///
/// Positional inputs: `[0]` horizon (integer), `[1]` the seed's count of periods in the state
/// (integer), `[2]` discount factors (list), then the edges' grid lists, the
/// edges' seed-lane lists, the payments' grid lists and the payments'
/// seed-lane lists, each in kwargs order, then the same four groups past a
/// pooled rung (see the module's pooled check). A one-row operand beside
/// taller ones covers every policy.
///
/// Returns a struct with fields `occ_{i}`, `cf_{p}` and `held_{i}_{p}` (lists
/// over `t = 0 .. T`) and `v0_{p}` (one value), one row per input row.
///
/// # Errors
///
/// Refuses a null, naming the input; a horizon or a seeded count that is not a
/// whole number per policy, or is below zero; the wrong number of inputs, an
/// input that is not a list where a list is read, and an operand whose height
/// is neither one nor the frame's; everything [`fold_row`] refuses; and a
/// pooled rung the values sent past it differ from by more than
/// [`POOL_TOLERANCE`], naming the rate or the payment's pattern, the cell and
/// the rung. Values sent past a rung for a payment on a move, for a state that
/// does not pool, or on the seed lane of a state the lives do not start in are
/// the caller's fault.
pub fn multistate_clock(inputs: &[Series], kwargs: &MultistateClockKwargs) -> PolarsResult<Series> {
    let graph = Graph::new(kwargs)?;
    let mut fields = Fields::new(kwargs.n_states, kwargs.payments.len());
    let rows = over_rows(inputs, &graph, |row, pool| {
        let out = fold(&graph, row)?;
        check_pool(&graph, row, pool)?;
        fields.push(&out);
        Ok(())
    })?;
    fields.finish(rows)
}

/// The fold's cells over every row of a frame: the inputs, kwargs and
/// refusals of [`multistate_clock`], answered with every cell rather than the
/// sums over them.
///
/// Returns a struct named `multistate_clock_cells`, one row per input row,
/// whose fields are lists of doubles, in this order: `lives__{s}` for each
/// state `s` (that state's grid over `t = 0 ..= T`, laid out by [`grid_idx`]
/// over `T + 1` periods), `lives__lane` (the seed lane over `t = 0 ..= T`,
/// empty when the life starts unclocked), then for each payment `p`
/// `value__{p}__{s}` for each state and `value__{p}__lane`, laid out the same.
/// See [`RowCells`].
///
/// # Errors
///
/// Everything [`multistate_clock`] refuses, in the same words.
pub fn multistate_clock_cells(
    inputs: &[Series],
    kwargs: &MultistateClockKwargs,
) -> PolarsResult<Series> {
    let graph = Graph::new(kwargs)?;
    let mut fields = CellFields::new(kwargs.n_states, kwargs.payments.len());
    let rows = over_rows(inputs, &graph, |row, pool| {
        let (_, cells) = fold_cells(&graph, row)?;
        check_pool(&graph, row, pool)?;
        fields.push(&cells);
        Ok(())
    })?;
    fields.finish(rows)
}

/// Read the plugin's positional inputs and hand each row to `each`, in order;
/// returns the number of rows.
fn over_rows(
    inputs: &[Series],
    graph: &Graph,
    mut each: impl FnMut(&RowInputs, &PoolInputs) -> PolarsResult<()>,
) -> PolarsResult<usize> {
    let kwargs = graph.spec;
    let n_edges = kwargs.edges.len();
    let n_pay = kwargs.payments.len();
    let mut names = graph.list_input_names();
    names.extend(graph.pool_input_names());
    if inputs.len() != 2 + names.len() {
        return Err(refused(format!(
            "expected {} inputs (horizon, the seed's count of periods in the state, \
             discount factors, {n_edges} edges twice, {n_pay} payments twice, then the \
             edges and payments twice again past a pooled rung); got {}",
            2 + names.len(),
            inputs.len()
        )));
    }
    let operands = rows_per_policy(inputs, true)?;
    let rows = if operands.iter().any(|series| series.is_empty()) {
        0
    } else {
        operands
            .iter()
            .map(|series| series.len())
            .max()
            .unwrap_or(0)
    };
    if rows == 0 {
        return Ok(0);
    }
    let horizons = counts(&operands[0], "the horizon")?;
    let seeds = counts(
        &operands[1],
        "the count of periods in the state at valuation",
    )?;
    let lists = operands[2..]
        .iter()
        .zip(&names)
        .map(|(series, name)| FlatLists::new(series, name))
        .collect::<PolarsResult<Vec<_>>>()?;
    let at = |base: usize, count: usize, r: usize| {
        (base..base + count)
            .map(|k| lists[k].row(r))
            .collect::<Vec<_>>()
    };
    let past = 1 + 2 * (n_edges + n_pay);
    for r in 0..rows {
        let row = RowInputs {
            horizon: horizons[r],
            seed_d: seeds[r],
            v: lists[0].row(r),
            edge_grid: at(1, n_edges, r),
            edge_seed: at(1 + n_edges, n_edges, r),
            pay_grid: at(1 + 2 * n_edges, n_pay, r),
            pay_seed: at(1 + 2 * n_edges + n_pay, n_pay, r),
        };
        let pool = PoolInputs {
            edge_grid: at(past, n_edges, r),
            edge_seed: at(past + n_edges, n_edges, r),
            pay_grid: at(past + 2 * n_edges, n_pay, r),
            pay_seed: at(past + 2 * n_edges + n_pay, n_pay, r),
        };
        each(&row, &pool)?;
    }
    Ok(rows)
}

/// A refusal of the caller's own making: inputs or kwargs the kernel's
/// contract excludes, which no model can cause. It opens with the kernel's
/// name, so the fault is traced to it.
fn refused(message: String) -> PolarsError {
    PolarsError::ComputeError(format!("multistate_clock: {message}").into())
}

/// A refusal a model can reach -- a rate outside `[0, 1]`, exits above one, a
/// pooled rung its rates do not stand for, a count of periods out of range --
/// said in the model's words with no kernel name; the caller names the
/// product and the policies.
fn model_refusal(message: String) -> PolarsError {
    PolarsError::ComputeError(message.into())
}

/// `text` with its first letter a capital, to open a sentence with it.
fn capitalised(text: &str) -> String {
    let mut chars = text.chars();
    chars.next().map_or_else(String::new, |first| {
        first.to_uppercase().chain(chars).collect()
    })
}

/// The largest count of periods the caller can hold: it adds the seed lane's
/// count, `seed_d + t`, in a signed 64-bit integer before the fold reads it.
const LARGEST_COUNT: usize = i64::MAX as usize;

/// A state as a refusal names it: `'disabled'`, or `state 1` when unnamed.
fn named_state(spec: &MultistateClockKwargs, s: usize) -> String {
    spec.state_names
        .get(s)
        .map_or_else(|| format!("state {s}"), |name| format!("'{name}'"))
}

/// An edge as a refusal names it: `'active' -> 'disabled'`, or `0->1` when
/// the states are unnamed.
fn named_edge(spec: &MultistateClockKwargs, from: usize, to: usize) -> String {
    let names = &spec.state_names;
    match (names.get(from), names.get(to)) {
        (Some(from), Some(to)) => format!("'{from}' -> '{to}'"),
        _ => format!("{from}->{to}"),
    }
}

/// A payment as a refusal names it: `'benefit'`, or `payment 0` when unnamed.
fn named_payment(spec: &MultistateClockKwargs, p: usize) -> String {
    spec.payment_names
        .get(p)
        .map_or_else(|| format!("payment {p}"), |name| format!("'{name}'"))
}

/// Where in a state a cell sits, for refusals.
#[derive(Clone, Copy)]
enum Where {
    Unclocked,
    Grid(usize),
    Lane(usize),
}

impl fmt::Display for Where {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Unclocked => Ok(()),
            Self::Grid(d) => write!(f, ", d={d}"),
            Self::Lane(d) => write!(f, ", d={d} on the seed lane"),
        }
    }
}

/// The kwargs, checked once: each state's clock and the edges out of it.
struct Graph<'a> {
    spec: &'a MultistateClockKwargs,
    clocks: Vec<Clock>,
    out_edges: Vec<Vec<usize>>,
    /// The given state carries a clock, so the life starts on the seed lane.
    seeded: bool,
    /// Per state, the first period a life can be in its grid; `None` when no
    /// life ever can.
    first: Vec<Option<usize>>,
}

impl<'a> Graph<'a> {
    fn new(spec: &'a MultistateClockKwargs) -> PolarsResult<Self> {
        let n = spec.n_states;
        if !spec.state_names.is_empty() && spec.state_names.len() != n {
            return Err(refused(format!(
                "{n} states but {} state names; give one per state, or none",
                spec.state_names.len()
            )));
        }
        if !spec.payment_names.is_empty() && spec.payment_names.len() != spec.payments.len() {
            return Err(refused(format!(
                "{} payments but {} payment names; give one per payment, or none",
                spec.payments.len(),
                spec.payment_names.len()
            )));
        }
        if spec.clock.len() != n {
            return Err(refused(format!(
                "{n} states but {} clock settings; give one per state",
                spec.clock.len()
            )));
        }
        let clocks = spec
            .clock
            .iter()
            .enumerate()
            .map(|(s, &k)| Clock::from_setting(&named_state(spec, s), k))
            .collect::<PolarsResult<Vec<_>>>()?;
        let mut out_edges = vec![Vec::new(); n];
        for (e, &[from, to]) in spec.edges.iter().enumerate() {
            if from >= n || to >= n {
                return Err(refused(format!(
                    "edge {e}, {} -> {}, names a state outside the {n} states",
                    named_state(spec, from),
                    named_state(spec, to)
                )));
            }
            if spec.edges[..e].contains(&[from, to]) {
                return Err(refused(format!(
                    "the edge {} is declared twice",
                    named_edge(spec, from, to)
                )));
            }
            out_edges[from].push(e);
        }
        for (p, payment) in spec.payments.iter().enumerate() {
            match *payment {
                PaymentSpec::Sojourn { state, .. } if state >= n => {
                    return Err(refused(format!(
                        "{} is paid while in state {state}, outside the {n} states",
                        named_payment(spec, p)
                    )));
                }
                PaymentSpec::Transition { edge } if edge >= spec.edges.len() => {
                    return Err(refused(format!(
                        "{} is paid on edge {edge}, outside the {} edges",
                        named_payment(spec, p),
                        spec.edges.len()
                    )));
                }
                _ => {}
            }
        }
        if spec.given >= n {
            return Err(refused(format!(
                "the given state {} is outside the {n} states",
                spec.given
            )));
        }
        let seeded = clocks[spec.given] != Clock::None;
        let first = first_periods(spec, &out_edges, seeded);
        check_reach(spec, &first)?;
        Ok(Self {
            spec,
            clocks,
            out_edges,
            seeded,
            first,
        })
    }

    /// The periods in the state of the cells of `s` a life can reach at
    /// period `t` on the grid: none before the state's first period, then
    /// `0 ..= t - first`, capped at the pooled rung; an unclocked state's one
    /// cell.
    fn reached(&self, s: usize, t: usize) -> Range<usize> {
        let Some(since) = self.first[s].and_then(|first| t.checked_sub(first)) else {
            return 0..0;
        };
        let top = match self.clocks[s] {
            Clock::None => 0,
            Clock::Full => since,
            Clock::Pooled(k) => since.min(k),
        };
        0..top + 1
    }

    fn n_states(&self) -> usize {
        self.spec.n_states
    }

    /// Does state `s` have a seed lane?
    fn on_lane(&self, s: usize) -> bool {
        self.seeded && s == self.spec.given
    }

    /// A state as a refusal names it: `'disabled'`, or `state 1` when unnamed.
    fn state_name(&self, s: usize) -> String {
        named_state(self.spec, s)
    }

    /// An edge as a refusal names it: `'active' -> 'disabled'`, or `0->1`
    /// when the states are unnamed.
    fn edge_name(&self, e: usize) -> String {
        let [from, to] = self.spec.edges[e];
        named_edge(self.spec, from, to)
    }

    /// A payment as a refusal names it: `'benefit'`, or `payment 0` when unnamed.
    fn payment_name(&self, p: usize) -> String {
        named_payment(self.spec, p)
    }

    /// An edge's rate as a refusal names it, as the caller does too: `the
    /// rate on 'active' -> 'dead'`, `the seed-lane rate on ...`, or `the rate
    /// on edge 0->1` when the states are unnamed. A force reaches the fold as
    /// the probability the caller converts it to; the caller, which knows the
    /// edge is a force, says so.
    fn edge_input(&self, e: usize, lane: bool) -> String {
        let lane = if lane { "seed-lane " } else { "" };
        let edge = self.edge_name(e);
        if self.spec.state_names.is_empty() {
            return format!("the {lane}rate on edge {edge}");
        }
        format!("the {lane}rate on {edge}")
    }

    fn pay_input(&self, p: usize, lane: bool) -> String {
        let lane = if lane { "seed-lane " } else { "" };
        format!("the {lane}pattern of {}", self.payment_name(p))
    }

    /// The list inputs' names in positional order, after horizon and seed.
    fn list_input_names(&self) -> Vec<String> {
        let edges = 0..self.spec.edges.len();
        let payments = 0..self.spec.payments.len();
        std::iter::once("the discount factors".to_string())
            .chain(edges.clone().map(|e| self.edge_input(e, false)))
            .chain(edges.map(|e| self.edge_input(e, true)))
            .chain(payments.clone().map(|p| self.pay_input(p, false)))
            .chain(payments.map(|p| self.pay_input(p, true)))
            .collect()
    }

    /// The pooled check's list inputs' names, in positional order after the
    /// fold's own.
    fn pool_input_names(&self) -> Vec<String> {
        let past = |what: String| format!("{what} past the pooled rung");
        let edges = 0..self.spec.edges.len();
        let payments = 0..self.spec.payments.len();
        edges
            .clone()
            .map(|e| past(self.edge_input(e, false)))
            .chain(edges.map(|e| past(self.edge_input(e, true))))
            .chain(payments.clone().map(|p| past(self.pay_input(p, false))))
            .chain(payments.map(|p| past(self.pay_input(p, true))))
            .collect()
    }

    /// The timing of payment `p` when it is paid while in state `s`.
    fn sojourn_on(&self, p: usize, s: usize) -> Option<Timing> {
        match self.spec.payments[p] {
            PaymentSpec::Sojourn { state, timing } if state == s => Some(timing),
            _ => None,
        }
    }

    fn check_probability(&self, e: usize, pe: f64, t: usize, at: Where) -> PolarsResult<()> {
        if (0.0..=1.0).contains(&pe) {
            return Ok(());
        }
        Err(model_refusal(format!(
            "{} at t={t}{at} is {pe}, outside [0, 1]",
            self.edge_input(e, false)
        )))
    }

    fn check_stay(&self, s: usize, stay: f64, t: usize, at: Where) -> PolarsResult<()> {
        if stay >= -STAY_TOLERANCE {
            return Ok(());
        }
        let edges: Vec<String> = self.out_edges[s]
            .iter()
            .map(|&e| self.edge_name(e))
            .collect();
        Err(model_refusal(format!(
            "the exits from {} at t={t}{at} sum to {}, above 1 (edges {}); exits from \
             one state share its lives, so their probabilities within a period sum to at most 1",
            self.state_name(s),
            1.0 - stay,
            edges.join(", ")
        )))
    }
}

/// The first period a life can be in each state's grid.
///
/// A life is first anywhere in a state at the state's breadth-first edge
/// distance from `given`, and stays reachable there from then on. The grid of
/// an unclocked `given` holds the life from period 0; a clocked `given` holds
/// it on the seed lane, so its grid is first reached by a life that leaves and
/// comes back, at the length of the shortest cycle through it.
fn first_periods(
    spec: &MultistateClockKwargs,
    out_edges: &[Vec<usize>],
    seeded: bool,
) -> Vec<Option<usize>> {
    let mut first = vec![None; spec.n_states];
    first[spec.given] = Some(0);
    let mut queue = VecDeque::from([spec.given]);
    while let Some(from) = queue.pop_front() {
        let next = first[from].map(|period| period + 1);
        for &e in &out_edges[from] {
            let to = spec.edges[e][1];
            if first[to].is_none() {
                first[to] = next;
                queue.push_back(to);
            }
        }
    }
    if seeded {
        first[spec.given] = spec
            .edges
            .iter()
            .filter(|&&[_, to]| to == spec.given)
            .filter_map(|&[from, _]| first[from].map(|period| period + 1))
            .min();
    }
    first
}

/// Refuse a caller whose cells were laid out for a reach that is not the fold's.
///
/// The caller lays each state's rates out from its own count of the first
/// period a life can be on the grid, and puts a cell no life reaches in the
/// place of one that is. Were its count later than the fold's, a cell a life
/// reaches would hold a rate laid out for another, and the fold would answer
/// from it; earlier, a rate would be evaluated where no life can be. Neither
/// is a model's doing, so a disagreement is the caller's fault, refused naming
/// the state and both periods. An empty list asks for no check.
fn check_reach(spec: &MultistateClockKwargs, first: &[Option<usize>]) -> PolarsResult<()> {
    if spec.first_periods.is_empty() {
        return Ok(());
    }
    if spec.first_periods.len() != first.len() {
        return Err(refused(format!(
            "{} states but {} first periods; give one per state, or none",
            first.len(),
            spec.first_periods.len()
        )));
    }
    let when = |at: Option<usize>| {
        at.map_or_else(
            || "at no period".to_string(),
            |t| format!("from period {t}"),
        )
    };
    for (s, (&sent, &walked)) in spec.first_periods.iter().zip(first).enumerate() {
        if sent != walked {
            return Err(refused(format!(
                "internal invariant violation: the plan expects a life on the grid of {} \
                 {}, and the edges from the given state bring one there {}. The plan lays \
                 a rate out only where it expects a life, so the two must agree; this is a \
                 fault in the fold's plan, not in the model",
                named_state(spec, s),
                when(sent),
                when(walked)
            )));
        }
    }
    Ok(())
}

/// One number per cell: each state's grid over periods `0 ..= T`, and the
/// seed lane over `0 ..= T` (empty when the life starts unclocked).
struct Cells {
    grid: Vec<Vec<f64>>,
    lane: Vec<f64>,
}

impl Cells {
    fn zeros(graph: &Graph, horizon: usize) -> Self {
        Self {
            grid: graph
                .clocks
                .iter()
                .map(|clock| vec![0.0; grid_len(clock, horizon + 1)])
                .collect(),
            lane: if graph.seeded {
                vec![0.0; horizon + 1]
            } else {
                Vec::new()
            },
        }
    }
}

fn fold(graph: &Graph, row: &RowInputs) -> PolarsResult<RowOutputs> {
    passes(graph, row, false).map(|(out, _, _)| out)
}

/// The fold, and every cell's lives and every cell's value per payment.
fn fold_cells(graph: &Graph, row: &RowInputs) -> PolarsResult<(RowOutputs, RowCells)> {
    let (out, lives, values) = passes(graph, row, true)?;
    let (value_grid, value_lane) = values.into_iter().map(|v| (v.grid, v.lane)).unzip();
    let cells = RowCells {
        lives_grid: lives.grid,
        lives_lane: lives.lane,
        value_grid,
        value_lane,
    };
    Ok((out, cells))
}

/// The forward pass and each payment's backward pass, once. With `keep`, it
/// also hands back each payment's values cell by cell (otherwise none).
fn passes(
    graph: &Graph,
    row: &RowInputs,
    keep: bool,
) -> PolarsResult<(RowOutputs, Cells, Vec<Cells>)> {
    check_row(graph, row)?;
    let horizon = row.horizon;
    let n_pay = graph.spec.payments.len();
    let lives = forward(graph, row)?;
    let mut out = RowOutputs {
        occ: occupancy(graph, &lives, horizon),
        cf: vec![vec![0.0; horizon + 1]; n_pay],
        held: vec![vec![0.0; horizon + 1]; graph.n_states() * n_pay],
        v0: vec![0.0; n_pay],
    };
    // Each payment's backward fold writes every reached cell before T and reads
    // only reached cells, and the cells at T stay 0, so one buffer serves every
    // payment in turn.
    let mut values = Cells::zeros(graph, horizon);
    let mut kept = Vec::new();
    for p in 0..n_pay {
        backward(graph, row, p, &mut values);
        accumulate(graph, row, p, &lives, &values, &mut out);
        if keep {
            // Handed back, a payment's values start from a fresh buffer, so a
            // cell no life reaches holds 0 rather than an earlier payment's value.
            kept.push(std::mem::replace(&mut values, Cells::zeros(graph, horizon)));
        }
    }
    Ok((out, lives, kept))
}

/// Refuse a seed the given state cannot hold and any list off its layout.
fn check_row(graph: &Graph, row: &RowInputs) -> PolarsResult<()> {
    let spec = graph.spec;
    let horizon = row.horizon;
    if !graph.seeded && row.seed_d != 0 {
        return Err(refused(format!(
            "{} has no clock, so seed_d={} cannot place it",
            graph.state_name(spec.given),
            row.seed_d
        )));
    }
    if row.seed_d > LARGEST_COUNT - horizon {
        return Err(model_refusal(format!(
            "the count of periods in the state at valuation is {} for one policy, and \
             counting the {horizon} periods of its projection past it would pass \
             {LARGEST_COUNT}, the largest count the periods are added in; a count of the \
             periods a life has already spent in a state is far smaller",
            row.seed_d
        )));
    }
    let n_edges = spec.edges.len();
    let n_pay = spec.payments.len();
    let counts = [
        row.edge_grid.len(),
        row.edge_seed.len(),
        row.pay_grid.len(),
        row.pay_seed.len(),
    ];
    if counts != [n_edges, n_edges, n_pay, n_pay] {
        return Err(refused(format!(
            "a row carries {counts:?} edge, seed-lane edge, payment and seed-lane payment \
             lists for {n_edges} edges and {n_pay} payments"
        )));
    }
    let per_period = Clock::None.layout(horizon);
    let lane = |on_lane: bool| {
        if on_lane {
            (horizon, format!("the seed lane, {per_period},"))
        } else {
            (
                0,
                "only an input on the clocked given state has a seed lane, so it".to_string(),
            )
        }
    };
    expect_len("the discount factors", row.v.len(), horizon, &per_period)?;
    for e in 0..n_edges {
        let source = spec.edges[e][0];
        let clock = graph.clocks[source];
        expect_len(
            &graph.edge_input(e, false),
            row.edge_grid[e].len(),
            grid_len(&clock, horizon),
            &clock.layout(horizon),
        )?;
        let (want, layout) = lane(graph.on_lane(source));
        expect_len(
            &graph.edge_input(e, true),
            row.edge_seed[e].len(),
            want,
            &layout,
        )?;
    }
    for p in 0..n_pay {
        let (want, layout, on_lane) = match spec.payments[p] {
            PaymentSpec::Sojourn { state, .. } => {
                let clock = graph.clocks[state];
                (
                    grid_len(&clock, horizon),
                    clock.layout(horizon),
                    graph.on_lane(state),
                )
            }
            PaymentSpec::Transition { .. } => (horizon, per_period.clone(), false),
        };
        expect_len(
            &graph.pay_input(p, false),
            row.pay_grid[p].len(),
            want,
            &layout,
        )?;
        let (want, layout) = lane(on_lane);
        expect_len(
            &graph.pay_input(p, true),
            row.pay_seed[p].len(),
            want,
            &layout,
        )?;
    }
    Ok(())
}

fn expect_len(what: &str, got: usize, want: usize, layout: &str) -> PolarsResult<()> {
    if got == want {
        return Ok(());
    }
    Err(refused(format!(
        "{what}: {got} values for one policy, where {layout} needs {want}"
    )))
}

/// Refuse a pooled rung whose rates or patterns are not the same in every
/// cell a life can reach past it (see the module's pooled check).
fn check_pool(graph: &Graph, row: &RowInputs, pool: &PoolInputs) -> PolarsResult<()> {
    let spec = graph.spec;
    let (n_edges, n_pay) = (spec.edges.len(), spec.payments.len());
    let counts = [
        pool.edge_grid.len(),
        pool.edge_seed.len(),
        pool.pay_grid.len(),
        pool.pay_seed.len(),
    ];
    if counts != [n_edges, n_edges, n_pay, n_pay] {
        return Err(refused(format!(
            "a row carries {counts:?} lists past a pooled rung for {n_edges} edges and \
             {n_pay} payments"
        )));
    }
    for e in 0..n_edges {
        let source = spec.edges[e][0];
        let what = graph.edge_input(e, false);
        let grid = (pool.edge_grid[e], row.edge_grid[e]);
        check_past_grid(graph, source, row.horizon, grid, &what)?;
        check_past_lane(
            graph,
            source,
            row,
            (pool.edge_seed[e], row.edge_seed[e]),
            &what,
        )?;
    }
    for p in 0..n_pay {
        let what = format!("the pattern of {}", graph.payment_name(p));
        match spec.payments[p] {
            PaymentSpec::Sojourn { state, .. } => {
                let grid = (pool.pay_grid[p], row.pay_grid[p]);
                check_past_grid(graph, state, row.horizon, grid, &what)?;
                check_past_lane(
                    graph,
                    state,
                    row,
                    (pool.pay_seed[p], row.pay_seed[p]),
                    &what,
                )?;
            }
            PaymentSpec::Transition { .. } => {
                if !pool.pay_grid[p].is_empty() || !pool.pay_seed[p].is_empty() {
                    return Err(refused(format!(
                        "{what} past a pooled rung was sent, but a payment on a move takes \
                         one value per period and reads no clock"
                    )));
                }
            }
        }
    }
    Ok(())
}

/// Hold the cells past state `s`'s pooled rung to the rung, period by period.
/// `(past, grid)` are the values past the rung and the state's grid.
fn check_past_grid(
    graph: &Graph,
    s: usize,
    horizon: usize,
    (past, grid): (&[f64], &[f64]),
    what: &str,
) -> PolarsResult<()> {
    if past.is_empty() {
        return Ok(());
    }
    let clock = graph.clocks[s];
    let Clock::Pooled(k) = clock else {
        return Err(refused(format!(
            "{what} past a pooled rung was sent, but {} is not pooled",
            graph.state_name(s)
        )));
    };
    expect_len(
        &format!("{what} past the pooled rung"),
        past.len(),
        tail_len(&clock, horizon),
        &format!(
            "the cells past the rung pooled at {k} over {horizon} periods, (T-K-1)(T-K)/2 cells,"
        ),
    )?;
    let Some(first) = graph.first[s] else {
        return Ok(());
    };
    for t in (k + 1)..horizon {
        let Some(since) = t.checked_sub(first) else {
            continue;
        };
        let rung = grid[grid_idx(&clock, t, k)];
        for d in (k + 1)..=since {
            let value = past[tail_idx(k, t, d)];
            if (value - rung).abs() <= POOL_TOLERANCE {
                continue;
            }
            let cell = format!(
                "at t={t}, d={d} it is {value}, and at t={t}, d={k} -- the pooled rung -- it is \
                 {rung}"
            );
            return Err(pool_refused(graph, s, k, what, &cell));
        }
    }
    Ok(())
}

/// Hold the seed lane past state `s`'s pooled rung to the rung, period by
/// period. `(past, lane)` are the lane at the uncapped periods in the state and
/// the lane the fold reads.
fn check_past_lane(
    graph: &Graph,
    s: usize,
    row: &RowInputs,
    (past, lane): (&[f64], &[f64]),
    what: &str,
) -> PolarsResult<()> {
    if past.is_empty() {
        return Ok(());
    }
    let clock = graph.clocks[s];
    let Clock::Pooled(k) = clock else {
        return Err(refused(format!(
            "{what} on the seed lane past a pooled rung was sent, but {} is not pooled",
            graph.state_name(s)
        )));
    };
    if !graph.on_lane(s) {
        return Err(refused(format!(
            "{what} on the seed lane past a pooled rung was sent, but the lives do not \
             start in {}",
            graph.state_name(s)
        )));
    }
    expect_len(
        &format!("{what} on the seed lane past the pooled rung"),
        past.len(),
        row.horizon,
        &Clock::None.layout(row.horizon),
    )?;
    for t in 0..row.horizon {
        let d = row.seed_d + t;
        if d <= k {
            continue;
        }
        let (value, rung) = (past[t], lane[t]);
        if (value - rung).abs() <= POOL_TOLERANCE {
            continue;
        }
        let cell = format!(
            "on the seed lane at t={t}, d={d} it is {value}, and on the pooled rung (d={k}) it \
             is {rung}"
        );
        return Err(pool_refused(graph, s, k, what, &cell));
    }
    Ok(())
}

/// The refusal for a pooled rung its rates or patterns do not stand for.
///
/// It gives both honest moves: write into the rate that it is the same from
/// `K` on, if the basis means it to be, or pool later or not at all. Capping
/// a rate the basis does not mean to cap would value another basis.
fn pool_refused(graph: &Graph, s: usize, k: usize, what: &str, cell: &str) -> PolarsError {
    let state = graph.state_name(s);
    let what = capitalised(what);
    model_refusal(format!(
        "{state} pools every life {k} or more periods into the state on one rung \
         (ultimate_after={k}), so the rates and patterns there must be the same however long \
         past {k} periods the life has been in {state} and whenever it entered. {what} is \
         not: {cell}. If the basis means it to be the same from {k} periods on, write that \
         into it: cap the periods in the state at {k}, or compare them only with numbers \
         written into it that every count from {k} on meets alike, and key the rest on \
         values every life on the rung shares, such as attained age, not a value fixed at \
         entry. If it is not the same, pool from a later period, or drop ultimate_after for \
         the full grid."
    ))
}

/// Lives per cell over `t = 0 ..= T`, checking every probability in a
/// reached cell on the way.
fn forward(graph: &Graph, row: &RowInputs) -> PolarsResult<Cells> {
    let mut lives = Cells::zeros(graph, row.horizon);
    if graph.seeded {
        lives.lane[0] = 1.0;
    } else {
        lives.grid[graph.spec.given][0] = 1.0;
    }
    for t in 0..row.horizon {
        for s in 0..graph.n_states() {
            let clock = graph.clocks[s];
            let here = grid_idx(&clock, t, 0);
            let there = grid_idx(&clock, t + 1, 0);
            for d in graph.reached(s, t) {
                let at = if clock == Clock::None {
                    Where::Unclocked
                } else {
                    Where::Grid(d)
                };
                let x = lives.grid[s][here + d];
                let stay = leave(graph, &mut lives.grid, s, t, at, x, |e| {
                    row.edge_grid[e][here + d]
                })?;
                lives.grid[s][there + clock.next(d)] += x * stay;
            }
        }
        if graph.seeded {
            let s = graph.spec.given;
            let at = Where::Lane(graph.clocks[s].lane_d(row.seed_d, t));
            let x = lives.lane[t];
            let stay = leave(graph, &mut lives.grid, s, t, at, x, |e| row.edge_seed[e][t])?;
            lives.lane[t + 1] += x * stay;
        }
    }
    Ok(lives)
}

/// Move the `x` lives of one cell of state `s` along its exits into the
/// entry cells at `t + 1`, and return the probability of staying.
fn leave(
    graph: &Graph,
    grid: &mut [Vec<f64>],
    s: usize,
    t: usize,
    at: Where,
    x: f64,
    prob: impl Fn(usize) -> f64,
) -> PolarsResult<f64> {
    let mut stay = 1.0;
    for &e in &graph.out_edges[s] {
        let pe = prob(e);
        graph.check_probability(e, pe, t, at)?;
        stay -= pe;
        let to = graph.spec.edges[e][1];
        grid[to][grid_idx(&graph.clocks[to], t + 1, 0)] += x * pe;
    }
    graph.check_stay(s, stay, t, at)?;
    Ok(stay)
}

/// Each state's lives at the start of each period, summed over its reached
/// cells (no life is ever moved into any other).
fn occupancy(graph: &Graph, lives: &Cells, horizon: usize) -> Vec<Vec<f64>> {
    (0..graph.n_states())
        .map(|s| {
            let clock = graph.clocks[s];
            (0..=horizon)
                .map(|t| {
                    let here = grid_idx(&clock, t, 0);
                    let reached = graph.reached(s, t);
                    // Summed from +0.0: `Iterator::sum` over doubles starts from
                    // -0.0, so a state no life has reached yet would hold -0.0
                    // lives, which no tolerance sees and a sign test does.
                    let cells = lives.grid[s][here + reached.start..here + reached.end]
                        .iter()
                        .fold(0.0, |total, x| total + x);
                    if graph.on_lane(s) {
                        cells + lives.lane[t]
                    } else {
                        cells
                    }
                })
                .collect()
        })
        .collect()
}

/// One period of payment `p`'s backward fold: what a cell's value is made of.
struct Period<'g, 'a> {
    graph: &'g Graph<'a>,
    t: usize,
    v: f64,
    /// A transition payment: its edge and its cash this period.
    transfer: Option<(usize, f64)>,
}

impl Period<'_, '_> {
    /// `V(t, c)` of a cell of state `s` from the values at `t + 1`.
    ///
    /// `paid` is the sojourn payment's cash in this cell, `prob(e)` the
    /// cell's probability on edge `e`, and `stayed` the value at `next(c)`.
    fn value(
        &self,
        s: usize,
        paid: Option<(Timing, f64)>,
        prob: impl Fn(usize) -> f64,
        after: &[Vec<f64>],
        stayed: f64,
    ) -> f64 {
        let graph = self.graph;
        let (bop, eop, mid) = match paid {
            Some((Timing::BeginningOfPeriod, cash)) => (cash, 0.0, None),
            Some((Timing::EndOfPeriod, cash)) => (0.0, cash, None),
            Some((Timing::MidPeriod, cash)) => (0.0, 0.0, Some(cash)),
            None => (0.0, 0.0, None),
        };
        let mut stay = 1.0;
        let mut tail = 0.0;
        for &e in &graph.out_edges[s] {
            let pe = prob(e);
            stay -= pe;
            let cash = match self.transfer {
                Some((edge, cash)) if edge == e => cash,
                _ => 0.0,
            };
            let to = graph.spec.edges[e][1];
            tail += pe * (cash + after[to][grid_idx(&graph.clocks[to], self.t + 1, 0)]);
        }
        tail += stay * stayed;
        let value = bop + self.v * (eop + tail);
        // Added only for a mid-period payment, so every other value keeps its
        // bits, the sign of a zero included.
        match mid {
            Some(cash) => value + self.v.sqrt() * (mid_share(stay) * cash),
            None => value,
        }
    }
}

/// Fill `values` with payment `p`'s value per reached cell at a unit amount,
/// folding back from `V(T) = 0`. Every state's period `t + 1` is complete
/// before any cell at `t` is computed. A reached cell reads only reached cells
/// at `t + 1` (its exits' entry cells and its own next cell), so the cells left
/// unwritten -- holding an earlier payment's values -- are never read.
fn backward(graph: &Graph, row: &RowInputs, p: usize, values: &mut Cells) {
    let pattern = row.pay_grid[p];
    for t in (0..row.horizon).rev() {
        let period = Period {
            graph,
            t,
            v: row.v[t],
            transfer: match graph.spec.payments[p] {
                PaymentSpec::Transition { edge } => Some((edge, pattern[t])),
                PaymentSpec::Sojourn { .. } => None,
            },
        };
        for s in 0..graph.n_states() {
            let clock = graph.clocks[s];
            let here = grid_idx(&clock, t, 0);
            let there = grid_idx(&clock, t + 1, 0);
            let timing = graph.sojourn_on(p, s);
            for d in graph.reached(s, t) {
                let i = here + d;
                let value = period.value(
                    s,
                    timing.map(|timing| (timing, pattern[i])),
                    |e| row.edge_grid[e][i],
                    &values.grid,
                    values.grid[s][there + clock.next(d)],
                );
                values.grid[s][i] = value;
            }
        }
        if graph.seeded {
            let s = graph.spec.given;
            let value = period.value(
                s,
                graph
                    .sojourn_on(p, s)
                    .map(|timing| (timing, row.pay_seed[p][t])),
                |e| row.edge_seed[e][t],
                &values.grid,
                values.lane[t + 1],
            );
            values.lane[t] = value;
        }
    }
}

/// The share of a cell's lives in state `s` still in it at the period's end:
/// one less each exit's probability, in the order of the state's moves, as
/// [`leave`] and [`Period::value`] subtract them, so the same bits.
fn stay_of(graph: &Graph, s: usize, prob: impl Fn(usize) -> f64) -> f64 {
    graph.out_edges[s]
        .iter()
        .fold(1.0, |stay, &e| stay - prob(e))
}

/// Payment `p`'s cashflow and held reserves per period from the lives and the
/// values in the reached cells, and its value at the starting cell.
fn accumulate(
    graph: &Graph,
    row: &RowInputs,
    p: usize,
    lives: &Cells,
    values: &Cells,
    out: &mut RowOutputs,
) {
    let n_pay = graph.spec.payments.len();
    let pattern = row.pay_grid[p];
    let transfer = match graph.spec.payments[p] {
        PaymentSpec::Transition { edge } => Some(edge),
        PaymentSpec::Sojourn { .. } => None,
    };
    for t in 0..row.horizon {
        let mut cash = 0.0;
        for s in 0..graph.n_states() {
            let clock = graph.clocks[s];
            let here = grid_idx(&clock, t, 0);
            let paid_here = graph.sojourn_on(p, s);
            let leaving = transfer.filter(|&e| graph.spec.edges[e][0] == s);
            let mut held = 0.0;
            for d in graph.reached(s, t) {
                let i = here + d;
                let x = lives.grid[s][i];
                held += x * values.grid[s][i];
                match paid_here {
                    Some(Timing::MidPeriod) => {
                        let stay = stay_of(graph, s, |e| row.edge_grid[e][i]);
                        cash += x * (mid_share(stay) * pattern[i]);
                    }
                    Some(_) => cash += x * pattern[i],
                    None => {}
                }
                if let Some(e) = leaving {
                    cash += x * row.edge_grid[e][i] * pattern[t];
                }
            }
            if graph.on_lane(s) {
                let x = lives.lane[t];
                held += x * values.lane[t];
                match paid_here {
                    Some(Timing::MidPeriod) => {
                        let stay = stay_of(graph, s, |e| row.edge_seed[e][t]);
                        cash += x * (mid_share(stay) * row.pay_seed[p][t]);
                    }
                    Some(_) => cash += x * row.pay_seed[p][t],
                    None => {}
                }
                if let Some(e) = leaving {
                    cash += x * row.edge_seed[e][t] * pattern[t];
                }
            }
            out.held[s * n_pay + p][t] = held;
        }
        out.cf[p][t] = cash;
    }
    out.v0[p] = if graph.seeded {
        values.lane[0]
    } else {
        values.grid[graph.spec.given][0]
    };
}

/// One whole number per policy: a horizon or a count of periods in a state.
fn counts(series: &Series, what: &str) -> PolarsResult<Vec<usize>> {
    if !series.dtype().is_integer() {
        return Err(refused(format!(
            "{what} must be a whole number per policy, got {}",
            series.dtype()
        )));
    }
    let cast = series.cast(&DataType::Int64)?;
    cast.i64()?
        .into_iter()
        .map(|value| {
            let value = value.ok_or_else(|| null_for_one_policy(what))?;
            usize::try_from(value).map_err(|_| {
                model_refusal(format!(
                    "{what} is {value} for one policy; it counts periods, so it is 0 or more"
                ))
            })
        })
        .collect()
}

/// A list column's rows over one flat buffer of values.
struct FlatLists {
    offsets: Vec<i64>,
    values: Float64Chunked,
}

impl FlatLists {
    fn new(series: &Series, what: &str) -> PolarsResult<Self> {
        if !matches!(series.dtype(), DataType::List(_)) {
            return Err(refused(format!(
                "{what} must be a list per policy, got {}",
                series.dtype()
            )));
        }
        let cast = series.cast(&DataType::List(Box::new(DataType::Float64)))?;
        let list = cast.list()?;
        if list.null_count() > 0 {
            return Err(null_for_one_policy(what));
        }
        let list = list.rechunk();
        let array = list
            .downcast_iter()
            .next()
            .ok_or_else(|| refused(format!("{what} has no values")))?;
        let offsets = array.offsets().as_slice().to_vec();
        let values = Series::from_arrow(PlSmallStr::EMPTY, array.values().clone())?;
        let values = values.f64()?.rechunk().into_owned();
        if values.null_count() > 0 {
            return Err(null_for_one_policy(&format!("a value of {what}")));
        }
        Ok(Self { offsets, values })
    }

    fn row(&self, r: usize) -> &[f64] {
        let all = self
            .values
            .downcast_iter()
            .next()
            .map_or(&[][..], |array| array.values().as_slice());
        // Offsets are non-negative and within the values by Arrow's invariants.
        &all[self.offsets[r] as usize..self.offsets[r + 1] as usize]
    }
}

/// One list field of the output, filled a row at a time.
struct ListField {
    values: Vec<f64>,
    offsets: Vec<i64>,
}

impl ListField {
    fn new() -> Self {
        Self {
            values: Vec::new(),
            offsets: vec![0],
        }
    }

    fn push(&mut self, row: &[f64]) {
        self.values.extend_from_slice(row);
        self.offsets.push(self.values.len() as i64);
    }

    fn finish(self, name: String) -> PolarsResult<Series> {
        let offsets = OffsetsBuffer::try_from(self.offsets)
            .map_err(|e| refused(format!("invalid offsets: {e}")))?;
        let list = LargeListArray::new(
            ArrowDataType::LargeList(Box::new(ArrowField::new(
                PlSmallStr::from_static("item"),
                ArrowDataType::Float64,
                true,
            ))),
            offsets,
            Box::new(PrimitiveArray::from_vec(self.values)),
            None,
        );
        Series::from_arrow(name.into(), Box::new(list))
    }
}

/// The output struct's fields, filled a row at a time.
struct Fields {
    n_states: usize,
    n_pay: usize,
    occ: Vec<ListField>,
    cf: Vec<ListField>,
    held: Vec<ListField>,
    v0: Vec<Vec<f64>>,
}

impl Fields {
    fn new(n_states: usize, n_pay: usize) -> Self {
        let lists = |n: usize| (0..n).map(|_| ListField::new()).collect();
        Self {
            n_states,
            n_pay,
            occ: lists(n_states),
            cf: lists(n_pay),
            held: lists(n_states * n_pay),
            v0: vec![Vec::new(); n_pay],
        }
    }

    fn push(&mut self, out: &RowOutputs) {
        for (field, row) in self.occ.iter_mut().zip(&out.occ) {
            field.push(row);
        }
        for (field, row) in self.cf.iter_mut().zip(&out.cf) {
            field.push(row);
        }
        for (field, row) in self.held.iter_mut().zip(&out.held) {
            field.push(row);
        }
        for (field, &value) in self.v0.iter_mut().zip(&out.v0) {
            field.push(value);
        }
    }

    fn finish(self, rows: usize) -> PolarsResult<Series> {
        let n_pay = self.n_pay;
        let mut series = Vec::with_capacity(self.n_states + n_pay * (self.n_states + 2));
        for (i, field) in self.occ.into_iter().enumerate() {
            series.push(field.finish(format!("occ_{i}"))?);
        }
        for (p, field) in self.cf.into_iter().enumerate() {
            series.push(field.finish(format!("cf_{p}"))?);
        }
        for (k, field) in self.held.into_iter().enumerate() {
            series.push(field.finish(format!("held_{}_{}", k / n_pay, k % n_pay))?);
        }
        for (p, values) in self.v0.into_iter().enumerate() {
            series.push(Series::new(format!("v0_{p}").into(), values));
        }
        let fields = StructChunked::from_series(
            PlSmallStr::from_static("multistate_clock"),
            rows,
            series.iter(),
        )?;
        Ok(fields.into_series())
    }
}

/// The cells plugin's output fields, filled a row at a time.
struct CellFields {
    n_states: usize,
    lives: Vec<ListField>,
    lives_lane: ListField,
    /// `[payment * n_states + state]`.
    value: Vec<ListField>,
    value_lane: Vec<ListField>,
}

impl CellFields {
    fn new(n_states: usize, n_pay: usize) -> Self {
        let lists = |n: usize| (0..n).map(|_| ListField::new()).collect();
        Self {
            n_states,
            lives: lists(n_states),
            lives_lane: ListField::new(),
            value: lists(n_pay * n_states),
            value_lane: lists(n_pay),
        }
    }

    fn push(&mut self, cells: &RowCells) {
        for (field, row) in self.lives.iter_mut().zip(&cells.lives_grid) {
            field.push(row);
        }
        self.lives_lane.push(&cells.lives_lane);
        let grids = cells.value_grid.iter().flatten();
        for (field, row) in self.value.iter_mut().zip(grids) {
            field.push(row);
        }
        for (field, row) in self.value_lane.iter_mut().zip(&cells.value_lane) {
            field.push(row);
        }
    }

    fn finish(self, rows: usize) -> PolarsResult<Series> {
        let n_states = self.n_states;
        let width = self.lives.len() + 1 + self.value.len() + self.value_lane.len();
        let mut series = Vec::with_capacity(width);
        for (s, field) in self.lives.into_iter().enumerate() {
            series.push(field.finish(format!("lives__{s}"))?);
        }
        series.push(self.lives_lane.finish("lives__lane".to_string())?);
        let mut values = self.value.into_iter();
        for (p, lane) in self.value_lane.into_iter().enumerate() {
            for (s, field) in values.by_ref().take(n_states).enumerate() {
                series.push(field.finish(format!("value__{p}__{s}"))?);
            }
            series.push(lane.finish(format!("value__{p}__lane"))?);
        }
        let fields = StructChunked::from_series(
            PlSmallStr::from_static("multistate_clock_cells"),
            rows,
            series.iter(),
        )?;
        Ok(fields.into_series())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const TOL: f64 = 1e-12;

    /// One row's inputs, owned, so a case can state them and lend them out.
    #[derive(Clone)]
    struct Case {
        horizon: usize,
        seed_d: usize,
        v: Vec<f64>,
        edge_grid: Vec<Vec<f64>>,
        edge_seed: Vec<Vec<f64>>,
        pay_grid: Vec<Vec<f64>>,
        pay_seed: Vec<Vec<f64>>,
    }

    impl Case {
        fn row(&self) -> RowInputs<'_> {
            RowInputs {
                horizon: self.horizon,
                seed_d: self.seed_d,
                v: &self.v,
                edge_grid: self.edge_grid.iter().map(Vec::as_slice).collect(),
                edge_seed: self.edge_seed.iter().map(Vec::as_slice).collect(),
                pay_grid: self.pay_grid.iter().map(Vec::as_slice).collect(),
                pay_seed: self.pay_seed.iter().map(Vec::as_slice).collect(),
            }
        }
    }

    fn spec(
        clock: Vec<i64>,
        edges: Vec<[usize; 2]>,
        payments: Vec<PaymentSpec>,
        given: usize,
    ) -> MultistateClockKwargs {
        MultistateClockKwargs {
            n_states: clock.len(),
            clock,
            edges,
            payments,
            given,
            state_names: Vec::new(),
            payment_names: Vec::new(),
            first_periods: Vec::new(),
        }
    }

    /// The kwargs setting that asks for `clock`.
    fn setting(clock: Clock) -> i64 {
        match clock {
            Clock::None => -1,
            Clock::Full => 0,
            Clock::Pooled(k) => k as i64,
        }
    }

    /// `f(t, d)` over periods `0..horizon`, cell by cell in grid order.
    fn on_grid(clock: &Clock, horizon: usize, f: impl Fn(usize, usize) -> f64) -> Vec<f64> {
        let mut cells = Vec::new();
        for t in 0..horizon {
            for d in 0..row_width(clock, t) {
                cells.push(f(t, d));
            }
        }
        cells
    }

    fn per_period(horizon: usize, f: impl Fn(usize) -> f64) -> Vec<f64> {
        (0..horizon).map(f).collect()
    }

    fn assert_close(actual: &[f64], expected: &[f64], tol: f64, what: &str) {
        assert_eq!(
            actual.len(),
            expected.len(),
            "{what}: {actual:?} vs {expected:?}"
        );
        for (t, (a, e)) in actual.iter().zip(expected).enumerate() {
            assert!((a - e).abs() <= tol, "{what} at t={t}: {a} vs {e}");
        }
    }

    fn assert_same(left: &RowOutputs, right: &RowOutputs, tol: f64) {
        for (i, (l, r)) in left.occ.iter().zip(&right.occ).enumerate() {
            assert_close(l, r, tol, &format!("occ_{i}"));
        }
        for (p, (l, r)) in left.cf.iter().zip(&right.cf).enumerate() {
            assert_close(l, r, tol, &format!("cf_{p}"));
        }
        for (k, (l, r)) in left.held.iter().zip(&right.held).enumerate() {
            assert_close(l, r, tol, &format!("held[{k}]"));
        }
        assert_close(&left.v0, &right.v0, tol, "v0");
    }

    #[test]
    fn grid_layout_indexes_cells_row_by_row() {
        // Full grid over three periods: (0,0) (1,0) (1,1) (2,0) (2,1) (2,2).
        assert_eq!(grid_len(&Clock::Full, 3), 6);
        assert_eq!(
            [(0, 0), (1, 0), (1, 1), (2, 0), (2, 1), (2, 2)].map(|(t, d)| grid_idx(
                &Clock::Full,
                t,
                d
            )),
            [0, 1, 2, 3, 4, 5]
        );
        assert_eq!(
            (0..3)
                .map(|t| row_width(&Clock::Full, t))
                .collect::<Vec<_>>(),
            [1, 2, 3]
        );
        // Pooled at K = 2: three cells every period, d = 2 the pooled rung.
        assert_eq!(grid_len(&Clock::Pooled(2), 3), 9);
        assert_eq!(grid_idx(&Clock::Pooled(2), 1, 0), 3);
        assert_eq!(grid_idx(&Clock::Pooled(2), 2, 2), 8);
        assert_eq!(row_width(&Clock::Pooled(2), 0), 3);
        // An unclocked state has one cell per period.
        assert_eq!(grid_len(&Clock::None, 3), 3);
        assert_eq!(grid_idx(&Clock::None, 2, 0), 2);
        assert_eq!(row_width(&Clock::None, 2), 1);
        // A full grid over 480 months is T(T+1)/2 cells; pooled at 24, T * 25.
        assert_eq!(grid_len(&Clock::Full, 480), 480 * 481 / 2);
        assert_eq!(grid_len(&Clock::Pooled(24), 480), 480 * 25);
    }

    #[test]
    fn reached_cells_follow_the_edge_paths_from_the_given_state() -> PolarsResult<()> {
        // active (0) -> disabled (1) -> dead (2), disabled -> active, and
        // lapsed (3) -> dead from a state no edge path reaches.
        let edges = vec![[0, 1], [1, 2], [1, 0], [3, 2]];
        let from_active = spec(vec![-1, 0, -1, -1], edges.clone(), Vec::new(), 0);
        let graph = Graph::new(&from_active)?;
        assert_eq!(graph.reached(0, 0), 0..1);
        // No claim is open at t = 0; one opened in period t - 1 is at d = 0,
        // so the diagonal (t, t) is never reached.
        assert_eq!(graph.reached(1, 0), 0..0);
        assert_eq!(graph.reached(1, 1), 0..1);
        assert_eq!(graph.reached(1, 4), 0..4);
        // Dead is two edges from active; lapsed is on no path.
        assert_eq!(graph.reached(2, 1), 0..0);
        assert_eq!(graph.reached(2, 2), 0..1);
        assert_eq!(graph.reached(3, 9), 0..0);

        // Pooled at K = 2, the pooled rung is first reached at t = 3.
        let pooled = spec(vec![-1, 2, -1, -1], edges.clone(), Vec::new(), 0);
        let graph = Graph::new(&pooled)?;
        assert_eq!(graph.reached(1, 2), 0..2);
        assert_eq!(graph.reached(1, 3), 0..3);
        assert_eq!(graph.reached(1, 6), 0..3);

        // Seeded on claim, the life is on the lane; the grid of disabled is
        // first reached by recovering and claiming again, two edges round.
        let seeded = spec(vec![-1, 2, -1, -1], edges, Vec::new(), 1);
        let graph = Graph::new(&seeded)?;
        assert_eq!(graph.reached(1, 1), 0..0);
        assert_eq!(graph.reached(1, 2), 0..1);
        assert_eq!(graph.reached(0, 1), 0..1);

        // A self-loop brings a seeded life onto the grid after one period;
        // with no way back, the grid of the given state is never reached.
        let looped = spec(vec![-1, 0, -1], vec![[1, 1], [1, 2]], Vec::new(), 1);
        assert_eq!(Graph::new(&looped)?.reached(1, 1), 0..1);
        let one_way = spec(vec![-1, 0, -1], vec![[1, 2]], Vec::new(), 1);
        assert_eq!(Graph::new(&one_way)?.reached(1, 5), 0..0);
        Ok(())
    }

    /// Active (0), disabled (1), dead (2), no clocks; every payment at the end
    /// of the period: a premium of 1,200 while active, 12,000 while disabled,
    /// and 100,000 on either death.
    fn three_state(given: usize) -> (MultistateClockKwargs, Case) {
        let probs = [0.08, 0.02, 0.20, 0.05];
        let spec = spec(
            vec![-1, -1, -1],
            vec![[0, 1], [0, 2], [1, 0], [1, 2]],
            vec![
                PaymentSpec::Sojourn {
                    state: 0,
                    timing: Timing::EndOfPeriod,
                },
                PaymentSpec::Sojourn {
                    state: 1,
                    timing: Timing::EndOfPeriod,
                },
                PaymentSpec::Transition { edge: 1 },
                PaymentSpec::Transition { edge: 3 },
            ],
            given,
        );
        let case = Case {
            horizon: 3,
            seed_d: 0,
            v: vec![1.0 / 1.04; 3],
            edge_grid: probs.iter().map(|&p| vec![p; 3]).collect(),
            edge_seed: vec![Vec::new(); 4],
            pay_grid: vec![
                vec![-1200.0; 3],
                vec![12000.0; 3],
                vec![100_000.0; 3],
                vec![100_000.0; 3],
            ],
            pay_seed: vec![Vec::new(); 4],
        };
        (spec, case)
    }

    #[test]
    fn worked_example_three_state() -> PolarsResult<()> {
        // V(3) = 0 in both states, and with v = 1/1.04
        //   V_A(t) = v * (-1200 + 0.02*100000 + 0.08*V_D(t+1) + 0.90*V_A(t+1))
        //   V_D(t) = v * (12000 + 0.05*100000 + 0.20*V_A(t+1) + 0.75*V_D(t+1))
        //   V_A(2) = 800 / 1.04                              =    769.2308
        //   V_D(2) = 17000 / 1.04                            = 16,346.1538
        //   V_A(1) = (800 + 1307.6923 + 692.3077) / 1.04     =  2,692.3077
        //   V_D(1) = (17000 + 153.8462 + 12259.6154) / 1.04  = 28,282.1746
        //   V_A(0) = (800 + 2262.5740 + 2423.0769) / 1.04    =  5,274.6643
        //   V_D(0) = (17000 + 538.4615 + 21211.6309) / 1.04  = 37,259.7043
        for (given, rounded, worked) in [(0, 5274.66, 5274.6643), (1, 37259.70, 37259.7043)] {
            let (spec, case) = three_state(given);
            let out = fold_row(&spec, &case.row())?;
            let total: f64 = out.v0.iter().sum();
            assert!((total - rounded).abs() <= 0.01, "given={given}: {total}");
            assert!((total - worked).abs() <= 1e-4, "given={given}: {total}");
        }
        Ok(())
    }

    #[test]
    fn held_reserves_are_the_discounted_cashflows() -> PolarsResult<()> {
        // Every stream is paid at the end of the period, so a period-u payment
        // is discounted u - t + 1 periods back to the start of t.
        let (spec, case) = three_state(0);
        let out = fold_row(&spec, &case.row())?;
        let v = 1.0 / 1.04_f64;
        for p in 0..4 {
            for t in 0..=3 {
                let held: f64 = (0..3).map(|s| out.held[s * 4 + p][t]).sum();
                let pv: f64 = (t..3)
                    .map(|u| v.powi((u - t + 1) as i32) * out.cf[p][u])
                    .sum();
                assert!(
                    (held - pv).abs() <= 1e-9,
                    "payment {p} at t={t}: {held} vs {pv}"
                );
            }
            assert!((out.v0[p] - out.held[p][0]).abs() <= 1e-9, "payment {p}");
        }
        Ok(())
    }

    /// Active `a` (0), disabled `d` (1, full clock), exited `x` (2):
    /// `a -> d` at 0.1, `d -> x` at 0.5 in a claim's first month and 0.2
    /// after; one unit paid at the start of each period on claim; v = 1.
    fn tiny(horizon: usize) -> (MultistateClockKwargs, Case) {
        let spec = spec(
            vec![-1, 0, -1],
            vec![[0, 1], [1, 2]],
            vec![PaymentSpec::Sojourn {
                state: 1,
                timing: Timing::BeginningOfPeriod,
            }],
            0,
        );
        let case = Case {
            horizon,
            seed_d: 0,
            v: vec![1.0; horizon],
            edge_grid: vec![
                vec![0.1; horizon],
                on_grid(&Clock::Full, horizon, |_, d| if d == 0 { 0.5 } else { 0.2 }),
            ],
            edge_seed: vec![Vec::new(); 2],
            pay_grid: vec![vec![1.0; grid_len(&Clock::Full, horizon)]],
            pay_seed: vec![Vec::new()],
        };
        (spec, case)
    }

    #[test]
    fn clocked_tiny_hand_case() -> PolarsResult<()> {
        // Forward, cell by cell (d is months on claim):
        //   t=0: a 1
        //   t=1: a 0.9;   (d,0) 0.1;                               x 0
        //   t=2: a 0.81;  (d,0) 0.09;  (d,1) 0.1*0.5 = 0.05;        x 0.05
        //   t=3: a 0.729; (d,0) 0.081; (d,1) 0.09*0.5 = 0.045;
        //                 (d,2) 0.05*0.8 = 0.04;                    x 0.105
        //   occ_d(3) = 0.081 + 0.045 + 0.04 = 0.166
        // Backward, one unit at the start of each period on claim, v = 1:
        //   V_d(2, d) = 1 for every d
        //   V_d(1, 0) = 1 + 0.5*V_d(2,1) = 1.5;  V_d(1, 1) = 1 + 0.8*1 = 1.8
        //   V_a(2) = 0.1*V_d(3,0) + 0.9*V_a(3) = 0
        //   V_a(1) = 0.1*V_d(2,0) + 0.9*V_a(2) = 0.1
        //   V_a(0) = 0.1*V_d(1,0) + 0.9*V_a(1) = 0.15 + 0.09 = 0.24
        // Held: a [1*0.24, 0.9*0.1, 0.81*0, 0]; d [0, 0.1*1.5, 0.09 + 0.05, 0].
        // Cashflow: the lives on claim at each start, [0, 0.1, 0.14], whose sum
        // is V_a(0) because v = 1.
        let (spec, case) = tiny(3);
        // The grid as the hand case states it.
        assert_eq!(case.edge_grid[1], vec![0.5, 0.5, 0.2, 0.5, 0.2, 0.2]);
        let out = fold_row(&spec, &case.row())?;
        assert_close(&out.occ[0], &[1.0, 0.9, 0.81, 0.729], TOL, "occ_a");
        assert_close(&out.occ[1], &[0.0, 0.1, 0.14, 0.166], TOL, "occ_d");
        assert_close(&out.occ[2], &[0.0, 0.0, 0.05, 0.105], TOL, "occ_x");
        assert_close(&out.cf[0], &[0.0, 0.1, 0.14, 0.0], TOL, "cf");
        assert_close(&out.held[0], &[0.24, 0.09, 0.0, 0.0], TOL, "held_a");
        assert_close(&out.held[1], &[0.0, 0.15, 0.14, 0.0], TOL, "held_d");
        assert_close(&out.held[2], &[0.0; 4], TOL, "held_x");
        assert_close(&out.v0, &[0.24], TOL, "v0");
        Ok(())
    }

    /// Active (0), disabled (1, clocked), dead (2) with recoveries, over six
    /// periods. Every rate and pattern out of `disabled` reads months on claim
    /// only through `min(d, 2)`, so pooling at K = 2 loses nothing.
    fn ultimate_after_two(
        clock: Clock,
        given: usize,
        seed_d: usize,
    ) -> (MultistateClockKwargs, Case) {
        let horizon = 6;
        let rung = |d: usize| d.min(2);
        let recover = move |t: usize, d: usize| [0.3, 0.2, 0.1][rung(d)] * (1.0 + 0.02 * t as f64);
        let die = move |_: usize, d: usize| [0.5, 0.3, 0.2][rung(d)];
        let benefit = move |_: usize, d: usize| [100.0, 90.0, 80.0][rung(d)];
        let spec = spec(
            vec![-1, setting(clock), -1],
            vec![[0, 1], [0, 2], [1, 0], [1, 2]],
            vec![
                PaymentSpec::Sojourn {
                    state: 1,
                    timing: Timing::BeginningOfPeriod,
                },
                PaymentSpec::Sojourn {
                    state: 0,
                    timing: Timing::EndOfPeriod,
                },
                PaymentSpec::Transition { edge: 3 },
            ],
            given,
        );
        let seeded = given == 1;
        let lane = |f: &dyn Fn(usize, usize) -> f64| {
            if seeded {
                per_period(horizon, |t| f(t, seed_d + t))
            } else {
                Vec::new()
            }
        };
        let case = Case {
            horizon,
            seed_d,
            v: per_period(horizon, |t| 0.99 - 0.001 * t as f64),
            edge_grid: vec![
                per_period(horizon, |t| 0.1 + 0.01 * t as f64),
                vec![0.02; horizon],
                on_grid(&clock, horizon, recover),
                on_grid(&clock, horizon, die),
            ],
            edge_seed: vec![Vec::new(), Vec::new(), lane(&recover), lane(&die)],
            pay_grid: vec![
                on_grid(&clock, horizon, benefit),
                vec![-10.0; horizon],
                per_period(horizon, |t| 1000.0 + t as f64),
            ],
            pay_seed: vec![lane(&benefit), Vec::new(), Vec::new()],
        };
        (spec, case)
    }

    #[test]
    fn pooled_equals_full_when_ultimate_holds() -> PolarsResult<()> {
        for (given, seed_d) in [(0, 0), (1, 1)] {
            let (full_spec, full) = ultimate_after_two(Clock::Full, given, seed_d);
            let (pooled_spec, pooled) = ultimate_after_two(Clock::Pooled(2), given, seed_d);
            assert_eq!(full.edge_grid[2].len(), 21);
            assert_eq!(pooled.edge_grid[2].len(), 18);
            let full_out = fold_row(&full_spec, &full.row())?;
            let pooled_out = fold_row(&pooled_spec, &pooled.row())?;
            assert_same(&pooled_out, &full_out, TOL);
            // Something was paid, so the agreement is not two empty answers.
            assert!(
                full_out.v0.iter().all(|v| v.abs() > 1.0),
                "{:?}",
                full_out.v0
            );
        }
        Ok(())
    }

    /// Active (0), disabled (1, clocked), dead (2) with recoveries; the life
    /// starts on claim at months-in-state 5, on its own lane.
    fn seeded_claim(clock: Clock) -> (MultistateClockKwargs, Case) {
        let horizon = 3;
        let spec = spec(
            vec![-1, setting(clock), -1],
            vec![[0, 1], [1, 0], [1, 2]],
            vec![PaymentSpec::Sojourn {
                state: 1,
                timing: Timing::BeginningOfPeriod,
            }],
            1,
        );
        let case = Case {
            horizon,
            seed_d: 5,
            v: vec![0.9; horizon],
            edge_grid: vec![
                vec![0.1; horizon],
                on_grid(&clock, horizon, |_, d| if d == 0 { 0.3 } else { 0.1 }),
                on_grid(&clock, horizon, |_, d| if d == 0 { 0.5 } else { 0.2 }),
            ],
            edge_seed: vec![Vec::new(), vec![0.2; horizon], vec![0.1; horizon]],
            pay_grid: vec![vec![1.0; grid_len(&clock, horizon)]],
            pay_seed: vec![vec![2.0; horizon]],
        };
        (spec, case)
    }

    #[test]
    fn seed_lane() -> PolarsResult<()> {
        // The seed lane recovers at 0.2 and dies at 0.1 and is paid 2 a
        // period; a claim the projection opens is paid 1, recovers at 0.3 in
        // its first month (0.1 after), dies at 0.5 (0.2 after); a -> d is 0.1.
        //   t=0: lane 1
        //   t=1: lane 0.7;  a 0.2;  x 0.1
        //   t=2: lane 0.49; a 0.14 + 0.18 = 0.32; (d,0) 0.2*0.1 = 0.02; x 0.17
        //   t=3: lane 0.343; (d,0) 0.032; (d,1) 0.02*0.2 = 0.004;
        //        a 0.098 + 0.288 + 0.006 = 0.392; x 0.229
        // The recovered life that claims again lands at (d,0) on the grid and
        // is paid 1, not the lane's 2: cashflow [2, 1.4, 0.98 + 0.02, 0].
        // Backward at v = 0.9:
        //   V_lane(2) = 2;  V_a(2) = 0;  V_d(2, .) = 1
        //   V_a(1) = 0.9*(0.1*V_d(2,0)) = 0.09
        //   V_lane(1) = 2 + 0.9*(0.2*V_a(2) + 0.7*V_lane(2)) = 3.26
        //   V_lane(0) = 2 + 0.9*(0.2*V_a(1) + 0.7*V_lane(1))
        //             = 2 + 0.9*(0.018 + 2.282) = 4.07
        //   = 2 + 0.9*1.4 + 0.81*1.0, the cashflow discounted.
        // Pooling at K = 2 leaves the lane on its own rates and the grid
        // rates are d-independent from d = 1, so it answers the same.
        for clock in [Clock::Full, Clock::Pooled(2)] {
            let (spec, case) = seeded_claim(clock);
            let out = fold_row(&spec, &case.row())?;
            assert_close(&out.v0, &[4.07], TOL, &format!("v0 {clock:?}"));
            assert_close(&out.cf[0], &[2.0, 1.4, 1.0, 0.0], TOL, "cf");
            assert_close(&out.occ[1], &[1.0, 0.7, 0.51, 0.379], TOL, "occ_d");
            assert_close(&out.occ[0], &[0.0, 0.2, 0.32, 0.392], TOL, "occ_a");
            assert_close(&out.occ[2], &[0.0, 0.1, 0.17, 0.229], TOL, "occ_x");
            assert_close(
                &out.held[1],
                &[4.07, 0.7 * 3.26, 0.49 * 2.0 + 0.02, 0.0],
                TOL,
                "held_d",
            );
        }
        Ok(())
    }

    #[test]
    fn recovered_lives_reclaim_at_months_in_state_zero() -> PolarsResult<()> {
        // active (0), disabled (1, full clock), dead (2): active -> disabled
        // 0.5, active -> dead 0.1, disabled -> dead 0.1, disabled -> active
        // 0.4 in a claim's first month and 0.1 after. A unit paid at the start
        // of the period on claim in the claim's first month only reads the
        // lives at months-in-state 0.
        //   t=1: active 0.4; (d,0) 0.5; dead 0.1
        //   t=2: active 0.36; (d,0) 0.20; (d,1) 0.25; dead 0.19
        //   t=3: (d,0) 0.36*0.5 = 0.18, of which 0.20*0.5 = 0.10 claims again;
        //        (d,1) 0.10; (d,2) 0.20; active 0.249; dead 0.271
        // Without recoveries (d,0) at t=3 would be 0.16*0.5 = 0.08.
        let horizon = 4;
        let spec = spec(
            vec![-1, 0, -1],
            vec![[0, 1], [0, 2], [1, 2], [1, 0]],
            vec![PaymentSpec::Sojourn {
                state: 1,
                timing: Timing::BeginningOfPeriod,
            }],
            0,
        );
        let case = Case {
            horizon,
            seed_d: 0,
            v: vec![1.0; horizon],
            edge_grid: vec![
                vec![0.5; horizon],
                vec![0.1; horizon],
                vec![0.1; grid_len(&Clock::Full, horizon)],
                on_grid(&Clock::Full, horizon, |_, d| if d == 0 { 0.4 } else { 0.1 }),
            ],
            edge_seed: vec![Vec::new(); 4],
            pay_grid: vec![on_grid(&Clock::Full, horizon, |_, d| {
                f64::from(u8::from(d == 0))
            })],
            pay_seed: vec![Vec::new()],
        };
        let out = fold_row(&spec, &case.row())?;
        assert_close(&out.cf[0][..4], &[0.0, 0.5, 0.2, 0.18], TOL, "lives at d=0");
        assert!((out.occ[0][3] - 0.249).abs() <= TOL);
        assert!((out.occ[1][3] - 0.48).abs() <= TOL);
        assert!((out.occ[2][3] - 0.271).abs() <= TOL);
        Ok(())
    }

    /// `a` (0), `d` (1, full clock), `x` (2), `y` (3): `d` leaves for `a`,
    /// `x` and `y` at the three given rates in every cell.
    fn three_exits(exits: [f64; 3], horizon: usize) -> (MultistateClockKwargs, Case) {
        let spec = spec(
            vec![-1, 0, -1, -1],
            vec![[0, 1], [1, 0], [1, 2], [1, 3]],
            Vec::new(),
            0,
        );
        let cells = grid_len(&Clock::Full, horizon);
        let case = Case {
            horizon,
            seed_d: 0,
            v: vec![1.0; horizon],
            edge_grid: vec![
                vec![0.5; horizon],
                vec![exits[0]; cells],
                vec![exits[1]; cells],
                vec![exits[2]; cells],
            ],
            edge_seed: vec![Vec::new(); 4],
            pay_grid: Vec::new(),
            pay_seed: Vec::new(),
        };
        (spec, case)
    }

    #[test]
    fn exits_exactly_one_is_allowed() -> PolarsResult<()> {
        // 1 - 0.3 - 0.6 - 0.1 is -2.8e-17 in floating point: exits that sum
        // to one leave a stay of zero up to rounding, and are allowed.
        let rounded = [0.3, 0.6, 0.1];
        let stay = rounded.iter().fold(1.0_f64, |stay, p| stay - p);
        assert!(stay < 0.0, "{stay}");
        for exits in [rounded, [0.5, 0.5, 0.0]] {
            let (spec, case) = three_exits(exits, 4);
            let out = fold_row(&spec, &case.row())?;
            for t in 0..=4 {
                let total: f64 = out.occ.iter().map(|o| o[t]).sum();
                assert!((total - 1.0).abs() <= TOL, "{exits:?} at t={t}: {total}");
            }
        }
        Ok(())
    }

    #[test]
    fn exits_above_one_are_refused() {
        // One cell, t=1 at months-in-state 0, has exits of 0.5 + (0.5 + 1e-9).
        let (spec, mut case) = three_exits([0.5, 0.5, 0.0], 3);
        case.edge_grid[2][grid_idx(&Clock::Full, 1, 0)] = 0.5 + 1e-9;
        let err = fold_row(&spec, &case.row())
            .expect_err("exits above one are refused")
            .to_string();
        assert!(err.contains("1->2"), "{err}");
        assert!(err.contains("t=1"), "{err}");
        assert!(err.contains("d=0"), "{err}");
        assert!(err.contains("1.000000001"), "{err}");
    }

    fn assert_finite(out: &RowOutputs) {
        let lists = out.occ.iter().chain(&out.cf).chain(&out.held);
        for value in lists.flatten().chain(&out.v0) {
            assert!(value.is_finite(), "{out:?}");
        }
    }

    #[test]
    fn a_nan_where_no_life_can_reach_changes_nothing() -> PolarsResult<()> {
        // From active, a claim opened in period t - 1 is at months-in-state 0
        // at t, so the diagonal (t, t) of the full grid holds no life ever.
        let (spec, clean) = tiny(3);
        let mut holed = clean.clone();
        for t in 0..3 {
            holed.pay_grid[0][grid_idx(&Clock::Full, t, t)] = f64::NAN;
        }
        let out = fold_row(&spec, &holed.row())?;
        assert_finite(&out);
        assert_same(&out, &fold_row(&spec, &clean.row())?, 0.0);

        // A life seeded on claim is on the lane; the grid of its own state is
        // first reached by a life that recovers and claims again, at t = 2.
        let (spec, clean) = seeded_claim(Clock::Full);
        let mut holed = clean.clone();
        for t in 0..2 {
            for d in 0..=t {
                holed.pay_grid[0][grid_idx(&Clock::Full, t, d)] = f64::NAN;
            }
        }
        let out = fold_row(&spec, &holed.row())?;
        assert_finite(&out);
        assert_same(&out, &fold_row(&spec, &clean.row())?, 0.0);
        Ok(())
    }

    #[test]
    fn exits_above_one_where_no_life_can_reach_are_accepted() -> PolarsResult<()> {
        // The diagonal of the claim grid, including the whole grid at t = 0
        // before any claim is open: exits of 0.5 + 0.9 there are never read.
        let (exits, clean) = three_exits([0.5, 0.5, 0.0], 3);
        let mut odd = clean.clone();
        for t in 0..3 {
            odd.edge_grid[2][grid_idx(&Clock::Full, t, t)] = 0.9;
        }
        odd.edge_grid[3][grid_idx(&Clock::Full, 2, 2)] = f64::NAN;
        assert_same(
            &fold_row(&exits, &odd.row())?,
            &fold_row(&exits, &clean.row())?,
            0.0,
        );

        // a -> d (clocked) -> r -> x, and z -> x from a state no edge path
        // reaches. r is two edges from a, so no life is in it before t = 2:
        //   t=2: r 0.1*0.5 = 0.05
        //   t=3: r 0.05*0.8 + (0.09 + 0.05)*0.5 = 0.11
        let spec = spec(
            vec![-1, 0, -1, -1, -1],
            vec![[0, 1], [1, 2], [2, 3], [4, 3]],
            Vec::new(),
            0,
        );
        let case = Case {
            horizon: 3,
            seed_d: 0,
            v: vec![1.0; 3],
            edge_grid: vec![
                vec![0.1; 3],
                vec![0.5; grid_len(&Clock::Full, 3)],
                vec![1.5, 1.5, 0.2],
                vec![3.0; 3],
            ],
            edge_seed: vec![Vec::new(); 4],
            pay_grid: Vec::new(),
            pay_seed: Vec::new(),
        };
        let out = fold_row(&spec, &case.row())?;
        assert_close(&out.occ[2], &[0.0, 0.0, 0.05, 0.11], TOL, "occ_r");
        Ok(())
    }

    #[test]
    fn exits_above_one_where_no_life_is_yet_are_refused() {
        // Nobody claims (a -> d is 0), but a claim opened in period 0 would be
        // at (1, 0): the cell can be reached, so its exits are checked.
        let (spec, mut case) = three_exits([0.5, 0.5, 0.0], 3);
        case.edge_grid[0] = vec![0.0; 3];
        case.edge_grid[2][grid_idx(&Clock::Full, 1, 0)] = 0.6;
        let err = fold_row(&spec, &case.row())
            .expect_err("a reached cell with no lives is checked")
            .to_string();
        assert!(
            err.contains("1->2") && err.contains("t=1") && err.contains("d=0"),
            "{err}"
        );
    }

    #[test]
    fn end_of_period_sojourn_on_the_grid_and_the_seed_lane() -> PolarsResult<()> {
        // The seed-lane case paid at the end of the period instead: every cell
        // value is v times the payment plus what follows it, v = 0.9.
        //   V_lane(2) = 0.9*2 = 1.8;  V_d(2, .) = 0.9*1 = 0.9;  V_a(2) = 0
        //   V_a(1)    = 0.9*(0.1*V_d(2,0))               = 0.081
        //   V_lane(1) = 0.9*(2 + 0.2*V_a(2) + 0.7*1.8)    = 2.934
        //   V_lane(0) = 0.9*(2 + 0.2*0.081 + 0.7*2.934)   = 3.663
        // = 0.9*2 + 0.81*1.4 + 0.729*1.0, the same cashflow one period later.
        // Held on claim: [3.663, 0.7*2.934, 0.49*1.8 + 0.02*0.9, 0]; held in
        // active: 0.2*V_a(1) = 0.0162 at t = 1. Were the grid paid at the start
        // of the period, V_d(2, 0) would be 1 and v0 would move to 3.6646.
        for clock in [Clock::Full, Clock::Pooled(2)] {
            let (mut spec, case) = seeded_claim(clock);
            spec.payments[0] = PaymentSpec::Sojourn {
                state: 1,
                timing: Timing::EndOfPeriod,
            };
            let out = fold_row(&spec, &case.row())?;
            assert_close(&out.v0, &[3.663], TOL, &format!("v0 {clock:?}"));
            assert_close(&out.cf[0], &[2.0, 1.4, 1.0, 0.0], TOL, "cf");
            assert_close(&out.held[1], &[3.663, 2.0538, 0.9, 0.0], TOL, "held_d");
            assert_close(&out.held[0], &[0.0, 0.0162, 0.0, 0.0], TOL, "held_a");
        }
        Ok(())
    }

    /// The present value at boundary 0 of a mid-period cash line: period
    /// `t`'s cash discounted to `t` and then half a period, `sqrt(v(t))`.
    fn mid_period_value(v: &[f64], cf: &[f64]) -> f64 {
        let mut to_t = 1.0;
        let mut total = 0.0;
        for (t, &vt) in v.iter().enumerate() {
            total += to_t * vt.sqrt() * cf[t];
            to_t *= vt;
        }
        total
    }

    #[test]
    fn mid_period_pays_the_mean_of_the_starting_and_staying_lives_half_a_period_on(
    ) -> PolarsResult<()> {
        // One unclocked state left at q(t), a pattern and discount that vary by
        // period: the lives at the start are 1, 0.9, 0.72; the cash for period
        // t is pattern(t) times their mean with those still in the state at its
        // end, (1 + (1 - q)) / 2 a life; and each is valued sqrt(v(t)) beyond t.
        let spec = spec(
            vec![-1, -1],
            vec![[0, 1]],
            vec![PaymentSpec::Sojourn {
                state: 0,
                timing: Timing::MidPeriod,
            }],
            0,
        );
        let (q, v, pattern) = ([0.1, 0.2, 0.3], [0.9, 0.95, 0.8], [2.0, 3.0, 4.0]);
        let case = Case {
            horizon: 3,
            seed_d: 0,
            v: v.to_vec(),
            edge_grid: vec![q.to_vec()],
            edge_seed: vec![Vec::new()],
            pay_grid: vec![pattern.to_vec()],
            pay_seed: vec![Vec::new()],
        };
        let out = fold_row(&spec, &case.row())?;
        let lives = [1.0, 0.9, 0.72];
        let cf: Vec<f64> = (0..3)
            .map(|t| lives[t] * 0.5 * (2.0 - q[t]) * pattern[t])
            .collect();
        assert_close(&out.cf[0], &[cf[0], cf[1], cf[2], 0.0], TOL, "cf");
        assert_close(&out.v0, &[mid_period_value(&v, &cf)], TOL, "v0");
        // Held at t: the rest of the line valued at t, per life starting.
        let held: Vec<f64> = (0..=3)
            .map(|t| {
                if t == 3 {
                    0.0
                } else {
                    mid_period_value(&v[t..], &cf[t..])
                }
            })
            .collect();
        assert_close(&out.held[0], &held, TOL, "held");
        Ok(())
    }

    #[test]
    fn mid_period_on_a_clocked_state_and_its_seed_lane_values_its_own_cash_line() -> PolarsResult<()>
    {
        // On a clock, full or pooled, and on the seed lane, the value at the
        // start is the cash line discounted half a period beyond each period:
        // the cells' shares and the lane's agree with the sum the cash reports.
        for clock in [Clock::Full, Clock::Pooled(2)] {
            let (mut spec, mut case) = seeded_claim(clock);
            spec.payments[0] = PaymentSpec::Sojourn {
                state: 1,
                timing: Timing::MidPeriod,
            };
            case.v = vec![0.9, 0.85, 0.95];
            let out = fold_row(&spec, &case.row())?;
            let cf = &out.cf[0][..case.horizon];
            assert_close(
                &out.v0,
                &[mid_period_value(&case.v, cf)],
                TOL,
                &format!("v0 {clock:?}"),
            );
            assert!(out.cf[0].iter().all(|x| x.is_finite()), "{clock:?}");
        }
        Ok(())
    }

    #[test]
    fn a_probability_outside_zero_to_one_is_refused_where_it_sits() {
        let (spec, mut case) = tiny(3);
        case.edge_grid[0][2] = f64::NAN;
        let err = fold_row(&spec, &case.row())
            .expect_err("NaN refused")
            .to_string();
        assert!(
            err.contains("0->1") && err.contains("t=2") && err.contains("NaN"),
            "{err}"
        );

        let (spec, mut case) = seeded_claim(Clock::Full);
        case.edge_seed[2][1] = -0.1;
        let err = fold_row(&spec, &case.row())
            .expect_err("-0.1 refused")
            .to_string();
        assert!(err.contains("1->2") && err.contains("t=1"), "{err}");
        assert!(err.contains("seed lane") && err.contains("d=6"), "{err}");
    }

    #[test]
    fn a_list_of_the_wrong_length_is_refused_by_name() {
        // A clocked source needs T(T+1)/2 = 6 cells over three periods.
        let (spec, mut case) = tiny(3);
        case.edge_grid[1].truncate(3);
        let err = fold_row(&spec, &case.row())
            .expect_err("short grid")
            .to_string();
        assert!(
            err.contains("edge 1->2") && err.contains('3') && err.contains('6'),
            "{err}"
        );

        // A seed-lane list where the given state has no clock.
        let (spec, mut case) = tiny(3);
        case.edge_seed[0] = vec![0.1; 3];
        let err = fold_row(&spec, &case.row())
            .expect_err("stray lane")
            .to_string();
        assert!(
            err.contains("seed-lane") && err.contains("edge 0->1"),
            "{err}"
        );
    }

    #[test]
    fn a_seed_on_a_state_with_no_clock_is_refused() {
        let (spec, mut case) = tiny(3);
        case.seed_d = 2;
        let err = fold_row(&spec, &case.row())
            .expect_err("seed refused")
            .to_string();
        assert!(err.contains("no clock"), "{err}");
    }

    #[test]
    fn horizon_zero() -> PolarsResult<()> {
        let (spec, case) = tiny(0);
        let out = fold_row(&spec, &case.row())?;
        assert_eq!(out.occ, vec![vec![1.0], vec![0.0], vec![0.0]]);
        assert_eq!(out.cf, vec![vec![0.0]]);
        assert_eq!(out.held, vec![vec![0.0]; 3]);
        assert_eq!(out.v0, vec![0.0]);

        // A life seeded on claim is on claim at t = 0 and nowhere after.
        let (spec, mut case) = seeded_claim(Clock::Full);
        case.horizon = 0;
        case.v.clear();
        case.edge_grid = vec![Vec::new(); 3];
        case.edge_seed = vec![Vec::new(); 3];
        case.pay_grid = vec![Vec::new()];
        case.pay_seed = vec![Vec::new()];
        let out = fold_row(&spec, &case.row())?;
        assert_eq!(out.occ, vec![vec![0.0], vec![1.0], vec![0.0]]);
        Ok(())
    }

    #[test]
    fn kwargs_read_the_json_the_python_side_sends() -> Result<(), serde_json::Error> {
        let kwargs: MultistateClockKwargs = serde_json::from_str(
            r#"{"n_states": 3, "clock": [-1, 24, -1], "edges": [[0, 1], [1, 2]],
                "payments": [
                    {"kind": "sojourn", "state": 1, "timing": "beginning_of_period"},
                    {"kind": "sojourn", "state": 0, "timing": "end_of_period"},
                    {"kind": "transition", "edge": 1}
                ],
                "given": 0}"#,
        )?;
        assert_eq!(kwargs.clock, vec![-1, 24, -1]);
        assert_eq!(kwargs.edges, vec![[0, 1], [1, 2]]);
        assert!(matches!(
            kwargs.payments[0],
            PaymentSpec::Sojourn {
                state: 1,
                timing: Timing::BeginningOfPeriod
            }
        ));
        assert!(matches!(
            kwargs.payments[1],
            PaymentSpec::Sojourn {
                timing: Timing::EndOfPeriod,
                ..
            }
        ));
        assert!(matches!(
            kwargs.payments[2],
            PaymentSpec::Transition { edge: 1 }
        ));
        Ok(())
    }

    /// One list column from per-row values.
    fn lists(rows: &[&Vec<f64>]) -> Series {
        let rows: Vec<Series> = rows
            .iter()
            .map(|r| Series::new(PlSmallStr::EMPTY, (*r).clone()))
            .collect();
        Series::new("x".into(), rows)
    }

    /// The plugin's positional inputs for these rows, in kwargs order.
    fn columns(cases: &[&Case]) -> Vec<Series> {
        let horizon: Vec<i64> = cases.iter().map(|c| c.horizon as i64).collect();
        let seed_d: Vec<i64> = cases.iter().map(|c| c.seed_d as i64).collect();
        let mut out = vec![
            Series::new("horizon".into(), horizon),
            Series::new("seed_d".into(), seed_d),
            lists(&cases.iter().map(|c| &c.v).collect::<Vec<_>>()),
        ];
        let field = |pick: &dyn Fn(&Case) -> &Vec<Vec<f64>>| -> Vec<Series> {
            (0..pick(cases[0]).len())
                .map(|k| lists(&cases.iter().map(|c| &pick(c)[k]).collect::<Vec<_>>()))
                .collect()
        };
        out.extend(field(&|c| &c.edge_grid));
        out.extend(field(&|c| &c.edge_seed));
        out.extend(field(&|c| &c.pay_grid));
        out.extend(field(&|c| &c.pay_seed));
        // The pooled check's four groups, each empty: no check is asked for.
        let empty: Vec<f64> = Vec::new();
        let n_pool = 2 * (cases[0].edge_grid.len() + cases[0].pay_grid.len());
        out.extend((0..n_pool).map(|_| lists(&vec![&empty; cases.len()])));
        out
    }

    fn list_row(out: &Series, name: &str, row: usize) -> PolarsResult<Vec<f64>> {
        let field = out.struct_()?.field_by_name(name)?;
        let values = field.list()?.get_as_series(row).expect("a row");
        Ok(values.f64()?.into_no_null_iter().collect())
    }

    fn assert_row_is(
        out: &Series,
        row: usize,
        expected: &RowOutputs,
        n_states: usize,
    ) -> PolarsResult<()> {
        let n_pay = expected.cf.len();
        for i in 0..n_states {
            assert_close(
                &list_row(out, &format!("occ_{i}"), row)?,
                &expected.occ[i],
                0.0,
                "occ",
            );
            for p in 0..n_pay {
                assert_close(
                    &list_row(out, &format!("held_{i}_{p}"), row)?,
                    &expected.held[i * n_pay + p],
                    0.0,
                    "held",
                );
            }
        }
        for p in 0..n_pay {
            assert_close(
                &list_row(out, &format!("cf_{p}"), row)?,
                &expected.cf[p],
                0.0,
                "cf",
            );
            let v0 = out.struct_()?.field_by_name(&format!("v0_{p}"))?;
            assert_eq!(v0.f64()?.get(row), Some(expected.v0[p]));
        }
        Ok(())
    }

    #[test]
    fn the_plugin_answers_each_row_as_the_fold_does() -> PolarsResult<()> {
        // Two policies with their own horizons and rates in one frame.
        let (spec, three) = tiny(3);
        let (_, mut two) = tiny(2);
        two.edge_grid[0] = vec![0.2; 2];
        let out = multistate_clock(&columns(&[&three, &two]), &spec)?;
        assert_eq!(out.len(), 2);
        let names: Vec<String> = out
            .struct_()?
            .fields_as_series()
            .iter()
            .map(|s| s.name().to_string())
            .collect();
        assert_eq!(
            names,
            ["occ_0", "occ_1", "occ_2", "cf_0", "held_0_0", "held_1_0", "held_2_0", "v0_0"]
        );
        assert_row_is(&out, 0, &fold_row(&spec, &three.row())?, 3)?;
        assert_row_is(&out, 1, &fold_row(&spec, &two.row())?, 3)?;
        assert_eq!(list_row(&out, "occ_1", 1)?.len(), 3);

        // A slice of the frame answers what the whole frame answers there.
        let whole = columns(&[&three, &two, &three]);
        let part: Vec<Series> = whole.iter().map(|s| s.slice(1, 2)).collect();
        let out = multistate_clock(&part, &spec)?;
        assert_row_is(&out, 0, &fold_row(&spec, &two.row())?, 3)?;
        assert_row_is(&out, 1, &fold_row(&spec, &three.row())?, 3)?;
        Ok(())
    }

    #[test]
    fn a_one_row_operand_covers_every_policy() -> PolarsResult<()> {
        let (spec, three) = tiny(3);
        let (_, mut other) = tiny(3);
        other.edge_grid[0] = vec![0.3; 3];
        let mut inputs = columns(&[&three, &other]);
        // The horizon, the seed and the discount factors as one-row literals.
        for input in inputs.iter_mut().take(3) {
            *input = input.slice(0, 1);
        }
        let out = multistate_clock(&inputs, &spec)?;
        assert_row_is(&out, 0, &fold_row(&spec, &three.row())?, 3)?;
        assert_row_is(&out, 1, &fold_row(&spec, &other.row())?, 3)?;
        Ok(())
    }

    #[test]
    fn a_null_input_is_refused_by_name() {
        let (spec, three) = tiny(3);
        let mut inputs = columns(&[&three, &three]);
        inputs[0] = Series::new("horizon".into(), [Some(3_i64), None]);
        let err = multistate_clock(&inputs, &spec).unwrap_err().to_string();
        assert!(err.contains("the horizon is null for one policy"), "{err}");

        let mut inputs = columns(&[&three, &three]);
        let holed: Vec<Series> = (0..2)
            .map(|r| {
                let mut values: Vec<Option<f64>> = vec![Some(1.0); 6];
                values[r * 3] = None;
                Series::new(PlSmallStr::EMPTY, values)
            })
            .collect();
        inputs[7] = Series::new("x".into(), holed);
        let err = multistate_clock(&inputs, &spec).unwrap_err().to_string();
        assert!(
            err.contains("pattern of payment 0") && err.contains("null"),
            "{err}"
        );
    }

    #[test]
    fn an_empty_frame_answers_no_rows() -> PolarsResult<()> {
        let (spec, three) = tiny(3);
        let inputs: Vec<Series> = columns(&[&three]).iter().map(|s| s.slice(0, 0)).collect();
        let out = multistate_clock(&inputs, &spec)?;
        assert_eq!(out.len(), 0);
        assert_eq!(out.struct_()?.fields_as_series().len(), 8);
        Ok(())
    }

    /// `f(t, d)` past a rung pooled at `k`, cell by cell in the tail's order.
    fn on_tail(k: usize, horizon: usize, f: impl Fn(usize, usize) -> f64) -> Vec<f64> {
        let mut cells = Vec::new();
        for t in (k + 1)..horizon {
            for d in (k + 1)..=t {
                cells.push(f(t, d));
            }
        }
        cells
    }

    /// The pooled check's inputs: every list empty but the edges' given here.
    fn pool<'a>(
        n_edges: usize,
        n_pay: usize,
        edge_grid: &[(usize, &'a [f64])],
        edge_seed: &[(usize, &'a [f64])],
    ) -> PoolInputs<'a> {
        let lay = |n: usize, given: &[(usize, &'a [f64])]| {
            let mut lists: Vec<&'a [f64]> = vec![&[][..]; n];
            for &(i, list) in given {
                lists[i] = list;
            }
            lists
        };
        PoolInputs {
            edge_grid: lay(n_edges, edge_grid),
            edge_seed: lay(n_edges, edge_seed),
            pay_grid: vec![&[][..]; n_pay],
            pay_seed: vec![&[][..]; n_pay],
        }
    }

    /// `past` with the payments' patterns given here put in: on the cells past
    /// the rung, and on the seed lane at the uncapped periods in the state.
    fn with_patterns<'a>(
        mut past: PoolInputs<'a>,
        pay_grid: &[(usize, &'a [f64])],
        pay_seed: &[(usize, &'a [f64])],
    ) -> PoolInputs<'a> {
        for &(p, list) in pay_grid {
            past.pay_grid[p] = list;
        }
        for &(p, list) in pay_seed {
            past.pay_seed[p] = list;
        }
        past
    }

    fn named(mut spec: MultistateClockKwargs, states: &[&str]) -> MultistateClockKwargs {
        spec.state_names = states.iter().map(|s| (*s).to_string()).collect();
        spec
    }

    #[test]
    fn the_tail_indexes_the_cells_past_the_rung_row_by_row() {
        // Pooled at 2 over 6 periods: (3,3) (4,3) (4,4) (5,3) (5,4) (5,5).
        let pooled = Clock::Pooled(2);
        assert_eq!(tail_len(&pooled, 6), 6);
        assert_eq!(tail_len(&pooled, 3), 0);
        assert_eq!(tail_len(&Clock::Full, 6), 0);
        let cells: Vec<usize> = [(3, 3), (4, 3), (4, 4), (5, 3), (5, 4), (5, 5)]
            .iter()
            .map(|&(t, d)| tail_idx(2, t, d))
            .collect();
        assert_eq!(cells, (0..6).collect::<Vec<_>>());
        assert_eq!(
            on_tail(2, 6, |t, d| (10 * t + d) as f64),
            [33.0, 43.0, 44.0, 53.0, 54.0, 55.0]
        );
    }

    #[test]
    fn a_rung_the_cells_past_it_agree_with_passes_the_pooled_check() -> PolarsResult<()> {
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let graph = Graph::new(&spec)?;
        // Past d = 2 both rates read the rung's value, as ultimate_after_two lays them.
        let recover = on_tail(2, 6, |t, _| 0.1 * (1.0 + 0.02 * t as f64));
        let die = on_tail(2, 6, |_, _| 0.2);
        let past = pool(4, 3, &[(2, recover.as_slice()), (3, die.as_slice())], &[]);
        check_pool(&graph, &case.row(), &past)
    }

    #[test]
    fn a_cell_past_the_rung_that_differs_is_refused_naming_it() -> PolarsResult<()> {
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let spec = named(spec, &["active", "disabled", "dead"]);
        let graph = Graph::new(&spec)?;
        // Death off claim keeps falling past the rung: 0.2 at d = 2 and 3, 0.1 from d = 4.
        let die = on_tail(2, 6, |_, d| if d >= 4 { 0.1 } else { 0.2 });
        let past = pool(4, 3, &[(3, die.as_slice())], &[]);
        let err = check_pool(&graph, &case.row(), &past)
            .unwrap_err()
            .to_string();
        assert!(
            err.contains("'disabled' pools every life 2 or more periods"),
            "{err}"
        );
        assert!(
            err.contains("The rate on 'disabled' -> 'dead' is not"),
            "{err}"
        );
        assert!(err.contains("cap the periods in the state at 2"), "{err}");
        assert!(!err.contains("not the time in the state"), "{err}");
        assert!(!err.contains("multistate_clock"), "{err}");
        assert!(
            err.contains("at t=5, d=4 it is 0.1, and at t=5, d=2 -- the pooled rung -- it is 0.2"),
            "{err}"
        );
        Ok(())
    }

    #[test]
    fn the_pooled_check_reads_only_cells_a_life_can_reach() -> PolarsResult<()> {
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let graph = Graph::new(&spec)?;
        // Disabled is first reached at t = 1, so at t = 5 no life is 5 months in.
        let die = on_tail(2, 6, |t, d| if (t, d) == (5, 5) { 0.9 } else { 0.2 });
        let past = pool(4, 3, &[(3, die.as_slice())], &[]);
        check_pool(&graph, &case.row(), &past)
    }

    #[test]
    fn the_pooled_check_holds_the_seed_lane_to_its_rung() -> PolarsResult<()> {
        // The life starts 1 month on claim, so it is past the rung from t = 2.
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 1, 1);
        let graph = Graph::new(&spec)?;
        let exact = per_period(6, |_| 0.2);
        check_pool(
            &graph,
            &case.row(),
            &pool(4, 3, &[], &[(3, exact.as_slice())]),
        )?;
        let drifts = per_period(6, |t| if t >= 3 { 0.15 } else { 0.2 });
        let past = pool(4, 3, &[], &[(3, drifts.as_slice())]);
        let err = check_pool(&graph, &case.row(), &past)
            .unwrap_err()
            .to_string();
        assert!(
            err.contains(
                "on the seed lane at t=3, d=4 it is 0.15, and on the pooled rung (d=2) it is 0.2"
            ),
            "{err}"
        );
        Ok(())
    }

    #[test]
    fn values_past_a_rung_on_a_state_that_does_not_pool_are_refused() -> PolarsResult<()> {
        let (spec, case) = ultimate_after_two(Clock::Full, 0, 0);
        let graph = Graph::new(&spec)?;
        let stray = vec![0.2; 6];
        let err = check_pool(
            &graph,
            &case.row(),
            &pool(4, 3, &[(3, stray.as_slice())], &[]),
        )
        .unwrap_err()
        .to_string();
        assert!(
            err.contains("past a pooled rung was sent, but state 1 is not pooled"),
            "{err}"
        );
        Ok(())
    }

    #[test]
    fn cells_past_the_rung_of_the_wrong_length_are_refused_by_name() -> PolarsResult<()> {
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let graph = Graph::new(&spec)?;
        let short = vec![0.2; 5];
        let err = check_pool(
            &graph,
            &case.row(),
            &pool(4, 3, &[(3, short.as_slice())], &[]),
        )
        .unwrap_err()
        .to_string();
        assert!(
            err.contains("past the pooled rung: 5 values for one policy"),
            "{err}"
        );
        assert!(err.contains("needs 6"), "{err}");
        Ok(())
    }

    #[test]
    fn named_states_and_payments_name_what_a_refusal_is_about() -> PolarsResult<()> {
        let (spec, mut case) = tiny(3);
        let mut spec = named(spec, &["active", "disabled", "dead"]);
        spec.payment_names = vec!["benefit".to_string()];
        let graph = Graph::new(&spec)?;
        assert_eq!(graph.state_name(1), "'disabled'");
        assert_eq!(graph.edge_name(1), "'disabled' -> 'dead'");
        assert_eq!(
            graph.pay_input(0, true),
            "the seed-lane pattern of 'benefit'"
        );
        // A probability outside [0, 1] at (t, d) = (1, 0) on disabled's grid.
        case.edge_grid[1][grid_idx(&Clock::Full, 1, 0)] = 1.5;
        let err = fold_row(&spec, &case.row()).unwrap_err().to_string();
        assert!(
            err.contains("the rate on 'disabled' -> 'dead' at t=1, d=0 is 1.5"),
            "{err}"
        );

        let (unnamed, _) = tiny(3);
        let graph = Graph::new(&unnamed)?;
        assert_eq!(graph.state_name(1), "state 1");
        assert_eq!(graph.edge_name(1), "1->2");
        assert_eq!(graph.pay_input(0, false), "the pattern of payment 0");
        Ok(())
    }

    #[test]
    fn names_that_do_not_cover_every_state_or_payment_are_refused() {
        let (spec, _) = tiny(3);
        let err = Graph::new(&named(spec.clone(), &["active"]))
            .err()
            .map(|e| e.to_string())
            .unwrap_or_default();
        assert!(err.contains("3 states but 1 state names"), "{err}");
        let mut extra = spec;
        extra.payment_names = vec!["benefit".into(), "premium".into()];
        let err = Graph::new(&extra)
            .err()
            .map(|e| e.to_string())
            .unwrap_or_default();
        assert!(err.contains("1 payments but 2 payment names"), "{err}");
    }

    #[test]
    fn kwargs_take_state_and_payment_names_when_the_python_side_sends_them(
    ) -> Result<(), serde_json::Error> {
        let kwargs: MultistateClockKwargs = serde_json::from_str(
            r#"{"n_states": 2, "clock": [-1, 0], "edges": [[0, 1]], "payments": [],
                "given": 0, "state_names": ["active", "disabled"], "payment_names": []}"#,
        )?;
        assert_eq!(kwargs.state_names, ["active", "disabled"]);
        assert!(kwargs.payment_names.is_empty());
        Ok(())
    }

    #[test]
    fn the_plugin_runs_the_pooled_check_on_its_last_inputs() {
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let mut inputs = columns(&[&case]);
        // 3 + 2 * (4 edges + 3 payments) = 17: edge 3's cells past the rung are input 20.
        let drift = on_tail(2, 6, |t, d| if (t, d) == (5, 4) { 0.1 } else { 0.2 });
        inputs[20] = lists(&[&drift]);
        let err = multistate_clock(&inputs, &spec).unwrap_err().to_string();
        assert!(err.contains("at t=5, d=4 it is 0.1"), "{err}");
    }

    #[test]
    fn a_state_no_life_has_reached_yet_holds_positive_zero_lives() -> PolarsResult<()> {
        // In the tiny case `d` is first reached at t = 1 and `x` at t = 2, so
        // before then each sums no cell at all. An empty sum of doubles is
        // -0.0: equal to 0.0, so no tolerance sees it, but a sign test, a CSV
        // and a reader that counts from +0.0 do. +0.0 is the double whose
        // bits are all zero.
        let (spec, case) = tiny(3);
        let out = fold_row(&spec, &case.row())?;
        for (s, t) in [(1, 0), (2, 0), (2, 1)] {
            let lives = out.occ[s][t];
            assert_eq!(lives.to_bits(), 0, "occ_{s} at t={t}: {lives:?}");
        }
        // Seeded on claim, `a` is first reached a period in.
        let (spec, case) = seeded_claim(Clock::Full);
        let lives = fold_row(&spec, &case.row())?.occ[0][0];
        assert_eq!(lives.to_bits(), 0, "occ_0 at t=0: {lives:?}");
        Ok(())
    }

    #[test]
    fn kwargs_read_the_first_periods_the_python_side_sends() -> Result<(), serde_json::Error> {
        let kwargs: MultistateClockKwargs = serde_json::from_str(
            r#"{"n_states": 3, "clock": [-1, 0, -1], "edges": [[0, 1], [1, 2]],
                "payments": [], "given": 0, "first_periods": [0, 1, null]}"#,
        )?;
        assert_eq!(kwargs.first_periods, vec![Some(0), Some(1), None]);
        let unsent: MultistateClockKwargs = serde_json::from_str(
            r#"{"n_states": 2, "clock": [-1, -1], "edges": [[0, 1]], "payments": [],
                "given": 0}"#,
        )?;
        assert!(unsent.first_periods.is_empty());
        Ok(())
    }

    #[test]
    fn a_reach_the_caller_laid_out_otherwise_is_refused_as_its_fault() -> PolarsResult<()> {
        // `active`, `disabled` and `exited` are first reached at 0, 1 and 2.
        let (spec, case) = tiny(3);
        let spec = named(spec, &["active", "disabled", "exited"]);
        let agreed = MultistateClockKwargs {
            first_periods: vec![Some(0), Some(1), Some(2)],
            ..spec.clone()
        };
        assert_same(
            &fold_row(&agreed, &case.row())?,
            &fold_row(&spec, &case.row())?,
            0.0,
        );
        for (sent, said) in [
            (
                vec![Some(0), Some(3), Some(2)],
                "the grid of 'disabled' from period 3, and the edges from the given state \
                 bring one there from period 1",
            ),
            (
                vec![Some(0), None, Some(2)],
                "the grid of 'disabled' at no period, and the edges from the given state \
                 bring one there from period 1",
            ),
            (
                vec![Some(0), Some(1), Some(1)],
                "the grid of 'exited' from period 1, and the edges from the given state \
                 bring one there from period 2",
            ),
        ] {
            let disagreed = MultistateClockKwargs {
                first_periods: sent,
                ..spec.clone()
            };
            let err = Graph::new(&disagreed)
                .err()
                .map(|e| e.to_string())
                .unwrap_or_default();
            assert!(
                err.starts_with("multistate_clock: internal invariant violation: "),
                "{err}"
            );
            assert!(err.contains(said), "{err}");
        }
        let short = MultistateClockKwargs {
            first_periods: vec![Some(0)],
            ..spec
        };
        let err = Graph::new(&short)
            .err()
            .map(|e| e.to_string())
            .unwrap_or_default();
        assert!(err.contains("3 states but 1 first periods"), "{err}");
        Ok(())
    }

    #[test]
    fn a_refusal_a_model_can_reach_names_no_kernel() {
        // A rate outside [0, 1], exits above one and a negative count are a
        // model's to meet: said in its words, with no kernel name. A list off
        // its layout only the caller can send, and its refusal names the kernel.
        let (spec, mut case) = tiny(3);
        case.edge_grid[0][1] = 1.5;
        let outside = fold_row(&spec, &case.row()).unwrap_err().to_string();
        assert!(
            outside.starts_with("the rate on edge 0->1 at t=1 is 1.5, outside [0, 1]"),
            "{outside}"
        );
        let (spec, mut over) = three_exits([0.5, 0.5, 0.0], 3);
        over.edge_grid[2][grid_idx(&Clock::Full, 1, 0)] = 0.6;
        let above = fold_row(&spec, &over.row()).unwrap_err().to_string();
        assert!(
            above.starts_with("the exits from state 1 at t=1, d=0"),
            "{above}"
        );
        let negative = counts(&Series::new("seed".into(), [-3_i64]), "the count")
            .unwrap_err()
            .to_string();
        assert!(
            negative.starts_with("the count is -3 for one policy"),
            "{negative}"
        );
        let (spec, mut short) = tiny(3);
        short.edge_grid[1].truncate(3);
        let fault = fold_row(&spec, &short.row()).unwrap_err().to_string();
        assert!(
            fault.starts_with("multistate_clock: the rate on edge 1->2: 3 values"),
            "{fault}"
        );
    }

    #[test]
    fn a_seed_too_many_periods_in_to_count_its_projection_past_is_refused() -> PolarsResult<()> {
        // The seed lane counts seed_d + t, which the caller adds in a signed
        // 64-bit integer: a seed with no room for its horizon past it would
        // wrap there, so it is refused; one with room is folded.
        let (spec, mut case) = seeded_claim(Clock::Full);
        case.seed_d = LARGEST_COUNT - case.horizon;
        fold_row(&spec, &case.row())?;
        case.seed_d += 1;
        let err = fold_row(&spec, &case.row()).unwrap_err().to_string();
        assert!(
            err.starts_with("the count of periods in the state at valuation is"),
            "{err}"
        );
        Ok(())
    }

    #[test]
    fn the_graph_names_the_states_of_the_kwargs_it_refuses() {
        let (spec, _) = tiny(3);
        let spec = named(spec, &["active", "disabled", "exited"]);
        let mut twice = spec.clone();
        twice.edges.push([1, 2]);
        let mut unread = spec.clone();
        unread.clock[1] = -2;
        let mut outside = spec;
        outside.edges.push([1, 7]);
        for (kwargs, said) in [
            (twice, "the edge 'disabled' -> 'exited' is declared twice"),
            (unread, "'disabled' has clock setting -2"),
            (
                outside,
                "edge 2, 'disabled' -> state 7, names a state outside the 3 states",
            ),
        ] {
            let err = Graph::new(&kwargs)
                .err()
                .map(|e| e.to_string())
                .unwrap_or_default();
            assert!(err.contains(said), "{err}");
        }
    }

    /// `ultimate_after_two`'s kwargs with its states and payments named.
    fn named_two(clock: Clock, given: usize, seed_d: usize) -> (MultistateClockKwargs, Case) {
        let (spec, case) = ultimate_after_two(clock, given, seed_d);
        let mut spec = named(spec, &["active", "disabled", "dead"]);
        spec.payment_names = vec!["benefit".into(), "premium".into(), "death".into()];
        (spec, case)
    }

    // The plugin's inputs for `ultimate_after_two`: 3 + 2 * (4 edges + 3
    // payments) = 17 before the groups past the rung, then edges 17..21, the
    // edges' seed lanes 21..25, the payments 25..28 and their seed lanes 28..31.
    const BENEFIT_PAST: usize = 25;
    const DEATH_PAST: usize = 27;
    const BENEFIT_LANE_PAST: usize = 28;
    const DEATH_LANE_PAST: usize = 30;

    #[test]
    fn a_pattern_past_the_rung_that_agrees_passes_the_pooled_check() -> PolarsResult<()> {
        // The benefit is 80 from two months on claim, past the rung as on it.
        let (spec, case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let graph = Graph::new(&spec)?;
        let recover = on_tail(2, 6, |t, _| 0.1 * (1.0 + 0.02 * t as f64));
        let die = on_tail(2, 6, |_, _| 0.2);
        let benefit = on_tail(2, 6, |_, _| 80.0);
        let past = pool(4, 3, &[(2, recover.as_slice()), (3, die.as_slice())], &[]);
        check_pool(
            &graph,
            &case.row(),
            &with_patterns(past, &[(0, benefit.as_slice())], &[]),
        )
    }

    #[test]
    fn a_checked_pattern_past_the_rung_values_the_full_grid() -> PolarsResult<()> {
        // Every group past the rung sent, each equal to the rung: the plugin
        // answers, and its cash, reserves and values at the start are the
        // full grid's.
        let (full_spec, full) = ultimate_after_two(Clock::Full, 0, 0);
        let (pooled_spec, pooled) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let recover = on_tail(2, 6, |t, _| 0.1 * (1.0 + 0.02 * t as f64));
        let die = on_tail(2, 6, |_, _| 0.2);
        let benefit = on_tail(2, 6, |_, _| 80.0);
        let mut inputs = columns(&[&pooled]);
        inputs[19] = lists(&[&recover]);
        inputs[20] = lists(&[&die]);
        inputs[BENEFIT_PAST] = lists(&[&benefit]);
        let out = multistate_clock(&inputs, &pooled_spec)?;
        assert_row_is(&out, 0, &fold_row(&pooled_spec, &pooled.row())?, 3)?;
        let whole = fold_row(&full_spec, &full.row())?;
        for p in 0..3 {
            let cash = list_row(&out, &format!("cf_{p}"), 0)?;
            assert_close(&cash, &whole.cf[p], TOL, &format!("cf_{p}"));
            for i in 0..3 {
                let held = list_row(&out, &format!("held_{i}_{p}"), 0)?;
                assert_close(&held, &whole.held[i * 3 + p], TOL, &format!("held_{i}_{p}"));
            }
            let v0 = out.struct_()?.field_by_name(&format!("v0_{p}"))?;
            let v0 = v0.f64()?.get(0).unwrap_or(f64::NAN);
            assert!(
                (v0 - whole.v0[p]).abs() <= TOL,
                "v0_{p}: {v0} vs {}",
                whole.v0[p]
            );
        }
        Ok(())
    }

    #[test]
    fn a_pattern_past_the_rung_that_differs_is_refused_naming_the_payment() {
        let (spec, case) = named_two(Clock::Pooled(2), 0, 0);
        let mut inputs = columns(&[&case]);
        let drift = on_tail(2, 6, |t, d| if (t, d) == (5, 4) { 70.0 } else { 80.0 });
        inputs[BENEFIT_PAST] = lists(&[&drift]);
        let err = multistate_clock(&inputs, &spec).unwrap_err().to_string();
        assert!(
            err.contains("'disabled' pools every life 2 or more periods"),
            "{err}"
        );
        assert!(err.contains("The pattern of 'benefit' is not:"), "{err}");
        assert!(
            err.contains("at t=5, d=4 it is 70, and at t=5, d=2 -- the pooled rung -- it is 80"),
            "{err}"
        );
        assert!(!err.contains("multistate_clock"), "{err}");
    }

    #[test]
    fn a_pattern_on_the_seed_lane_past_the_rung_is_held_to_the_rung() -> PolarsResult<()> {
        // The claim starts a month in, so it is past the rung from t = 2; the
        // benefit there is 80, and 70 at t = 3 is refused.
        let (spec, case) = named_two(Clock::Pooled(2), 1, 1);
        let mut inputs = columns(&[&case]);
        let exact = per_period(6, |_| 80.0);
        inputs[BENEFIT_LANE_PAST] = lists(&[&exact]);
        assert_row_is(
            &multistate_clock(&inputs, &spec)?,
            0,
            &fold_row(&spec, &case.row())?,
            3,
        )?;
        let drift = per_period(6, |t| if t == 3 { 70.0 } else { 80.0 });
        inputs[BENEFIT_LANE_PAST] = lists(&[&drift]);
        let err = multistate_clock(&inputs, &spec).unwrap_err().to_string();
        assert!(err.contains("The pattern of 'benefit' is not:"), "{err}");
        assert!(
            err.contains(
                "on the seed lane at t=3, d=4 it is 70, and on the pooled rung (d=2) it is 80"
            ),
            "{err}"
        );
        Ok(())
    }

    #[test]
    fn a_pattern_sent_past_the_rung_for_a_payment_on_a_move_is_the_caller_s_fault() {
        // A payment on a move takes one value per period and reads no clock,
        // so nothing past a rung is ever sent for it: on the cells or the lane.
        let (spec, case) = named_two(Clock::Pooled(2), 0, 0);
        for at in [DEATH_PAST, DEATH_LANE_PAST] {
            let mut inputs = columns(&[&case]);
            let stray = vec![1000.0; 6];
            inputs[at] = lists(&[&stray]);
            let err = multistate_clock(&inputs, &spec).unwrap_err().to_string();
            assert!(
                err.starts_with(
                    "multistate_clock: the pattern of 'death' past a pooled rung was sent, \
                     but a payment on a move takes one value per period and reads no clock"
                ),
                "input {at}: {err}"
            );
        }
    }

    #[test]
    fn the_pool_tolerance_holds_a_large_pattern_to_the_bit() -> PolarsResult<()> {
        // One unit in the last place is 2.2e-16 at 1 and 8.9e-16 at 4, both
        // within 1e-15; 1.8e-15 at 8 and 1.5e-11 at 1e5, both beyond it.
        assert_eq!(POOL_TOLERANCE.to_bits(), 1e-15_f64.to_bits());
        let (spec, mut case) = ultimate_after_two(Clock::Pooled(2), 0, 0);
        let graph = Graph::new(&spec)?;
        for (rung, one_ulp_passes) in [(1.0, true), (4.0, true), (8.0, false), (1.0e5, false)] {
            case.pay_grid[0] = vec![rung; grid_len(&Clock::Pooled(2), 6)];
            let same = on_tail(2, 6, |_, _| rung);
            let past = with_patterns(pool(4, 3, &[], &[]), &[(0, same.as_slice())], &[]);
            check_pool(&graph, &case.row(), &past)?;
            let above = f64::from_bits(rung.to_bits() + 1);
            let next = on_tail(2, 6, |_, _| above);
            let past = with_patterns(pool(4, 3, &[], &[]), &[(0, next.as_slice())], &[]);
            let checked = check_pool(&graph, &case.row(), &past);
            assert_eq!(
                checked.is_ok(),
                one_ulp_passes,
                "a rung of {rung}, one unit in the last place above it: {checked:?}"
            );
        }
        Ok(())
    }

    #[test]
    fn the_pool_tolerance_holds_a_large_pattern_on_the_seed_lane_to_the_bit() -> PolarsResult<()> {
        // The lane has its own comparison with the rung, so the bound is held
        // there too: a claim a month in is past the rung from t = 2.
        let (spec, mut case) = named_two(Clock::Pooled(2), 1, 1);
        let graph = Graph::new(&spec)?;
        for (rung, one_ulp_passes) in [(1.0, true), (4.0, true), (8.0, false), (1.0e5, false)] {
            case.pay_seed[0] = per_period(6, |_| rung);
            let same = per_period(6, |_| rung);
            let past = with_patterns(pool(4, 3, &[], &[]), &[], &[(0, same.as_slice())]);
            check_pool(&graph, &case.row(), &past)?;
            let above = f64::from_bits(rung.to_bits() + 1);
            let next = per_period(6, |_| above);
            let past = with_patterns(pool(4, 3, &[], &[]), &[], &[(0, next.as_slice())]);
            let checked = check_pool(&graph, &case.row(), &past);
            assert_eq!(
                checked.is_ok(),
                one_ulp_passes,
                "a lane of {rung}, one unit in the last place above it: {checked:?}"
            );
        }
        Ok(())
    }

    #[test]
    fn payments_valued_in_another_order_give_the_same_fields_reordered() -> PolarsResult<()> {
        // Each payment folds back on its own, so the order the caller sends
        // them in moves its fields and not one bit of them.
        let bits = |values: &[f64]| values.iter().map(|v| v.to_bits()).collect::<Vec<_>>();
        for (given, seed_d) in [(0, 0), (1, 1)] {
            let (spec, case) = ultimate_after_two(Clock::Pooled(2), given, seed_d);
            let order = [2, 0, 1];
            let mut moved_spec = spec.clone();
            moved_spec.payments = order.iter().map(|&p| spec.payments[p].clone()).collect();
            let mut moved = case.clone();
            moved.pay_grid = order.iter().map(|&p| case.pay_grid[p].clone()).collect();
            moved.pay_seed = order.iter().map(|&p| case.pay_seed[p].clone()).collect();
            let out = fold_row(&spec, &case.row())?;
            let reordered = fold_row(&moved_spec, &moved.row())?;
            for (s, lives) in out.occ.iter().enumerate() {
                assert_close(&reordered.occ[s], lives, 0.0, "occ");
            }
            for (q, &p) in order.iter().enumerate() {
                assert_eq!(bits(&reordered.cf[q]), bits(&out.cf[p]), "cf {p}");
                assert_eq!(reordered.v0[q].to_bits(), out.v0[p].to_bits(), "v0 {p}");
                for s in 0..3 {
                    assert_eq!(
                        bits(&reordered.held[s * 3 + q]),
                        bits(&out.held[s * 3 + p]),
                        "held {s} {p}"
                    );
                }
            }
        }
        Ok(())
    }

    #[test]
    fn a_reach_sent_for_a_state_no_life_reaches_is_refused_as_the_caller_s_fault() {
        // `lapsed` (3) -> `dead` leaves a state no edge path from `active`
        // reaches, so the fold walks it at no period; a period sent for it is
        // a plan laid out for another graph.
        let edges = vec![[0, 1], [1, 2], [1, 0], [3, 2]];
        let mut kwargs = named(
            spec(vec![-1, 0, -1, -1], edges, Vec::new(), 0),
            &["active", "disabled", "dead", "lapsed"],
        );
        kwargs.first_periods = vec![Some(0), Some(1), Some(2), Some(1)];
        let err = Graph::new(&kwargs)
            .err()
            .map(|e| e.to_string())
            .unwrap_or_default();
        assert!(
            err.starts_with("multistate_clock: internal invariant violation: "),
            "{err}"
        );
        assert!(
            err.contains(
                "the grid of 'lapsed' from period 1, and the edges from the given state \
                 bring one there at no period"
            ),
            "{err}"
        );
    }

    /// Every fixture the cells are checked over: unclocked, clocked from an
    /// unclocked start, and seeded on a clocked lane, full and pooled.
    fn cell_cases() -> Vec<(String, MultistateClockKwargs, Case)> {
        let mut cases = Vec::new();
        for clock in [Clock::Full, Clock::Pooled(2)] {
            for (given, seed_d) in [(0, 0), (1, 1)] {
                let (spec, case) = ultimate_after_two(clock, given, seed_d);
                cases.push((
                    format!("ultimate_after_two {clock:?} given={given}"),
                    spec,
                    case,
                ));
            }
            let (spec, case) = seeded_claim(clock);
            cases.push((format!("seeded_claim {clock:?}"), spec, case));
        }
        let (spec, case) = three_state(0);
        cases.push(("three_state".to_string(), spec, case));
        let (spec, case) = tiny(3);
        cases.push(("tiny".to_string(), spec, case));
        cases
    }

    /// The cells of state `s` at period `t`.
    fn period<'a>(grid: &'a [f64], clock: &Clock, t: usize) -> &'a [f64] {
        let start = grid_idx(clock, t, 0);
        &grid[start..start + row_width(clock, t)]
    }

    #[test]
    fn cells_sum_to_the_occupancy_the_fold_reports() -> PolarsResult<()> {
        for (name, spec, case) in cell_cases() {
            let graph = Graph::new(&spec)?;
            let (out, cells) = fold_row_cells(&spec, &case.row())?;
            let seeded = !cells.lives_lane.is_empty();
            assert_eq!(seeded, graph.seeded, "{name}");
            if seeded {
                assert_eq!(cells.lives_lane.len(), case.horizon + 1, "{name}");
            }
            for s in 0..spec.n_states {
                let clock = graph.clocks[s];
                assert_eq!(
                    cells.lives_grid[s].len(),
                    grid_len(&clock, case.horizon + 1),
                    "{name} state {s}"
                );
                for t in 0..=case.horizon {
                    let mut total = period(&cells.lives_grid[s], &clock, t)
                        .iter()
                        .fold(0.0, |total, x| total + x);
                    if seeded && s == spec.given {
                        total += cells.lives_lane[t];
                    }
                    assert_eq!(
                        total.to_bits(),
                        out.occ[s][t].to_bits(),
                        "{name} state {s} t={t}: {total} vs {}",
                        out.occ[s][t]
                    );
                }
            }
        }
        Ok(())
    }

    #[test]
    fn cells_times_values_give_the_held_reserve() -> PolarsResult<()> {
        for (name, spec, case) in cell_cases() {
            let graph = Graph::new(&spec)?;
            let n_pay = spec.payments.len();
            let (out, cells) = fold_row_cells(&spec, &case.row())?;
            let seeded = !cells.lives_lane.is_empty();
            assert_eq!(cells.value_grid.len(), n_pay, "{name}");
            assert_eq!(cells.value_lane.len(), n_pay, "{name}");
            for p in 0..n_pay {
                assert_eq!(cells.value_lane[p].len(), cells.lives_lane.len(), "{name}");
                for s in 0..spec.n_states {
                    let clock = graph.clocks[s];
                    let values = &cells.value_grid[p][s];
                    assert_eq!(values.len(), cells.lives_grid[s].len(), "{name}");
                    for t in 0..=case.horizon {
                        let lives = period(&cells.lives_grid[s], &clock, t);
                        let mut held = lives
                            .iter()
                            .zip(period(values, &clock, t))
                            .fold(0.0, |total, (x, value)| total + x * value);
                        if seeded && s == spec.given {
                            held += cells.lives_lane[t] * cells.value_lane[p][t];
                        }
                        let want = out.held[s * n_pay + p][t];
                        let bit_equal = held.to_bits() == want.to_bits();
                        assert!(
                            (held - want).abs() <= TOL * want.abs().max(1.0),
                            "{name} payment {p} state {s} t={t}: {held} vs {want} \
                             (bit-equal: {bit_equal})"
                        );
                    }
                    // A value at T, and a value where no life can be, is 0.
                    for t in 0..=case.horizon {
                        let reached = graph.reached(s, t);
                        for (d, value) in period(values, &clock, t).iter().enumerate() {
                            if t == case.horizon || !reached.contains(&d) {
                                assert_eq!(
                                    value.to_bits(),
                                    0.0_f64.to_bits(),
                                    "{name} payment {p} state {s} (t={t}, d={d})"
                                );
                            }
                        }
                    }
                }
            }
        }
        Ok(())
    }

    #[test]
    fn the_starting_cell_s_value_is_v0() -> PolarsResult<()> {
        for (name, spec, case) in cell_cases() {
            let (out, cells) = fold_row_cells(&spec, &case.row())?;
            for p in 0..spec.payments.len() {
                let start = if cells.lives_lane.is_empty() {
                    cells.value_grid[p][spec.given][0]
                } else {
                    cells.value_lane[p][0]
                };
                assert_eq!(start.to_bits(), out.v0[p].to_bits(), "{name} payment {p}");
            }
        }
        Ok(())
    }

    fn assert_bits(left: &[f64], right: &[f64], what: &str) {
        let left: Vec<u64> = left.iter().map(|x| x.to_bits()).collect();
        let right: Vec<u64> = right.iter().map(|x| x.to_bits()).collect();
        assert_eq!(left, right, "{what}");
    }

    fn assert_all_bits(left: &[Vec<f64>], right: &[Vec<f64>], what: &str) {
        assert_eq!(left.len(), right.len(), "{what}");
        for (k, (l, r)) in left.iter().zip(right).enumerate() {
            assert_bits(l, r, &format!("{what}[{k}]"));
        }
    }

    #[test]
    fn fold_row_is_unchanged() -> PolarsResult<()> {
        for (name, spec, case) in cell_cases() {
            let plain = fold_row(&spec, &case.row())?;
            let (with_cells, _) = fold_row_cells(&spec, &case.row())?;
            assert_all_bits(&plain.occ, &with_cells.occ, &format!("{name} occ"));
            assert_all_bits(&plain.cf, &with_cells.cf, &format!("{name} cf"));
            assert_all_bits(&plain.held, &with_cells.held, &format!("{name} held"));
            assert_bits(&plain.v0, &with_cells.v0, &format!("{name} v0"));
        }
        Ok(())
    }

    #[test]
    fn fold_row_cells_refuses_what_fold_row_refuses() {
        let (spec, mut case) = tiny(3);
        case.edge_grid[0][2] = f64::NAN;
        let plain = fold_row(&spec, &case.row())
            .map(|_| ())
            .map_err(|e| e.to_string());
        let cells = fold_row_cells(&spec, &case.row())
            .map(|_| ())
            .map_err(|e| e.to_string());
        assert!(plain.is_err(), "{plain:?}");
        assert_eq!(plain, cells);
    }

    #[test]
    fn the_cells_plugin_answers_each_row_as_the_fold_does() -> PolarsResult<()> {
        let (spec, full) = ultimate_after_two(Clock::Full, 1, 1);
        let (_, mut other) = ultimate_after_two(Clock::Full, 1, 1);
        other.v = vec![0.95; other.horizon];
        let out = multistate_clock_cells(&columns(&[&full, &other]), &spec)?;
        assert_eq!(out.len(), 2);
        let names: Vec<String> = out
            .struct_()?
            .fields_as_series()
            .iter()
            .map(|s| s.name().to_string())
            .collect();
        assert_eq!(
            names,
            [
                "lives__0",
                "lives__1",
                "lives__2",
                "lives__lane",
                "value__0__0",
                "value__0__1",
                "value__0__2",
                "value__0__lane",
                "value__1__0",
                "value__1__1",
                "value__1__2",
                "value__1__lane",
                "value__2__0",
                "value__2__1",
                "value__2__2",
                "value__2__lane",
            ]
        );
        for (r, case) in [&full, &other].into_iter().enumerate() {
            let (_, cells) = fold_row_cells(&spec, &case.row())?;
            for s in 0..3 {
                assert_bits(
                    &list_row(&out, &format!("lives__{s}"), r)?,
                    &cells.lives_grid[s],
                    &format!("row {r} lives {s}"),
                );
                for p in 0..3 {
                    assert_bits(
                        &list_row(&out, &format!("value__{p}__{s}"), r)?,
                        &cells.value_grid[p][s],
                        &format!("row {r} value {p} {s}"),
                    );
                }
            }
            assert_bits(
                &list_row(&out, "lives__lane", r)?,
                &cells.lives_lane,
                &format!("row {r} lane"),
            );
            for p in 0..3 {
                assert_bits(
                    &list_row(&out, &format!("value__{p}__lane"), r)?,
                    &cells.value_lane[p],
                    &format!("row {r} value lane {p}"),
                );
            }
        }

        // Unseeded, the lanes are empty lists.
        let (spec, case) = tiny(3);
        let out = multistate_clock_cells(&columns(&[&case]), &spec)?;
        assert!(list_row(&out, "lives__lane", 0)?.is_empty());
        assert!(list_row(&out, "value__0__lane", 0)?.is_empty());
        assert_eq!(
            list_row(&out, "lives__1", 0)?.len(),
            grid_len(&Clock::Full, 4)
        );
        Ok(())
    }

    #[test]
    fn the_cells_plugin_refuses_as_the_fold_plugin_does() {
        let (spec, mut case) = tiny(3);
        case.edge_grid[0][2] = 1.5;
        let inputs = columns(&[&case]);
        let plain = multistate_clock(&inputs, &spec)
            .map(|_| ())
            .map_err(|e| e.to_string());
        let cells = multistate_clock_cells(&inputs, &spec)
            .map(|_| ())
            .map_err(|e| e.to_string());
        assert!(plain.is_err(), "{plain:?}");
        assert_eq!(plain, cells);
        // The wrong number of inputs is the caller's fault in both.
        let short = &inputs[..inputs.len() - 1];
        let plain = multistate_clock(short, &spec)
            .map(|_| ())
            .map_err(|e| e.to_string());
        let cells = multistate_clock_cells(short, &spec)
            .map(|_| ())
            .map_err(|e| e.to_string());
        assert!(plain.is_err(), "{plain:?}");
        assert_eq!(plain, cells);
    }

    #[test]
    fn the_cells_plugin_answers_no_rows_for_an_empty_frame() -> PolarsResult<()> {
        let (spec, case) = tiny(3);
        let empty: Vec<Series> = columns(&[&case]).iter().map(|s| s.slice(0, 0)).collect();
        let out = multistate_clock_cells(&empty, &spec)?;
        assert_eq!(out.len(), 0);
        assert_eq!(out.struct_()?.fields_as_series().len(), 3 + 1 + 3 + 1);
        Ok(())
    }
}
