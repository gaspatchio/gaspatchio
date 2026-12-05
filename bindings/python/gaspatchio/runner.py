# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Model runner utilities for actuarial model execution and profiling."""

import contextlib
import gc
import hashlib
import importlib.util
import math
import sys
import time
import traceback
from collections.abc import Callable, Sequence
from functools import partial
from itertools import accumulate
from pathlib import Path
from typing import Any, Literal, NamedTuple, Protocol, runtime_checkable

import polars as pl
from loguru import logger
from pydantic import BaseModel, ConfigDict

from gaspatchio import ActuarialFrame
from gaspatchio import run_model as dsl_run_model
from gaspatchio._beside import importable_beside
from gaspatchio._dtypes import with_integers_as_i64
from gaspatchio.engines.protocol import _BLOCK_BYTES
from gaspatchio.errors.policy_locator import telling_the_policy_id_column
from gaspatchio.frame._across_rows import (
    ReadAcrossRowsError,
    frame_is_not_the_book,
    one_batch_of_several,
    the_run_s_book,
)
from gaspatchio.frame.base import _frame_over_the_book
from gaspatchio.frame.graph.fingerprint import canonical_bytes, selection_local
from gaspatchio.scenarios import _auto_batch, _memory
from gaspatchio.scenarios._auto_batch import (
    bounded_seed_size,
    process_rss_bytes,
    size_to_budget,
)
from gaspatchio.scenarios._batch import _high_water_bytes, _measure_peak
from gaspatchio.util import read_model_points


class ModelRunConfig(BaseModel):
    """Configuration for running a GasPatchIO model."""

    directory: Path
    model_file: str = "model.py"
    model_points_file: str = "model-points.parquet"
    mode: Literal["debug", "optimize"] = "debug"
    model_function_name: str = "main"
    id_column_name: str | None = None


class RunMetrics(BaseModel):
    """Metrics collected during a model run."""

    total_time_s: float
    profile_info: Any
    tracked_column_order: list[str] | None = None


class RunSizing:
    """What an auto run's trial batches (its seeds) took, to size its batches.

    ``seeds_seconds`` is the sizing's own time, from its start to its answer:
    every seed's run and what it rehearsed of handing its rows on.
    ``budget_bytes`` is the memory the batches were sized to, and ``seeds``
    the sizer's record of each seed, smallest first. ``loading_seconds`` is
    the run's time before its first seed: loading the model and reading the
    book.
    """

    __slots__ = ("budget_bytes", "loading_seconds", "seeds", "seeds_seconds")

    def __init__(
        self,
        *,
        seeds_seconds: float,
        budget_bytes: int,
        seeds: Sequence["_Seed"],
        loading_seconds: float = 0.0,
    ) -> None:
        """Record what the seeds took."""
        self.seeds_seconds = seeds_seconds
        self.budget_bytes = budget_bytes
        self.seeds: tuple[_Seed, ...] = tuple(seeds)
        self.loading_seconds = loading_seconds


class BookProjection(NamedTuple):
    """The book's time, projected from the trial batches, or why it was not.

    ``seconds`` is None where nothing is projected, and ``not_projected``
    says why. The rest are what the projection was made from.
    """

    seconds: float | None
    not_projected: str | None
    fixed_seconds: float = 0.0
    seconds_per_policy: float = 0.0
    batch: int = 0
    seeds_seconds: float = 0.0
    startup_seconds: float = 0.0


def project_book_seconds(
    sizing: RunSizing | None, book_size: int, *, startup_seconds: float = 0.0
) -> BookProjection:
    """Project a ``book_size``-policy book's time from the run's trial batches.

    Ruled 2026-11-20: each seed is timed over a batch's whole cycle, so a batch costs a
    fixed time whatever its rows and a time a policy -- the line through
    the last two seeds. The book is the seeds' own time, that fixed time for
    each batch the book would take at the size the run would choose for it,
    and the time a policy for each of its policies. It tells minutes from
    hours and no more, and it falls short on a model whose batches slow as
    they grow. It is ``gspio run -o``'s time (ruled 2026-11-22): the seeds rehearse that
    run's writer, and the batch is the size that run would cut.
    ``startup_seconds`` is the process's own time before the run's first
    seed -- the interpreter, the imports, loading the model and reading the
    book -- which ``run -o``'s wall time includes (ruled 2026-11-22).
    """
    # The line is the last two seeds, whichever they are, as the rule ruled
    # 2026-11-20 was measured: 124 of 127 models in the right band. A rule
    # that left out the first seed, the process's first call of main(), came
    # from trivial models whose seeds take hundredths of a second, and left 87
    # of 130 unprojected (ruled 2026-11-22).
    if sizing is None or len(sizing.seeds) < 2:  # noqa: PLR2004 -- a line needs two seeds
        return BookProjection(None, "too few policies given for trial batches")
    cost = _the_cost_of_a_batch(sizing.seeds)
    if cost.seconds_per_policy <= 0:
        return BookProjection(None, "the trial batches gave no time per policy")
    try:
        _, batch = _the_sizes_for(sizing.seeds, book_size, sizing.budget_bytes)
    except _memory.IrreducibleCellError:
        return BookProjection(
            None,
            f"no batch of a {book_size:,}-policy book fits this machine's "
            "memory budget",
        )
    batch = max(1, min(batch, book_size))
    seconds = (
        startup_seconds
        + sizing.seeds_seconds
        + math.ceil(book_size / batch) * cost.fixed_seconds
        + book_size * cost.seconds_per_policy
    )
    return BookProjection(
        seconds,
        None,
        fixed_seconds=cost.fixed_seconds,
        seconds_per_policy=cost.seconds_per_policy,
        batch=batch,
        seeds_seconds=sizing.seeds_seconds,
        startup_seconds=startup_seconds,
    )


