# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Where a column's values sit in memory, read through Arrow's C stream.

Polars states no buffer address of its own. It does export every column through
the Arrow C stream interface, a published binary contract whose structures carry
the addresses, so this reads them there. Nothing is copied into Python and
pyarrow is not loaded.
"""

from __future__ import annotations

import ctypes
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    import polars as pl

_STREAM_CAPSULE = b"arrow_array_stream"

# A fixed-width column is exported as its validity bitmap, then its values.
_FIXED_WIDTH_BUFFERS = 2


class _ArrowArray(ctypes.Structure):
    """``struct ArrowArray``, as the Arrow C data interface lays it out."""

    length: int
    null_count: int
    offset: int
    n_buffers: int
    n_children: int
    buffers: Any
    children: int | None
    dictionary: int | None
    release: Any
    private_data: int | None


_ArrowArray._fields_ = [
    ("length", ctypes.c_int64),
    ("null_count", ctypes.c_int64),
    ("offset", ctypes.c_int64),
    ("n_buffers", ctypes.c_int64),
    ("n_children", ctypes.c_int64),
    ("buffers", ctypes.POINTER(ctypes.c_void_p)),
    ("children", ctypes.c_void_p),
    ("dictionary", ctypes.c_void_p),
    ("release", ctypes.CFUNCTYPE(None, ctypes.POINTER(_ArrowArray))),
    ("private_data", ctypes.c_void_p),
]


class _ArrowArrayStream(ctypes.Structure):
    """``struct ArrowArrayStream``, as the Arrow C stream interface lays it out."""

    get_schema: int | None
    get_next: Any
    get_last_error: int | None
    release: int | None
    private_data: int | None


_ArrowArrayStream._fields_ = [
    ("get_schema", ctypes.c_void_p),
    (
        "get_next",
        ctypes.CFUNCTYPE(
            ctypes.c_int,
            ctypes.POINTER(_ArrowArrayStream),
            ctypes.POINTER(_ArrowArray),
        ),
    ),
    ("get_last_error", ctypes.c_void_p),
    ("release", ctypes.c_void_p),
    ("private_data", ctypes.c_void_p),
]

_capsule_pointer = ctypes.PYFUNCTYPE(
    ctypes.c_void_p, ctypes.py_object, ctypes.c_char_p
)(("PyCapsule_GetPointer", ctypes.pythonapi))


class ValuesMemory(NamedTuple):
    """The memory one chunk of a fixed-width column occupies.

    Attributes:
        values: The address of the values buffer.
        validity: The address of the validity bitmap, or None without one.
        offset: How many values into both buffers the chunk begins.
        length: How many values the chunk holds.
    """

    values: int | None
    validity: int | None
    offset: int
    length: int

    def values_only(self) -> tuple[int | None, int]:
        """Return where the first value sits, whatever bitmap lies over it."""
        return (self.values, self.offset)


def fixed_width_memory(chunk: pl.Series) -> ValuesMemory | None:
    """Return where a chunk of a fixed-width column sits, or None if it cannot say.

    Polars copies a buffer on the way out where Arrow's layout cannot describe
    its own, such as a bitmap that begins at another offset than the values. A
    copy's address is no identity, and once freed it may be given to another
    copy, so the chunk is exported twice with the first export still held: a
    buffer that is Polars' own has one address in both, and a copy has two.
    """
    # The capsules own the exports, so both must outlive both readings.
    capsules = (_stream(chunk), _stream(chunk))
    arrays = (_ArrowArray(), _ArrowArray())
    try:
        first, second = (
            _next_memory(capsule, array)
            for capsule, array in zip(capsules, arrays, strict=True)
        )
    finally:
        for array in arrays:
            if array.release:
                array.release(ctypes.byref(array))
    return first if first == second else None


def _stream(chunk: pl.Series) -> Any:  # noqa: ANN401 -- a PyCapsule has no type to name
    """Return the capsule holding ``chunk``'s Arrow stream."""
    return chunk.__arrow_c_stream__()


def _next_memory(capsule: Any, array: _ArrowArray) -> ValuesMemory | None:  # noqa: ANN401
    """Read the stream's next array into ``array`` and return its memory."""
    address = _capsule_pointer(capsule, _STREAM_CAPSULE)
    stream = ctypes.cast(address, ctypes.POINTER(_ArrowArrayStream))
    if stream.contents.get_next(stream, ctypes.byref(array)) != 0:
        return None
    if not array.release or array.n_buffers != _FIXED_WIDTH_BUFFERS:
        return None
    # A list has two buffers as well, but its second holds offsets into a child.
    if array.n_children:
        return None
    return ValuesMemory(
        values=array.buffers[1],
        validity=array.buffers[0],
        offset=array.offset,
        length=array.length,
    )
