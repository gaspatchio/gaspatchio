# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""The auto-probe must size from the transient PEAK working set of a batch.

Measuring ``rss_after - rss_before`` undercounts: Polars frees its
materialisation temporaries before ``rss_after`` is read, so a naive delta
misses the spike that actually risks OOM. ``_measure_peak_delta`` samples RSS
during the call and reports peak-over-baseline.
"""

from __future__ import annotations

import os
import time

import pytest

from gaspatchio.scenarios._batch import _measure_peak_delta


def test_measure_peak_delta_captures_transient_peak() -> None:
    """A spike that is gone by the time the call returns is still captured."""
    state = {"busy": False}

    def reader() -> int:
        return 900 if state["busy"] else 100

    def work() -> None:
        state["busy"] = True  # RSS spikes during the work...
        time.sleep(0.03)
        state["busy"] = False  # ...and is released before returning.

    delta = _measure_peak_delta(
        work, rss_reader=reader, interval=0.002, reset_high_water=lambda: False
    )
    # Naive (after - before) would be 100 - 100 = 0; peak-aware sees 900 - 100.
    assert delta == 800


def test_measure_peak_delta_flat_when_no_growth() -> None:
    """No allocation -> zero peak delta."""

    def reader() -> int:
        return 500

    delta = _measure_peak_delta(
        lambda: None, rss_reader=reader, interval=0.002, reset_high_water=lambda: False
    )
    assert delta == 0


def test_the_kernel_s_high_water_mark_catches_a_spike_between_samples() -> None:
    # A seed's peak sampled every 5 ms can miss the top of a spike, and a
    # line drawn through a missed peak understates every further policy.
    # Where the kernel keeps the process's peak, the peak is that.
    from gaspatchio.scenarios._batch import _measure_peak

    marks = {"high": 100}

    def work() -> None:
        marks["high"] = 900  # the spike, freed before any sample saw it

    peak = _measure_peak(
        work,
        rss_reader=lambda: 100,
        interval=10.0,
        reset_high_water=lambda: True,
        read_high_water=lambda: marks["high"],
    )

    assert peak == (800, True)


def test_a_peak_with_no_high_water_mark_says_it_was_sampled() -> None:
    from gaspatchio.scenarios._batch import _measure_peak

    peak = _measure_peak(
        lambda: None,
        rss_reader=lambda: 500,
        interval=0.002,
        reset_high_water=lambda: False,
        read_high_water=lambda: 10**12,
    )

    assert peak == (0, False)


@pytest.mark.skipif(
    not os.access("/proc/self/clear_refs", os.W_OK),
    reason="the kernel keeps no peak here, or will not reset it",
)
def test_a_freed_spike_is_measured_whole_on_linux() -> None:
    import numpy as np

    from gaspatchio.scenarios._batch import _measure_peak

    def work() -> None:
        spike = np.ones(200 * 2**20 // 8)
        spike[:] = 2.0
        del spike

    peak, exact = _measure_peak(work, interval=10.0)

    assert exact
    # The peak is measured over the baseline, and pages already resident
    # before the spike can be reused by it, so a whole 200 MiB spike can read
    # a little short (CI once read 49 KB under 195 MiB). 180 MiB still tells a
    # spike measured whole from one the sampler missed, which reads near 0.
    assert peak >= 180 * 2**20