class ModelRunResult(BaseModel):
    """Result object containing outputs from a model run."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    status: Literal["success", "error"] = "success"
    result: pl.DataFrame | None = None
    metrics: RunMetrics | None = None
    errors: list[str] | None = None
    error_message: str | None = None
    # The frame the model finished on, beside the values it produced. The
    # values alone cannot answer a question about a node -- which definition
    # of a twice-written column a number belongs to, what a compiled
    # rollforward's balance was -- because those are facts about the
    # calculation log rather than about the columns. ``gspio run
    # --every-node`` reads them off this.
    frame: ActuarialFrame | None = None
    # How a run reached its values where it did not run as asked. For a
    # single-policy run, the read across rows that sent it to the whole book,
    # and the book it ran -- "ran the 4-policy book and selected policy 1".
    # For a batched run, the read across rows that sent the whole book
    # through as one batch -- "model.py:3 reads across rows (a sum over the
    # frame), so the 7-policy book ran as one batch". None where the run ran
    # as asked: the policy alone, the book in its batches, or the whole book.
    route: str | None = None
    # How a batched run sized to this machine's memory cut the book -- "Ran
    # the 100,000-policy book in 23 batches of 4,400 policies." -- so a run
    # that was not told its batch size is told it. None where the size was
    # told, or where the book was not cut.
    cut: str | None = None
    # The most policies a batch was given, told or sized, where the run cut
    # the book: the size a record of the run states. None where it ran whole.
    batch_size: int | None = None
    # What an auto run's trial batches took, where they ran: the grade's
    # speed line and its projected time are read off it (ruled 2026-11-20). None where
    # the batch size was told, or the book was too small for trial batches.
    sizing: RunSizing | None = None


def load_model_from_path(
    model_path: Path | str, function_name: str = "life_model"
) -> Callable[..., Any]:
    """Dynamically load a model function from a Python file."""
    model_path = Path(model_path)
    if not model_path.exists():
        msg = f"Model file not found: {model_path}"
        raise FileNotFoundError(msg)

    spec = importlib.util.spec_from_file_location("model_module", model_path)
    if spec is None or spec.loader is None:
        msg = f"Could not load module spec from {model_path}"
        raise ImportError(msg)

    model_module = importlib.util.module_from_spec(spec)
    # Register before exec: dataclasses, get_type_hints, and pickle resolve a
    # module's string annotations by looking its name up in sys.modules.
    sys.modules[spec.name] = model_module
    try:
        # With the model's own directory importable, as `python model.py`
        # has it: a helper beside the model is imported by its bare name.
        with importable_beside(model_path):
            spec.loader.exec_module(model_module)
    except BaseException:
        # Don't leave a half-executed module shadowing the next load.
        del sys.modules[spec.name]
        raise

    # Look specifically for the specified function name
    model_function = getattr(model_module, function_name, None)
    if callable(model_function):
        # Checked callable just above; getattr itself is typed Any.
        found: Callable[..., Any] = model_function
        return found

    msg = f"No function named '{function_name}' found in {model_path}"
    raise ValueError(msg)


def transpose_single_policy_result(result_df: pl.DataFrame) -> pl.DataFrame:
    """Transpose a single policy result for vector column display.

    Args:
        result_df: A DataFrame containing a single row with vector columns

    Returns:
        A transposed DataFrame with one row per element in the longest vector

    """
    if len(result_df) != 1:
        msg = "Transposition only works with a single policy result"
        raise ValueError(msg)

    # Detect List columns via DataFrame schema (more reliable than runtime checks)
    schema = result_df.schema
    vector_cols = [
        col_name for col_name, dtype in schema.items() if dtype.base_type() == pl.List
    ]
    scalar_cols = [
        col_name for col_name in result_df.columns if col_name not in vector_cols
    ]

    # Get the first (and only) row as a dictionary
    row = result_df.row(0, named=True)

    # Determine max length from vector columns
    max_length = 0
    for col_name in vector_cols:
        value = row[col_name]
        if value is not None:
            max_length = max(max_length, len(value))

    if max_length == 0:
        logger.info("No vector columns found in result, displaying as-is")
        return result_df

    # Create a new dictionary to build the transposed DataFrame
    transposed_data = {}

    # Spread vector columns across rows
    for col_name in vector_cols:
        vector = row[col_name]
        # If the vector is shorter than max_length, pad with None
        padded_vector = list(vector) + [None] * (max_length - len(vector))
        transposed_data[col_name] = padded_vector

    # Repeat scalar values for each row
    for col_name in scalar_cols:
        transposed_data[col_name] = [row[col_name]] * max_length

    # Create the transposed DataFrame
    return pl.DataFrame(transposed_data)


def _model_failure_message(error: Exception, *, mode: str) -> str:
    """Return what to tell somebody whose model did not run.

    One wording, wherever a command runs a model and has to say why it
    stopped. A debug run is diagnosed first -- the source location is put on
    the exception itself, which is where the verbose panel and the message
    below both read it from -- and a suppressed failure to diagnose leaves
    the plain message rather than replacing one error with another.

    The missing-attribute case carries the contract that causes it. A model
    whose ``main()`` reads a column its ``if __name__`` block attached runs
    standalone and dies here, and the bare attribute error reads as a typo
    hint, which is the one thing it is not.
    """
    # Imported here rather than at module scope: the error path is the only
    # caller, and the diagnosis machinery is not worth a run that succeeds.
    from gaspatchio.errors.exception_utils import (  # noqa: PLC0415
        enhance_exception_with_location,
    )

    if mode == "debug":
        with contextlib.suppress(Exception):
            enhance_exception_with_location(error)

    message = str(error)
    if "'ActuarialFrame' object has no attribute" in message:
        message += (
            " Note: this command builds the frame from the model-points file"
            " and calls main() with only those columns — a column attached"
            " outside main() (for example in an `if __name__ == '__main__':`"
            " block) is not visible here. Create it inside main() or add it"
            " to the model points."
        )
    return message


def _execute_model_run(  # noqa: PLR0913 -- keyword flags of the one execution path
    config: ModelRunConfig,
    data_lazy: pl.LazyFrame,
    model_func: Callable[..., Any],
    policy_id: str | None = None,
    *,
    across_rows_raises: bool = False,
    judged: bool = False,
    described: str | None = None,
) -> ModelRunResult:
    """Execute the model run logic.

    ``across_rows_raises`` lets a refusal of a read across rows
    (:class:`~gaspatchio.frame._across_rows.ReadAcrossRowsError`) leave this
    function as raised, rather than as an error result, so that a caller
    that ran one policy alone can run the whole book instead.

    ``judged`` says the caller has already judged the book's integer columns
    over every policy (:func:`~gaspatchio._dtypes.with_integers_as_i64`), so
    a batch keeps the types the whole book has rather than its own.

    ``described`` names the run in its log line -- "Batch 3 of 23" -- where
    it is not the full model run or a single policy's.
    """
    start_time = time.time()
    errors = []
    result_df = pl.DataFrame()
    profile_info = None
    run_description = described or (
        f"Single policy run (ID: {policy_id})" if policy_id else "Full model run"
    )

    # Check if data_lazy is empty *after* potential filtering
    # Note: head(1).collect() used instead of deprecated fetch(1)
    if data_lazy.head(1).collect().is_empty():
        error_suffix = f" for Policy ID '{policy_id}'" if policy_id else ""
        err_msg = f"No data found{error_suffix} after filtering."
        errors.append(err_msg)
        # Return error result instead of raising
        return ModelRunResult(
            status="error",
            result=None,
            metrics=None,
            errors=errors,
            error_message=err_msg,
        )

    # 5. Run the model using ActuarialFrame and dsl_run_model
    logger.debug("Setting up ActuarialFrame in {} mode...", config.mode)
    actuarial_frame = (
        _frame_over_the_book(data_lazy, mode=config.mode, judged=True)
        if judged
        else ActuarialFrame(data_lazy, mode=config.mode)
    )

    logger.debug("Running model function...")
    try:
        # A list kernel's refusal names the policy by the column the run was
        # told, where it was told one (errors/policy_locator.py).
        with telling_the_policy_id_column(config.id_column_name):
            # Use returned frame - models may create new ActuarialFrame instances
            result_frame = dsl_run_model(model_func, actuarial_frame)

            # 6. Collect result - profile() in debug, collect() in optimize
            logger.info("Collecting results...")
            if config.mode == "debug":
                # Debug mode: Enable profiling for timing information
                result_df, profile_info = result_frame.profile()
            else:
                # Optimize mode: Fast collection without profiling
                result_df = result_frame.collect()
                # Create empty profile to maintain interface
                profile_info = pl.DataFrame(
                    {
                        "node": [],
                        "start": [],
                        "end": [],
                    }
                )
    except Exception as e:
        if across_rows_raises and _the_read_refused(e) is not None:
            raise
        error_message = _model_failure_message(e, mode=config.mode)

        # Log that model execution failed (without repeating the full error)
        logger.debug("Model execution failed with {}", type(e).__name__)

        # Return error result instead of raising
        return ModelRunResult(
            status="error",
            result=None,
            metrics=None,
            errors=[error_message],
            error_message=error_message,
        )

    # Capture the column order from the ActuarialFrame
    tracked_column_order = actuarial_frame.get_column_order()

    # Reorder the result DataFrame to match the tracked column order
    if tracked_column_order and not result_df.is_empty():
        # Only reorder columns that exist in both the tracked order and the result
        available_columns = result_df.columns
        ordered_columns = [
            col for col in tracked_column_order if col in available_columns
        ]
        # Add remaining columns not in tracked order (safety check)
        remaining_columns = [
            col for col in available_columns if col not in ordered_columns
        ]
        final_column_order = ordered_columns + remaining_columns

        if final_column_order != available_columns:
            logger.debug(
                f"Reordering columns from {available_columns} to {final_column_order}"
            )
            result_df = result_df.select(final_column_order)

    end_time = time.time()
    total_time = end_time - start_time
    record_count = len(result_df) if not result_df.is_empty() else 0
    logger.success(
        f"{run_description} finished in {total_time:.2f}s "
        f"producing {record_count} result records."
    )

    metrics = RunMetrics(
        total_time_s=total_time,
        profile_info=profile_info,
        tracked_column_order=tracked_column_order,
    )
    return ModelRunResult(
        status="success",
        result=result_df,
        frame=result_frame,
        metrics=metrics,
        errors=errors or None,
        error_message=None,
    )


def run_model(config: ModelRunConfig) -> ModelRunResult:
    """Run actuarial model for all policies and return results."""
    logger.info(f"Starting full model run with config: {config.model_dump()}\n")

    # 1. Construct full paths
    model_path = config.directory / config.model_file
    model_points_path = config.directory / config.model_points_file

    logger.debug(
        f"Constructed model_path in runner: {model_path=}, type: {type(model_path)}",
    )

    # 2. Load model function
    logger.info("Loading model from {}", model_path)
    model_func = load_model_from_path(model_path, config.model_function_name)

    # 3. Read model points (lazy)
    logger.info("Reading model points data from {}", model_points_path)
    data_lazy = read_model_points(model_points_path)

    # Delegate execution to helper - let enhanced error handling work
    return _execute_model_run(config, data_lazy, model_func)


@runtime_checkable
class BatchDelivery(Protocol):
    """Where a batched run's results go, opened on the first batch's frame.

    A plain callable taking each batch's result is enough for a run that
    needs nothing until the end. A delivery that must decide something
    before anything is written -- a results file that reads its manifest off
    the model the first batch states -- is opened on that batch's frame
    before its values are handed over. ``main()`` is never handed the whole
    book of a run cut into batches.
    """

    def open(self, frame: ActuarialFrame) -> None:
        """Take the first batch's frame, before that batch's values are handed over."""

    def __call__(self, ran: ModelRunResult) -> None:
        """Take one batch's result, in book order."""

    def restart(self) -> None:
        """Forget every batch taken: the whole book follows, as one batch.

        A run cut into batches can find, after some were delivered, that the
        book has to run whole -- a read across rows refused in a later batch,
        a batch that states another model. What was delivered is not the
        book's, and nothing of it may reach the results.
        """

    def rehearse(self, rows: pl.DataFrame) -> None:
        """Do with a seed's rows what taking a batch costs, and keep nothing.

        A seed's values are not the book's, so they are never handed over;
        the auto sizer times this instead, so a batch is priced by what
        handing it on costs as well as by the model's run over it.
        """


class _TheBatchStatesAnotherModel(Exception):  # noqa: N818 -- a route, not a failure
    """Over two parts of the book, the model states two calculations.

    A figure ``main()`` takes from the rows it is handed -- a count, a total,
    a horizon sized to the oldest life -- is a figure of the batch, not the
    book, and lands in the calculation as a literal. The values a batch
    gives are then not the whole book's, whatever the plan reads.
    """

    def __init__(self, batch: str, other: str) -> None:
        """Name the two parts of the book the model was stated over."""
        super().__init__(f"{batch} and {other}")
        self.batch = batch
        self.other = other


def _policies(n: int) -> str:
    """Return ``n`` policies, counted in words a reader would write."""
    return f"{n:,} {'policy' if n == 1 else 'policies'}"


class _Sized(NamedTuple):
    """A batch size, and the budget and resident memory it was sized against.

    ``budget_bytes`` is None where no seed ran: a book small enough to run
    at the ceiling has nothing to hold its batches to.
    """

    size: int
    budget_bytes: int | None
    resident_bytes: int
    seeds: tuple["_Seed", ...] = ()
    seconds: float = 0.0

    def run_sizing(self, *, loading_seconds: float = 0.0) -> RunSizing | None:
        """Return what the trial batches took, or None where none ran."""
        if not self.seeds or self.budget_bytes is None:
            return None
        return RunSizing(
            seeds_seconds=self.seconds,
            budget_bytes=self.budget_bytes,
            seeds=self.seeds,
            loading_seconds=loading_seconds,
        )


def run_model_in_batches(
    config: ModelRunConfig,
    *,
    batch_size: int | Literal["auto"],
    deliver: Callable[[ModelRunResult], None] | BatchDelivery | None = None,
    seed_for: int | None = None,
) -> ModelRunResult:
    """Run a model over its book in batches of policies, with the whole book's values.

    The book is read once and its integer columns judged over every policy,
    so a batch keeps the type the whole book gives a column. Each batch runs
    the model as ``run_model`` would, in book order, and the values are
    joined in that order: the result is the whole book's, at any batch size.

    A model that reads across rows (a share of the book's total, say) is
    refused on a cut batch, because a batch would answer a different
    calculation. The whole book then runs as one batch, as ``run_model``
    runs it, and ``route`` says why. A book no larger than one batch runs
    exactly as ``run_model`` runs it.

    A forced size is the caller's, and runs as given. Where it cuts the book
    into batches of more than ``_FIRST_SEED`` policies, a seed of that many
    measures what a policy costs first, charged whole to its policies, and
    a size this machine's memory budget would not hold is warned of before
    the first batch: a batch too large is killed by the kernel, and a
    killed run cannot say why.

    Args:
        config: The model run to perform.
        batch_size: Policies per batch, or ``"auto"`` to size batches to
            this machine's memory and the model's time from measured seed
            batches.
        deliver: Where each batch's result goes, in book order, as the batch
            finishes -- a writer that puts the values in a file, say. The
            runner then keeps nothing of a batch once it is delivered, and
            the run's ``result`` is None: the values are wherever ``deliver``
            put them. A book that runs whole is delivered as one batch. A
            :class:`BatchDelivery` is opened on the first batch's frame.
            Without it, the values are joined in book order into ``result``.
        seed_for: A larger book the ``"auto"`` seeds are measured for: the
            sizer goes on seeding as it would for that many policies, up to
            half the policies it has, and sizes these policies' batches from
            every seed. ``gspio grade --book-size`` projects that book's time
            from them (ruled 2026-11-22). None seeds for the policies given.

    Returns:
        The run's result. ``frame`` is the first batch's (the whole book's
        where the book ran whole): the model it states is the model of every
        batch, which a results file checks batch by batch;
        ``metrics`` are the first batch's; ``cut`` says how an ``"auto"`` run
        cut the book, where it did.

    """
    start_time = time.time()
    began = time.perf_counter()
    model_path = config.directory / config.model_file
    model_func = load_model_from_path(model_path, config.model_function_name)
    book = with_integers_as_i64(
        read_model_points(config.directory / config.model_points_file).collect()
    )
    n_policies = book.height

    handed = _Handed()
    sizing: RunSizing | None = None
    values: list[pl.DataFrame] = []
    try:
        sized = (
            _auto_sizing(
                config,
                book,
                model_func,
                rehearse=deliver.rehearse
                if isinstance(deliver, BatchDelivery)
                else None,
                seed_for=seed_for,
            )
            if batch_size == "auto"
            else _Sized(batch_size, None, 0)
        )
        size = sized.size
        sizing = sized.run_sizing(
            loading_seconds=time.perf_counter() - began - sized.seconds
        )
        if size >= n_policies:
            return _delivered(run_model(config), deliver).model_copy(
                update={"sizing": sizing}
            )
        if batch_size != "auto":
            _warn_of_a_forced_size_too_large(config, book, model_func, size)
        frame, first, counts = _run_the_batches(
            config,
            book,
            model_func,
            size,
            batch_size=batch_size,
            deliver=deliver,
            handed=handed,
            values=values,
            held_to=sized,
        )
    except _ABatchFailed as failed:
        return failed.ran
    except Exception as raised:
        route = _why_the_book_ran_whole(raised, model_path, n_policies)
        if route is None:
            raise
        logger.info(route)
        values.clear()
        _start_over(deliver, handed)
        whole = _delivered(run_model(config), deliver)
        return whole.model_copy(update={"route": route, "sizing": sizing})

    cut = (
        f"Ran the {n_policies:,}-policy book in {len(counts):,} batches of up to "
        f"{max(counts):,} policies."
        if batch_size == "auto"
        else None
    )
    metrics = RunMetrics(
        total_time_s=time.time() - start_time,
        profile_info=None if first is None else first.profile_info,
        tracked_column_order=None if first is None else first.tracked_column_order,
    )
    return ModelRunResult(
        status="success",
        result=None if deliver is not None else pl.concat(values, rechunk=False),
        frame=frame,
        metrics=metrics,
        errors=None,
        error_message=None,
        cut=cut,
        sizing=sizing,
        # The size the run was given, as run_aggregated records its own; a
        # run that shrank its batches was given none of one size, so its
        # largest batch.
        batch_size=max(counts)
        if counts
        != [c for _, c in _the_batches(n_policies, size, firm=batch_size != "auto")]
        else max(size, *counts),
    )


class _Handed:
    """How many batches a run has handed to its delivery so far."""

    __slots__ = ("count",)

    def __init__(self) -> None:
        """Start at none."""
        self.count = 0


def _run_the_batches(  # noqa: PLR0913 -- the run's parts, passed through
    config: ModelRunConfig,
    book: pl.DataFrame,
    model_func: Callable[..., Any],
    size: int,
    *,
    batch_size: int | Literal["auto"],
    deliver: Callable[[ModelRunResult], None] | BatchDelivery | None,
    handed: _Handed,
    values: list[pl.DataFrame],
    held_to: _Sized | None = None,
) -> tuple[ActuarialFrame | None, RunMetrics | None, list[int]]:
    """Run the book a batch at a time, in book order, and hand each batch on.

    Every batch must state the model the first batch stated, and the first
    batch holds fewer policies than the second (:func:`_the_batches`),
    so the first two counts differ without stating the model over a trial
    of the book: a model
    whose calculation depends on how many rows it is handed raises
    :class:`_TheBatchStatesAnotherModel` at the second batch, one that takes
    a figure from the rows' values at the first batch whose values differ,
    and the book runs whole. A plain callable cannot be told to forget a batch, so the
    first batch reaches it only once the second has stated the same model.
    Where a batch holds one policy, the counts cannot differ, and the model
    is stated over two policies, uncollected, before the first batch.

    Where ``held_to`` carries the budget an ``auto`` size was measured
    against, each batch's peak is measured as a seed's is, over the memory
    resident before the seeds. The same model at the same size peaked 6.6 to
    9.0 GB from run to run, more than the margin holds, so a batch that goes
    over the budget shrinks every batch after it in proportion, back inside
    the margin: an overrun is one batch, and the run's values are the same.
    A size the user stated is the user's, and is held as stated.

    Returns:
        The first batch's frame, without its values, its metrics, and the
        count of policies in each batch, in the order they ran.

    Raises:
        _TheBatchStatesAnotherModel: Where a batch states another model.

    """
    n_policies = book.height
    spans = _the_batches(n_policies, size, firm=batch_size != "auto")
    stated, over = _stated_before_the_first_batch(
        config,
        book,
        model_func,
        size=size,
        first=spans[0][1],
        batch_size=batch_size,
    )
    forgets = deliver is None or isinstance(deliver, BatchDelivery)
    budget = None if held_to is None else held_to.budget_bytes
    resident = 0 if held_to is None else held_to.resident_bytes
    counts: list[int] = []
    kept_told = False
    # The first batch, held until the second states the same model.
    holding: list[ModelRunResult] = []
    # main() is handed batches and nothing else: a model that works
    # eagerly inside it -- a sweep that materializes every few periods --
    # would spend the whole book's memory on a plan over every policy.
    # The first batch's frame states the model for the manifest.
    frame: ActuarialFrame | None = None
    first: RunMetrics | None = None
    index = 0
    while index < len(spans):
        start, length = spans[index]
        index += 1
        number = index
        batch = book.slice(start, length)
        counts.append(length)
        carried = 0 if budget is None else _held_beside(resident)
        ran, peak = _one_batch(
            config,
            batch,
            model_func,
            batch_size=batch_size,
            first=size,
            n_policies=n_policies,
            described=f"Batch {number} of {len(spans)}",
            held_to=None if budget is None else (budget, resident),
        )
        if ran.status == "error" or ran.result is None:
            raise _ABatchFailed(ran)
        checking = time.perf_counter()
        stated, over = _the_same_model(
            stated, over, _the_model_stated(ran.frame), number, batch.height
        )
        handing = time.perf_counter()
        if first is None:
            first = ran.metrics
            frame = ran.frame
            if isinstance(deliver, BatchDelivery) and frame is not None:
                deliver.open(frame)
        hand_on = partial(
            _handed_on,
            ran,
            holding=holding,
            holds_the_first=number == 1 and size > 1 and not forgets,
            deliver=deliver,
            values=values,
            handed=handed,
            frame=frame,
        )
        if budget is None or peak is None:
            hand_on()
            del hand_on
        else:
            # The seeds were measured with handing their rows on, so a
            # batch is too: a grade's comparison can hold more than the run.
            _, handing_peak = _the_batch_s_peak(hand_on, resident)
            spans, kept_told = _the_rest_held_to(
                spans,
                done=index,
                n_policies=n_policies,
                peak=max(peak, handing_peak),
                carried=carried,
                budget=budget,
                number=number,
                kept_told=kept_told,
            )
            del hand_on
        # Nothing of the batch outlives its turn: its frame carries a
        # snapshot of its values, so a frame held is a batch held. The
        # first batch's frame stays to state the model, without them --
        # once a plain callable has been handed it.
        letting_go = time.perf_counter()
        if not holding:
            _without_its_values(frame)
        del ran
        collecting = time.perf_counter()
        _let_the_batch_go()
        logger.debug(
            "Batch {} of {}: then took {:.2f} s to digest the model it states, "
            "{:.2f} s to hand on results (the first batch's with the second's), "
            "{:.2f} s to clear the first batch's frame and {:.2f} s to collect "
            "this batch's frame and values",
            number,
            len(spans),
            handing - checking,
            letting_go - handing,
            collecting - letting_go,
            time.perf_counter() - collecting,
        )
    return frame, first, counts


def _one_batch(  # noqa: PLR0913 -- the batch and what it runs under
    config: ModelRunConfig,
    batch: pl.DataFrame,
    model_func: Callable[..., Any],
    *,
    batch_size: int | Literal["auto"],
    first: int,
    n_policies: int,
    described: str,
    held_to: tuple[int, int] | None,
) -> tuple[ModelRunResult, int | None]:
    """Run one batch of a cut book; return it, and its peak where held to a budget.

    ``held_to`` is the budget and the memory resident before the seeds.
    """
    outcome: dict[str, ModelRunResult] = {}

    def run_the_batch() -> None:
        with one_batch_of_several(
            runner="gspio run",
            n_policies=n_policies,
            batch_size=batch_size,
            first=first,
            batch=batch,
        ):
            outcome["ran"] = _execute_model_run(
                config,
                batch.lazy(),
                model_func,
                across_rows_raises=True,
                judged=True,
                described=described,
            )

    if held_to is None:
        run_the_batch()
        return outcome["ran"], None
    _, peak = _the_batch_s_peak(run_the_batch, held_to[1])
    return outcome["ran"], peak


def _handed_on(  # noqa: PLR0913 -- the batch and where it goes
    ran: ModelRunResult,
    *,
    holding: list[ModelRunResult],
    holds_the_first: bool,
    deliver: Callable[[ModelRunResult], None] | BatchDelivery | None,
    values: list[pl.DataFrame],
    handed: _Handed,
    frame: ActuarialFrame | None,
) -> None:
    """Hand a batch on, a held first batch before it.

    A plain callable is handed the first batch only once the second has
    stated the same model (:func:`_run_the_batches`), so the first waits in
    ``holding``. It leaves ``holding`` before the second is handed on, so no
    reference here keeps its values alive past its own hand-on.
    """
    if deliver is None:
        values.append(ran.result)  # type: ignore[arg-type]
        return
    if holds_the_first:
        holding.append(ran)
        return
    if holding:
        deliver(holding.pop())
        handed.count += 1
        _without_its_values(frame)
    deliver(ran)
    handed.count += 1


def _held_beside(resident: int) -> int:
    """Return the memory held over ``resident`` before a batch runs.

    What the run keeps from earlier batches -- every batch's values where it
    hands none on, or a results file that must see every batch to name a
    column's type -- and what the allocator kept.
    """
    return max(0, process_rss_bytes() - resident)


def _the_batch_s_peak[Done](
    work: Callable[[], Done], resident: int
) -> tuple[Done, int]:
    """Run ``work``; return what it returned and its peak over ``resident``.

    The peak is set against the budget the seeds were sized to, over the
    memory resident before them. It is read off the kernel's record of the
    process's peak without resetting it -- getrusage, and so /usr/bin/time,
    reads the same record, and reset before each batch it told only the
    last batch's peak. Where the record rose during the batch, the batch
    set it, and it is the batch's peak to the byte; where it did not, the
    batch peaked below what is already on it, and the samples say how far.
    """
    done: list[Done] = []
    before = process_rss_bytes()
    recorded = _high_water_bytes()
    sampled, _ = _measure_peak(
        lambda: done.append(work()), reset_high_water=lambda: False
    )
    peak = before + sampled
    now = _high_water_bytes()
    if recorded is not None and now is not None and now > recorded:
        peak = max(peak, now)
    return done[0], max(0, peak - resident)


def _the_rest_held_to(  # noqa: PLR0913 -- the batch, its peak and the budget
    spans: list[tuple[int, int]],
    *,
    done: int,
    n_policies: int,
    peak: int,
    carried: int,
    budget: int,
    number: int,
    kept_told: bool,
) -> tuple[list[tuple[int, int]], bool]:
    """Return the batches, the ones after ``done`` cut smaller where its peak was over.

    ``peak`` is over the memory resident before the seeds, ``carried`` the
    part of it held before the batch ran: what the run keeps of earlier
    batches, which no smaller batch frees. The batches after are sized to
    the room the budget leaves beside it, from the batch's own part, back
    inside the sizer's margin -- never grown, since a batch under the
    budget says nothing of the next draw's cost. Where what is held alone
    fills the margin, shrinking cannot help: that is said once, and the
    sizes stand. Returns the batches and whether that has been said.
    """
    if peak <= budget:
        return spans, kept_told
    margin = _memory.DEFAULTS.safety_margin
    mb = 2**20
    if carried * margin >= budget:
        if not kept_told:
            logger.warning(
                f"Batch {number} peaked at {peak / mb:,.0f} MB, over the "
                f"{budget / mb:,.0f} MB memory budget, {carried / mb:,.0f} MB of it "
                "held from earlier batches -- the values a run keeps when it hands "
                "none on, or a results file holding batches to name a column's "
                "type. Smaller batches cannot free it, so the batches keep their "
                "size."
            )
        return spans, True
    if done >= len(spans):
        logger.warning(
            f"Batch {number}, the last, peaked at {peak / mb:,.0f} MB, over the "
            f"{budget / mb:,.0f} MB memory budget."
        )
        return spans, kept_told
    start, length = spans[done - 1]
    own = max(1, peak - carried)
    smaller = max(1, math.floor(length * (budget - carried) / (own * margin)))
    if smaller >= length:
        return spans, kept_told
    after = start + length
    rest = [
        (after + offset, count)
        for offset, count in _the_batches(n_policies - after, smaller, firm=False)
    ]
    logger.warning(
        f"Batch {number} peaked at {peak / mb:,.0f} MB, over the "
        f"{budget / mb:,.0f} MB memory budget: the {n_policies - after:,} "
        f"policies after it run in batches of up to {smaller:,}."
    )
    return spans[:done] + rest, kept_told


def _the_same_model(
    stated: bytes | None, over: str, this: bytes | None, number: int, height: int
) -> tuple[bytes | None, str]:
    """Check batch ``number`` states the model stated so far; return the one to hold to.

    The first statement digested is the one every later batch is held to.

    Raises:
        _TheBatchStatesAnotherModel: Where the batch states another model.

    """
    if stated is not None and this is not None and this != stated:
        batch = f"batch {number} of the book ({_policies(height)})"
        raise _TheBatchStatesAnotherModel(batch, over)
    if stated is None and this is not None:
        return this, f"batch {number} ({_policies(height)})"
    return stated, over


def _stated_before_the_first_batch(  # noqa: PLR0913 -- the run's parts, passed through
    config: ModelRunConfig,
    book: pl.DataFrame,
    model_func: Callable[..., Any],
    *,
    size: int,
    first: int,
    batch_size: int | Literal["auto"],
) -> tuple[bytes | None, str]:
    """Return the model every batch must state, and what it was stated over.

    Where batches hold more than one policy, the first batch states it and
    nothing is stated before. Batches of one cannot differ in count, so the
    model is stated over the book's first two policies, uncollected.
    """
    if size > 1:
        return None, f"batch 1 ({_policies(first)})"
    stated = _the_model_over(config, book.head(2), model_func, batch_size)
    return stated, "the book's first two policies, stated before the first batch"


def _the_batches(
    n_policies: int, size: int, *, firm: bool = True
) -> list[tuple[int, int]]:
    """Return each batch's first row and count: the book spread evenly, up to ``size``.

    As few batches as ``size`` allows, their counts two policies apart at
    most, so no batch is a stray few policies left over at the end: at
    100,000 policies up to 5,000 a batch, a last batch of one policy gave
    three test models bits the whole book does not. The first batch holds
    fewer policies than the second, so a model that takes a figure from the
    count of its rows shows it by the second batch. Where the book divides
    exactly, the first batch gives the second one policy, and where that
    would put the second past ``size`` -- every batch holding the size
    exactly -- the book takes one batch more. 100,000 policies at up to
    25,000 a batch run as 19,999, 20,001 and three of 20,000, not as six
    of 16,667, each paying again whatever time the model takes on any batch.
    A batch of one policy cannot be cut shorter, so at ``size`` 1 every
    batch holds one.

    A size that is not ``firm`` -- one ``auto`` estimated -- takes no batch
    more where every batch would hold it exactly: the second may hold one
    more than ``size``. 10,000 policies at up to 5,000 a batch run as 4,999
    and 5,001, not in three batches.
    """
    if size >= n_policies:
        return [(0, n_policies)]
    if size <= 1:
        return [(start, 1) for start in range(n_policies)]
    k = -(-n_policies // size)
    if firm and n_policies == k * size:
        k += 1
    if n_policies % k == 0:
        each = n_policies // k
        counts = [each - 1, each + 1] + [each] * (k - 2)
        return list(zip(accumulate(counts, initial=0), counts, strict=False))
    fewer, more = divmod(n_policies, k)
    counts = [fewer] + [fewer + 1] * more + [fewer] * (k - more - 1)
    return list(zip(accumulate(counts, initial=0), counts, strict=False))


class _ABatchFailed(Exception):  # noqa: N818 -- carries the failed run out
    """A batch the model failed on, carried out of the batch loop as its result."""

    def __init__(self, ran: ModelRunResult) -> None:
        """Keep the failed run, to be returned as ``run_model`` would return it."""
        super().__init__(ran.error_message or "a batch failed")
        self.ran = ran


def _the_model_stated(frame: ActuarialFrame | None) -> bytes | None:
    """Return one digest of the calculations a frame states, or None for none.

    Every calculation's op-tree, in the order the model wrote them, with the
    column it defines, and every step that chose rows. A literal the model
    took from the rows it was handed is in the op-tree, so two batches whose
    calculations differ by one have different digests. Unlike the graph's
    fingerprint, nothing here names a column's type, so a type with no
    neutral name does not stop the comparison.
    """
    if frame is None:
        return None
    digest = hashlib.sha256()
    try:
        for record in frame._calculation_records():  # noqa: SLF001 -- the runner's own frame
            digest.update(record.column.encode())
            digest.update(canonical_bytes(record.node))
        for step in frame._selections:  # noqa: SLF001 -- the runner's own frame
            digest.update(selection_local(step.kind, step.node))
    except (TypeError, ValueError):
        # A node the byte grammar refuses: nothing to compare, and the run
        # is not failed for it.
        logger.debug("The model's calculations could not be digested; not compared.")
        return None
    return digest.digest()


def _the_model_over(
    config: ModelRunConfig,
    rows: pl.DataFrame,
    model_func: Callable[..., Any],
    batch_size: int | Literal["auto"],
) -> bytes | None:
    """State the model over ``rows`` without collecting it, and digest what it states.

    ``main()`` runs as it runs on a batch -- the same frame, the same guard --
    and nothing is collected: what it states is its calculation, which the
    plan holds before any value exists. A refused read across rows is
    raised, as a batch's would be; any other failure says nothing, and the
    first batch reports it as ``run_model`` would.
    """
    try:
        with (
            one_batch_of_several(
                runner="gspio run",
                n_policies=-1,
                batch_size=batch_size,
                first=rows.height,
                batch=rows,
            ),
            telling_the_policy_id_column(config.id_column_name),
        ):
            frame = _frame_over_the_book(rows.lazy(), mode=config.mode, judged=True)
            stated = dsl_run_model(model_func, frame)
    except Exception as raised:
        if _the_read_refused(raised) is not None:
            raise
        return None
    return _the_model_stated(stated)


def _why_the_book_ran_whole(
    raised: Exception, model_path: Path, n_policies: int
) -> str | None:
    """Return the line saying why a cut book ran whole, or None where it must not."""
    if isinstance(raised, _TheBatchStatesAnotherModel):
        return (
            f"The model states a different calculation over {raised.batch} than "
            f"over {raised.other}, so the {n_policies}-policy book ran as one "
            "batch: a figure main() takes from the rows it is handed -- a count, "
            "a total, the oldest life -- is a figure of the batch, not the book. "
            "To run it in "
            "batches, compute that figure before the run as a model-point "
            "column the model reads."
        )
    refused = _the_read_refused(raised)
    if refused is None:
        return None
    line = _the_model_line(raised, model_path) or "The model"
    read = refused.read or "a read across rows"
    return (
        f"{line} reads across rows ({read}), so the {n_policies}-policy "
        "book ran as one batch. To run it in batches, compute that figure "
        "before the run as a model-point column the model reads."
    )


def _start_over(
    deliver: Callable[[ModelRunResult], None] | BatchDelivery | None, handed: _Handed
) -> None:
    """Take back the batches a delivery was handed before the book had to run whole.

    Raises:
        RuntimeError: Where a plain callable was handed batches it cannot be
            told to forget: the whole book would follow them.

    """
    if isinstance(deliver, BatchDelivery):
        deliver.restart()
        return
    if handed.count:
        msg = (
            f"The book has to run whole after {handed.count} batch(es) were "
            "delivered, and a plain callable cannot forget them: deliver "
            "through a BatchDelivery, whose restart() does."
        )
        raise RuntimeError(msg)


def _without_its_values(frame: ActuarialFrame | None) -> None:
    """Let the frame a batched run keeps to state the model drop its values.

    A collected frame holds what its collect produced. Kept whole, the first
    batch's frame held that batch's values beside every later batch: about
    3 GB a batch on a test model at 2,358 policies a batch. Its log, plan and
    fingerprint stay, and they are all the manifest reads.
    """
    if frame is not None:
        frame._let_its_values_go()  # noqa: SLF001 -- the runner's own frame


def _delivered(
    ran: ModelRunResult, deliver: Callable[[ModelRunResult], None] | None
) -> ModelRunResult:
    """Hand a finished run to ``deliver``, if any, and return it without its values."""
    if deliver is None or ran.status == "error" or ran.result is None:
        return ran
    deliver(ran)
    return ran.model_copy(update={"result": None})


# The most policies an ``auto`` batch holds where a batch costs the run no
# time of its own. Small batches keep a run's peak far from the machine's
# limit at no cost in time: measured at 100,000 policies under a 16 GB cap,
# the level 4 tutorial ran in 22 s whole (7.0 GB) and in 22 s at 2,500 a batch
# (1.7 GB), and a test model in 12 s whole (16.0 GB, at the cap) and 11 s at
# 2,500 (3.6 GB), where the budget alone chose 75,532 a batch (10.0 GB, 27 s).
# A model whose every call costs time whatever its rows is held to it no
# longer: see ``_FIXED_TIME_SHARE``.
AUTO_BATCH_CEILING: int = 5_000


# The share of a batch's time that may be the time the model takes whatever
# its rows: reading its tables, compiling its rollforward. A test model ran
# 100,000 policies in 5.6 s whole and in 54.6 s in 21 batches of 5,000, about
# 2.5 s a batch, and across 126 test models the median took 3.6 times as long
# in batches as whole. Batches grow past the ceiling, as far as memory holds,
# until that time is at most this share of each.
_FIXED_TIME_SHARE: float = 0.1


# The seeds auto runs, in policies. A seed is a batch held in memory, so they
# start small and grow, by ``_SEED_GROWTH`` at a time, only to a size the
# budget holds as the last two seeds measured a policy: at 100,000 policies a
# 4,096-policy seed killed two test models that ran in batches of 440 and 722.
# The first two differ in size so the memory and time a model takes whatever
# its rows are told from what a policy adds: two test models hold about 4 GB
# in any batch, and charged to one seed of 100 that was 40 MB a policy, and
# batches of about 150 that ran past 90 minutes where the whole book took 20 s.
_SMALLEST_SEED: int = 25
_FIRST_SEED: int = 100
_SEED_GROWTH: int = 4
# The least a seed grows past the last. The last two seeds price a batch, and
# two almost the same size draw that line through a policy or two, which a
# peak's noise outweighs: seeds of 4,095 then 4,096 priced a policy at
# 57,520 KB against 165.5 KB from the seeds before, and a model the whole
# book ran in about 1 s ran 97 batches of 104 policies in 10.1 s. Seeds grow
# fourfold, so one less than twice the last is only ever the largest seed
# cut short, and the seeds before it price the batches.
_SEED_SPREAD: int = 2


def _auto_batch_size(
    config: ModelRunConfig,
    book: pl.DataFrame,
    model_func: Callable[..., Any],
    *,
    rehearse: Callable[[pl.DataFrame], None] | None = None,
) -> int:
    """Return the batch size this machine's memory holds, from measured seed batches.

    A seed measures what a batch costs; its values are discarded. It runs
    by the route the batches take -- ``_execute_model_run`` in the config's
    mode, so a debug run's seed is profiled as its batches are -- with the
    process's peak memory sampled and its time taken around it. It runs with
    the book's columns in force but not inside the guard a cut batch runs
    in, so a book the budget holds whole runs as ``run_model`` runs it and
    says nothing of a read across rows it never cut. A seed the model fails
    on sizes batches to the seed, so the first batch fails the same way and
    reports it as ``run_model`` reports a failure. A seed is timed over a
    batch's whole cycle: where the run hands its batches on, ``rehearse``
    does with the seed's rows what handing them on costs (:func:`_a_seed`).

    The first seeds are ``_SMALLEST_SEED`` and ``_FIRST_SEED`` policies. Each
    next seed is ``_SEED_GROWTH`` times the last, up to
    :func:`bounded_seed_size`, and runs only when the batch size the last two
    measured would hold it and it is at least ``_SEED_SPREAD`` times the
    last; the last two price a batch
    (:func:`_the_cost_of_a_batch`), and :func:`_a_batch_size_for` sizes the
    batches from them. Every seed is a pass of the model, and pays whatever
    time it takes on any batch -- 10.8 s a pass for one test model -- so
    where the last two peaks are exact and the budget would hold a seed at
    ``_SEED_GROWTH`` times what a policy was priced at
    (:func:`_the_size_with_room`), the next seed grows straight to that, and
    where it would hold the whole book so, and the batch sized is the whole
    book, no further seed runs: none could change the answer.

    The budget is read once, before the first seed: memory a seed leaves
    resident -- its values, pages the allocator keeps -- is not memory the
    batches lack. A seed's peak is taken over the memory resident before the
    first seed, so pages one seed kept and the next reused still count.

    Raises:
        IrreducibleCellError: If one policy's projection exceeds the budget,
            so no batch size fits.

    """
    return _auto_sizing(config, book, model_func, rehearse=rehearse).size


def _auto_sizing(
    config: ModelRunConfig,
    book: pl.DataFrame,
    model_func: Callable[..., Any],
    *,
    rehearse: Callable[[pl.DataFrame], None] | None = None,
    seed_for: int | None = None,
) -> _Sized:
    """Size the batches from measured seeds, and say what they were sized against.

    :func:`_auto_batch_size` is the size alone; the batched run takes the
    budget and the memory resident before the seeds too, to hold each batch
    to the budget as it runs, shrinking the batches after one that overran.
    ``seed_for``, a larger book, seeds as that book would be seeded, up to
    half the policies given, and sizes these policies' batches from every
    seed (ruled 2026-11-22).
    """
    started = time.perf_counter()
    n_policies = book.height
    seeding_for = max(n_policies, seed_for or 0)
    largest_seed = (
        bounded_seed_size(n_policies)
        if seeding_for == n_policies
        else min(bounded_seed_size(seeding_for), max(1, n_policies // 2))
    )
    if largest_seed >= n_policies:
        return _Sized(min(n_policies, AUTO_BATCH_CEILING), None, 0)
    budget = _auto_batch.memory_budget_bytes(_memory.DEFAULTS.target_memory_fraction)
    resident = process_rss_bytes()
    seeds: list[_Seed] = []
    first = min(_FIRST_SEED, largest_seed)
    for seed_size in sorted({min(_SMALLEST_SEED, first), first}):
        seed = _a_seed(config, book, model_func, seed_size, resident, rehearse=rehearse)
        if seed is None:
            return _Sized(
                seed_size, budget, resident, tuple(seeds), time.perf_counter() - started
            )
        seeds.append(seed)
    while True:
        held, size = _the_sizes_for(seeds, seeding_for, budget)
        room = _the_size_with_room(seeds, seeding_for, budget)
        if size >= seeding_for and room >= seeding_for:
            _say_how_it_sized(seeds, held, room, seeding_for, "the whole book")
            return _sized_from(
                seeds,
                n_policies,
                budget,
                resident,
                started,
                priced=(size, room) if seeding_for == n_policies else None,
            )
        next_seed = min(max(seeds[-1].policies * _SEED_GROWTH, room), largest_seed)
        if next_seed < _SEED_SPREAD * seeds[-1].policies or next_seed > held:
            said = "the whole book" if size >= seeding_for else f"batches of {size:,}"
            _say_how_it_sized(seeds, held, room, seeding_for, said)
            return _sized_from(
                seeds,
                n_policies,
                budget,
                resident,
                started,
                priced=(size, room) if seeding_for == n_policies else None,
            )
        _say_how_it_sized(
            seeds, held, room, seeding_for, f"next, a seed of {next_seed:,}"
        )
        seed = _a_seed(config, book, model_func, next_seed, resident, rehearse=rehearse)
        if seed is None:
            return _Sized(
                next_seed, budget, resident, tuple(seeds), time.perf_counter() - started
            )
        seeds.append(seed)


def _sized_from(  # noqa: PLR0913 -- the sizer's state, passed on
    seeds: Sequence["_Seed"],
    n_policies: int,
    budget: int,
    resident: int,
    started: float,
    *,
    priced: tuple[int, int] | None,
) -> _Sized:
    """Return the batch the seeds price for ``n_policies``, or the whole book.

    ``priced`` is the batch and the room the loop priced, where it seeded for
    these policies; seeded for a larger book, they are priced again for these.
    """
    if priced is None:
        priced = (
            _the_sizes_for(seeds, n_policies, budget)[1],
            _the_size_with_room(seeds, n_policies, budget),
        )
    size, room = priced
    whole = size >= n_policies and room >= n_policies
    return _Sized(
        n_policies if whole else size,
        budget,
        resident,
        tuple(seeds),
        time.perf_counter() - started,
    )


class _Seed(NamedTuple):
    """What a seed of ``policies`` took: its peak, its results, its time.

    ``exact`` where its peak is the kernel's record of it, not samples.
    """

    policies: int
    peak_bytes: int
    result_bytes: int
    seconds: float
    exact: bool = False


class _BatchCost(NamedTuple):
    """What a batch costs: a part whatever its rows, and a part a policy."""

    fixed_bytes: int
    per_policy: int
    result_per_policy: int
    fixed_seconds: float
    seconds_per_policy: float


def _say_how_it_sized(
    seeds: Sequence[_Seed], held: int, room: int, n_policies: int, then: str
) -> None:
    """Say at DEBUG what the last two seeds peaked at, which rule held, and what next.

    A model's pass count can turn on a few megabytes of one seed's peak, so
    the line gives the peaks themselves and the rule that each test met, not
    only the batch the sizer chose. A book small enough for one seed is
    priced by that seed alone, charged to its policies.
    """
    cost = _the_cost_of_a_batch(seeds)
    if len(seeds) < 2:  # noqa: PLR2004 -- a line needs two points
        logger.debug(
            "Sizing from one seed of {:,} policies, a peak of {:.1f} MB over the "
            "baseline: a policy costs {:.1f} KB; memory holds {:,}: {}",
            seeds[-1].policies,
            seeds[-1].peak_bytes / 2**20,
            cost.per_policy / 1024,
            held,
            then,
        )
        return
    small, large = seeds[-2], seeds[-1]
    exact = small.exact and large.exact
    trusted = (
        "trusted to the whole book"
        if _measured_exactly(seeds)
        else (
            f"trusted to {min(n_policies, _SEED_GROWTH * large.policies):,}, "
            + (
                "the peaks sampled"
                if not exact
                else "the rise no more than the extra policies' results"
                if small is seeds[0]
                else "the rise no more than half the extra policies' results"
            )
        )
    )
    logger.debug(
        "Sizing from seeds of {:,} and {:,} policies, {} peaks of {:.1f} and "
        "{:.1f} MB over the baseline, results {:.1f} KB a policy: a policy costs "
        "{:.1f} KB and the run {:.1f} MB whatever its rows; the line is {}; "
        "memory holds {:,}, and {:,} at {} times a policy's price: {}",
        small.policies,
        large.policies,
        "exact" if exact else "sampled",
        small.peak_bytes / 2**20,
        large.peak_bytes / 2**20,
        cost.result_per_policy / 1024,
        cost.per_policy / 1024,
        cost.fixed_bytes / 2**20,
        trusted,
        held,
        room,
        _SEED_GROWTH,
        then,
    )


def _the_cost_of_a_batch(seeds: Sequence[_Seed]) -> _BatchCost:
    """Price a batch from the last two seeds: a line through their two sizes.

    What the larger seed took beyond the smaller is what its extra policies
    took; the rest of the larger seed's is what the model takes whatever
    its rows. A policy is priced no lower than its results, which the larger
    seed's frame holds: a seed that peaked lower than a smaller one is
    noise, not a free policy. One seed alone is charged to its policies.
    """
    large = seeds[-1]
    result_per_policy = max(1, large.result_bytes // large.policies)
    if len(seeds) < 2 or seeds[-2].policies >= large.policies:  # noqa: PLR2004 -- a line needs two points
        return _BatchCost(
            fixed_bytes=0,
            per_policy=max(result_per_policy, large.peak_bytes // large.policies),
            result_per_policy=result_per_policy,
            fixed_seconds=0.0,
            seconds_per_policy=large.seconds / large.policies,
        )
    small = seeds[-2]
    more = large.policies - small.policies
    per_policy = max(result_per_policy, (large.peak_bytes - small.peak_bytes) // more)
    seconds_per_policy = max(0.0, (large.seconds - small.seconds) / more)
    return _BatchCost(
        fixed_bytes=min(
            small.peak_bytes, max(0, large.peak_bytes - per_policy * large.policies)
        ),
        per_policy=per_policy,
        result_per_policy=result_per_policy,
        fixed_seconds=max(0.0, small.seconds - seconds_per_policy * small.policies),
        seconds_per_policy=seconds_per_policy,
    )


def _a_batch_size_for(seeds: Sequence[_Seed], n_policies: int, budget: int) -> int:
    """Return the batch size the seeds price: what memory holds, and time asks."""
    return _the_sizes_for(seeds, n_policies, budget)[1]


def _the_sizes_for(
    seeds: Sequence[_Seed], n_policies: int, budget: int
) -> tuple[int, int]:
    """Return what memory holds, and the batch to run: that or less, as time asks."""
    cost = _the_cost_of_a_batch(seeds)
    held = _the_size_memory_holds(cost, n_policies, budget)
    trusted = (
        n_policies
        if _measured_exactly(seeds)
        else min(n_policies, _SEED_GROWTH * seeds[-1].policies)
    )
    return held, min(held, _the_size_time_asks(cost, trusted))


def _measured_exactly(seeds: Sequence[_Seed]) -> bool:
    """Say whether the two seeds that price a batch draw a line to trust past them.

    Both peaks must be exact, and the larger must rise past the smaller by
    what its extra policies' results take: a line that rises less does not
    see its policies. Where the smaller seed is the first -- the model's
    first call of ``main()`` in the process, which does once what no later
    call does -- the whole of the results: a first call that peaked 30 MB
    high leaves a line that rises no more than the results tell, and a
    policy priced at its results alone, four times which was room for a
    whole book that needed 6 GB of 5. Past it, half: memory the first call
    had not given back is a floor under the next seeds' peaks too, and can
    hold a later line flat, but a model whose memory is mostly its results
    rises about as much as they take -- 122, 121 and 126 MB from 100
    policies to 1,000 against 126 MB, in three runs of one model -- and on
    the whole of them was run as two batches where memory held the book.
    """
    if len(seeds) < 2:  # noqa: PLR2004 -- a line needs two points
        return False
    small, large = seeds[-2], seeds[-1]
    more = large.policies - small.policies
    if not (small.exact and large.exact and more > 0):
        return False
    results = max(1, large.result_bytes // large.policies) * more
    rise = large.peak_bytes - small.peak_bytes
    if small is seeds[0]:
        return rise > results
    return 2 * rise > results


def _the_size_with_room(seeds: Sequence[_Seed], n_policies: int, budget: int) -> int:
    """Return the batch the budget holds at ``_SEED_GROWTH`` times a policy's price.

    A line through two exact peaks is off only as far as a model's memory
    is not a straight line in its policies; a batch the budget would hold
    were each policy four times dearer is one no seed is needed to check.
    0 where the peaks were sampled: a missed spike can put the line out by
    more than that.
    """
    if not _measured_exactly(seeds):
        return 0
    cost = _the_cost_of_a_batch(seeds)
    dearer = cost._replace(per_policy=cost.per_policy * _SEED_GROWTH)
    return _the_size_memory_holds(dearer, n_policies, budget)


def _the_size_memory_holds(cost: _BatchCost, n_policies: int, budget: int) -> int:
    """Return the largest batch the budget holds beside the writer and the fixed part.

    What the results writer holds in flight -- about a row group a Polars
    thread, and four more (see :class:`~gaspatchio.engines.protocol._Stream`)
    -- and what the model holds whatever its rows come off the budget
    before a policy is sized against it. The model's part comes off with
    the margin a policy carries: it is read from sampled peaks, which can
    miss the top of a spike, as a policy's cost is.
    """
    fixed = math.ceil(cost.fixed_bytes * _memory.DEFAULTS.safety_margin)
    writer = _reserved_for_the_writer(cost, n_policies, budget)
    size = size_to_budget(
        cost.per_policy,
        n_policies,
        reserved_bytes=writer + fixed,
        budget_bytes=budget,
    )
    logger.debug(
        f"A batch of {size:,} policies is predicted to peak at "
        f"{_the_peak_predicted(cost, size, writer_bytes=writer) / 2**20:,.0f} MB "
        f"over the resident memory -- {cost.fixed_bytes / 2**20:,.0f} MB whatever "
        f"its rows, {writer / 2**20:,.0f} MB for the writer and "
        f"{cost.per_policy / 2**10:,.1f} KB a policy -- of a "
        f"{budget / 2**20:,.0f} MB budget."
    )
    return size


def _the_peak_predicted(cost: _BatchCost, size: int, *, writer_bytes: int) -> int:
    """Return the peak a batch of ``size`` is predicted to reach over resident memory.

    The part the model holds whatever its rows, the writer's rows in flight,
    and each policy's part: the whole of it, with no margin.
    """
    return cost.fixed_bytes + writer_bytes + size * cost.per_policy


def _the_size_time_asks(cost: _BatchCost, trusted: int) -> int:
    """Return the batch at which a batch's fixed time is a small share of it.

    ``AUTO_BATCH_CEILING`` where a batch takes no time of its own; where it
    does, the batch at which that time is ``_FIXED_TIME_SHARE`` of it, but
    never more than ``trusted``. A batch larger than any seed is priced by
    a line drawn through smaller ones, and a sampled peak that missed the
    top of a spike puts the line too low by a margin every further policy
    multiplies: past the ceiling, a run on sampled peaks trusts the line as
    far as the seeds' own growth does (``_SEED_GROWTH`` times the largest
    seed), and a run on exact peaks to the whole book.
    """
    if cost.fixed_seconds <= 0:
        return AUTO_BATCH_CEILING
    if cost.seconds_per_policy <= 0:
        return max(AUTO_BATCH_CEILING, trusted)
    asked = math.ceil(
        cost.fixed_seconds
        * (1 - _FIXED_TIME_SHARE)
        / (_FIXED_TIME_SHARE * cost.seconds_per_policy)
    )
    logger.debug(
        "A batch takes {:.2f} s whatever its rows and {:.3g} s a policy, so "
        "batches of {:,} keep that time to {:.0%} of each.",
        cost.fixed_seconds,
        cost.seconds_per_policy,
        asked,
        _FIXED_TIME_SHARE,
    )
    return max(AUTO_BATCH_CEILING, min(trusted, asked))


def _a_spread_of(book: pl.DataFrame, k: int) -> pl.DataFrame:
    """Return ``k`` policies taken at even steps through the book, first to last.

    A book sorted by issue date or policy number holds one kind of life at
    its head -- the oldest, the shortest projections -- so a seed of its
    first policies measures them, not the book.
    """
    return book.gather_every(max(1, book.height // k)).head(k)


def _reserved_for_the_writer(cost: _BatchCost, n_policies: int, budget: int) -> int:
    """Return what the results writer may hold in flight, at most what it can hold.

    Its row groups in flight (:func:`_the_writer_s_rows_in_flight`), but no
    more than the whole book's results and no more than half the budget: a
    16-thread laptop reserved 1.3 GB for results of a few kilobytes, and the
    reservation alone refused every run with less than that to spare.
    """
    return min(
        _the_writer_s_rows_in_flight(),
        cost.result_per_policy * n_policies,
        budget // 2,
    )


def _a_seed(  # noqa: PLR0913 -- the seed's parts, and its rehearsal
    config: ModelRunConfig,
    book: pl.DataFrame,
    model_func: Callable[..., Any],
    seed_size: int,
    resident: int,
    *,
    rehearse: Callable[[pl.DataFrame], None] | None = None,
) -> _Seed | None:
    """Run a seed spread across the book and return what it took.

    Its peak is over ``resident``, the memory held before any seed ran, or
    its frame's size if that is larger; its results are its frame's size.
    Its time is a batch's whole cycle: the model's run over it, then what
    follows each batch -- digesting the model it states, ``rehearse`` over
    its rows where the run hands its batches on, and collecting what it
    left. A test model's seeds timed the run alone at 0.4 s a batch whatever
    its rows, while each of its batches then took 2.4 s more to hand its
    results on, and the time rule never saw it. The rehearsal is
    measured with the peak too, so what a delivery holds while it compares or
    writes a batch -- a grade's comparison can hold many times the batch's
    output -- is what the batches are sized against. ``None`` if the model
    fails on it.
    """
    seed = _a_spread_of(book, seed_size)
    measured: dict[str, ModelRunResult] = {}

    def run_the_seed() -> None:
        with the_run_s_book(seed.columns):
            ran = _execute_model_run(
                config,
                seed.lazy(),
                model_func,
                judged=True,
                described=f"Seed of {seed_size} policies",
            )
        measured["ran"] = ran
        if rehearse is not None and ran.status != "error" and ran.result is not None:
            _rehearsed(rehearse, ran.result)

    before = process_rss_bytes()
    started = time.perf_counter()
    try:
        peak, exact = _measure_peak(run_the_seed)
        ran = measured.pop("ran")
    except MemoryError:
        # Running out of memory is what the sizer is there to see.
        raise
    except Exception:  # noqa: BLE001 -- the first batch reports it as run_model does
        return None
    if ran.status == "error" or ran.result is None:
        return None
    frame_bytes = int(ran.result.estimated_size())
    _the_model_stated(ran.frame)
    del ran
    _let_the_batch_go()
    seconds = time.perf_counter() - started
    return _Seed(
        policies=seed_size,
        peak_bytes=max(peak, peak + before - resident, frame_bytes),
        result_bytes=frame_bytes,
        seconds=seconds,
        exact=exact,
    )


def _rehearsed(rehearse: Callable[[pl.DataFrame], None], rows: pl.DataFrame) -> None:
    """Rehearse handing ``rows`` on; a failure other than memory is not the run's.

    The batch that hands these values on for real meets the same failure and
    reports it in its own words; the seed is timed and measured up to it.
    """
    try:
        rehearse(rows)
    except MemoryError:
        raise
    except Exception as refused:  # noqa: BLE001 -- a measurement never stops a run
        logger.debug(f"A seed's rehearsal raised, timed up to it: {refused}")


def _warn_of_a_forced_size_too_large(
    config: ModelRunConfig,
    book: pl.DataFrame,
    model_func: Callable[..., Any],
    size: int,
) -> None:
    """Warn before the first batch of a forced size the memory budget cannot hold.

    A seed of ``_FIRST_SEED`` policies measures what a policy costs, its
    whole peak charged to its policies, and a batch of ``size`` is estimated
    at that cost with the results writer's rows in flight beside it. Over
    the budget auto sizes against, one line says so; the run goes ahead
    either way, because the size is the caller's. One seed charged whole
    can only overstate a batch -- a model's fixed memory is counted again
    for every policy -- so the line may warn of a batch that fits, never
    stay silent before one the kernel kills: two seeds 75 policies apart
    would price a policy from a difference one missed sample wipes out. A
    size no larger than the seed is not measured: the seed would be the
    first batch run twice. A seed the model fails on says nothing; the
    first batch reports the failure.
    """
    if size <= _FIRST_SEED:
        return
    budget = _auto_batch.memory_budget_bytes(_memory.DEFAULTS.target_memory_fraction)
    resident = process_rss_bytes()
    seed = _a_seed(config, book, model_func, _FIRST_SEED, resident)
    if seed is None:
        return
    cost = _the_cost_of_a_batch([seed])
    needed = (
        cost.fixed_bytes
        + cost.per_policy * size
        + _reserved_for_the_writer(cost, book.height, budget)
    )
    if needed <= budget:
        return
    logger.warning(
        f"{size:,} policies a batch is estimated to need about "
        f"{needed / 1e9:.1f} GB, more than the {budget / 1e9:.1f} GB this "
        "machine's memory budgets for a batch, so the run may be killed before "
        "it finishes, and a killed run cannot say why. `--batch-size auto` "
        "sizes batches to what fits."
    )


def _let_the_batch_go() -> None:
    """Free a finished batch now, rather than when Python next looks for cycles.

    A model's frame sits in reference cycles -- its accessors and columns
    point back at it -- so only the cycle collector frees it, with the values
    it holds. That collector runs on a count of Python objects allocated, and
    a batch's memory is in Polars buffers, which it does not count: left to
    itself it let a test model's batches pile up a few at a time, to 15 GB
    over 40 batches of 2,500 policies. One full collection a batch costs
    milliseconds against a batch's seconds.
    """
    gc.collect()


def _the_writer_s_rows_in_flight() -> int:
    """Return the bytes Polars' writer holds while a results file is written.

    Up to its thread count plus four row groups being encoded or written,
    each a block of rows (see :class:`~gaspatchio.engines.protocol._Stream`).
    """
    return (pl.thread_pool_size() + 4) * _BLOCK_BYTES


class PolicyNotFoundError(ValueError):
    """The one policy a single-policy run was asked for cannot be found.

    Raised before the model runs -- no identifier column, a column the book
    does not carry, an id the column does not hold -- so a command can say
    so as a refusal of its command line rather than as a model that raised.
    """


def _cast_policy_id(policy_id: str, col_dtype: pl.DataType) -> int | str:
    """Cast policy ID string to match the column dtype.

    Args:
        policy_id: The policy ID as a string from CLI
        col_dtype: The Polars dtype of the policy ID column

    Returns:
        The policy ID cast to the appropriate type (int or str)

    Raises:
        PolicyNotFoundError: If policy_id cannot be converted to the required type

    """
    int_types = (
        pl.Int8,
        pl.Int16,
        pl.Int32,
        pl.Int64,
        pl.UInt8,
        pl.UInt16,
        pl.UInt32,
        pl.UInt64,
    )
    if col_dtype in int_types:
        try:
            return int(policy_id)
        except ValueError as e:
            err_msg = (
                f"Policy ID '{policy_id}' cannot be converted to integer "
                f"to match column dtype {col_dtype}"
            )
            raise PolicyNotFoundError(err_msg) from e
    # For string/categorical/other types, keep as string
    return policy_id


# Common names for the policy-identifier column, tried in order when the caller
# does not name one explicitly. Matched case-insensitively against the data.
_ID_COLUMN_CANDIDATES = (
    "policy_id",
    "policy_number",
    "policy number",
    "policyid",
    "pol_id",
    "point_id",
    "id",
)


def _resolve_id_column(available: list[str], requested: str | None) -> str:
    """Resolve the policy-ID column, honouring an explicit name or auto-detecting.

    An explicit ``requested`` name must exist in the model points (matched
    case-insensitively); otherwise the refusal lists the available columns.
    When ``requested`` is ``None``, the first common id-column name present in the
    data is used (``policy_id``, ``policy_number``, ...). Only those names are
    read as an identity: a book keyed by some other column -- a workbook's
    ``scenario`` label, a ``variant_id`` -- is refused with the names looked
    for, the columns present and the flag, rather than having one of its
    columns guessed at.

    Args:
        available: Column names present in the model points.
        requested: The column the caller asked for, or None to auto-detect.

    Returns:
        The resolved column name, as it appears in the data.

    Raises:
        PolicyNotFoundError: If the requested column is absent, or none can be
            detected.

    """
    by_lower = {c.lower(): c for c in available}
    if requested is not None:
        if requested in available:
            return requested
        if requested.lower() in by_lower:
            return by_lower[requested.lower()]
        msg = (
            f"Policy ID column '{requested}' not found in the model points. "
            f"Available columns: {available}"
        )
        raise PolicyNotFoundError(msg)
    for candidate in _ID_COLUMN_CANDIDATES:
        if candidate in by_lower:
            return by_lower[candidate]
    msg = (
        "Could not auto-detect a policy ID column from the model points "
        f"(looked for {list(_ID_COLUMN_CANDIDATES)}). "
        f"Available columns: {available}. "
        "Only those names are read as a policy identifier, so a book keyed by "
        "another column -- a scenario or variant label -- needs it named: "
        "--policy-id-column <column>."
    )
    raise PolicyNotFoundError(msg)


def run_single_policy(config: ModelRunConfig, policy_id: str) -> ModelRunResult:
    """Run actuarial model for a single policy and return results."""
    logger.debug(
        f"Starting single policy run for ID: {policy_id} "
        f"with config: {config.model_dump()}\n"
    )

    # 1. Construct full paths
    model_path = config.directory / config.model_file
    model_points_path = config.directory / config.model_points_file

    logger.debug(
        f"Constructed model_path in runner: {model_path=}, type: {type(model_path)}",
    )

    # 2. Load model function
    logger.info("Loading model from {}", model_path)
    model_func = load_model_from_path(model_path, config.model_function_name)

    # 3. Read model points (lazy)
    logger.info("Reading model points data from {}", model_points_path)
    data_lazy = read_model_points(model_points_path)

    # 4. Resolve the policy-ID column (honour an explicit name, else auto-detect)
    schema = data_lazy.collect_schema()
    id_column = _resolve_id_column(list(schema.names()), config.id_column_name)

    # Cast the requested policy_id to match the column dtype
    col_dtype = schema[id_column]
    policy_id_typed = _cast_policy_id(policy_id, col_dtype)
    logger.debug(
        "Filtering for single policy with ID: {} (cast to {} from dtype {}) "
        "in column '{}'",
        policy_id_typed,
        type(policy_id_typed).__name__,
        col_dtype,
        id_column,
    )

    # Check if policy exists before filtering (on the full dataset)
    existing_ids = (
        data_lazy.select(id_column).unique().lazy().collect().get_column(id_column)
    )
    if policy_id_typed not in existing_ids:
        err_msg = (
            f"Policy ID '{policy_id}' not found in column '{id_column}'. "
            f"Available IDs preview: {existing_ids[:10].to_list()}"
        )
        raise PolicyNotFoundError(err_msg)

    filtered_data_lazy = data_lazy.filter(
        pl.col(id_column) == policy_id_typed,
    )
    book_rows = int(data_lazy.select(pl.len()).collect().item())

    # The policy runs alone, inside the guard a batch runner opens: a read
    # across rows answers from the rows in the frame, and here that is one
    # row of the book (spec section 13.2). A model that makes no such read runs as
    # it always did, over one row; a model that does is refused at the line
    # that reads, and the whole book runs instead, the policy selected from
    # it, so the number shown is the run's.
    alone = filtered_data_lazy.collect()
    try:
        with frame_is_not_the_book(
            on_a_scenario_axis=False,
            cut=(
                f"gspio run --policies runs policy {policy_id} alone, one row of "
                f"the {book_rows}-policy book"
            ),
            batch=alone,
        ):
            # The row's own values, so the frame the model is handed is the
            # batch the guard judges a rebuilt frame against.
            return _execute_model_run(
                config,
                alone.lazy(),
                model_func,
                policy_id=policy_id,
                across_rows_raises=True,
            )
    except Exception as raised:
        refused = _the_read_refused(raised)
        if refused is None:
            raise
        where = _the_model_line(raised, model_path)

    return _run_the_book_and_select(
        config,
        data_lazy,
        model_func,
        _Selection(
            id_column=id_column,
            policy_id=policy_id,
            typed=policy_id_typed,
            book_rows=book_rows,
            read=refused.read or "a read across rows",
            line=where,
        ),
    )


class _Selection(BaseModel):
    """The policy a single-policy run selects from the book, and why it ran the book."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    id_column: str
    policy_id: str
    typed: int | str
    book_rows: int
    read: str
    line: str | None


def _run_the_book_and_select(
    config: ModelRunConfig,
    data_lazy: pl.LazyFrame,
    model_func: Callable[..., Any],
    selection: _Selection,
) -> ModelRunResult:
    """Run the whole book and hand back the selected policy's rows, saying so.

    The second leg of a single-policy run: the model read across rows, so
    one row alone would answer a different calculation. The book runs as
    ``gspio run`` runs it, and the policy's rows are selected from what it
    produced. The frame handed back is the book's, so a results file states
    the book that ran. A policy the model's own selection drops from the
    book is refused by name: there is no value of it to show.
    """
    at = "" if selection.line is None else f"{selection.line} "
    route = (
        f"{at}reads across rows ({selection.read}), so this ran the "
        f"{selection.book_rows}-policy book and selected policy "
        f"{selection.policy_id}"
    )
    logger.info(route)
    whole = _execute_model_run(config, data_lazy, model_func)
    if whole.status == "error" or whole.result is None:
        return whole
    values = whole.result
    if selection.id_column not in values.columns:
        message = (
            f"Policy {selection.policy_id} cannot be shown: {route}, but the "
            f"results do not carry {selection.id_column!r}, so the "
            "policy cannot be found among them. Keep the policy id column on "
            "the frame the model returns, or run gspio run."
        )
        return _refused_selection(message, whole)
    chosen = values.filter(pl.col(selection.id_column) == selection.typed)
    if chosen.is_empty():
        message = (
            f"Policy {selection.policy_id} is not valued by this model. "
            f"{selection.line or 'The model'} reads across rows "
            f"({selection.read}), so the {selection.book_rows}-policy book "
            "ran, and the model's own selection drops policy "
            f"{selection.policy_id} from it: there is no value of it to show. "
            "gspio run shows the policies the model values."
        )
        return _refused_selection(message, whole)
    return whole.model_copy(update={"result": chosen, "route": route})


def _refused_selection(message: str, whole: ModelRunResult) -> ModelRunResult:
    """Return a run of the book whose selected policy cannot be shown, as an error."""
    return ModelRunResult(
        status="error",
        result=None,
        metrics=whole.metrics,
        errors=[message],
        error_message=message,
    )


def _the_read_refused(raised: BaseException) -> ReadAcrossRowsError | None:
    """Return the refusal of a read across rows behind ``raised``, if one is.

    A column assignment re-raises a refusal under a message naming the
    column, keeping the original as its cause, so the chain is walked.
    """
    seen: set[int] = set()
    found: ReadAcrossRowsError | None = None
    current: BaseException | None = raised
    while current is not None and id(current) not in seen:
        if isinstance(current, ReadAcrossRowsError):
            # The re-raised copy carries the message; the original, further
            # down, carries the read it names.
            found = current if found is None or current.read is not None else found
            if current.read is not None:
                return current
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return found


def _the_model_line(raised: BaseException, model_path: Path) -> str | None:
    """Return ``file:line`` of the model line a refusal was raised from, if found.

    The innermost frame in the model file itself, else the innermost frame
    outside this library and Polars -- a helper beside the model.
    """
    library = Path(__file__).resolve().parent
    target = model_path.resolve()
    beside: str | None = None
    for frame in reversed(traceback.extract_tb(raised.__traceback__)):
        place = Path(frame.filename).resolve()
        if place == target:
            return f"{model_path.name}:{frame.lineno}"
        if beside is None and not (
            place.is_relative_to(library) or "polars" in place.parts
        ):
            beside = f"{place.name}:{frame.lineno}"
    return beside
