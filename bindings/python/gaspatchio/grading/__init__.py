# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""``gspio grade``: can this model be relied on in place of the one it came from.

A preview. The command runs the model once over the policy data and
compares its output, a batch at a time, to a table of the values the source
model gives -- written with :func:`write_expected_table`, the one way the
product writes it. Nothing about the output format or the finding codes is
promised in 1.0.0.
"""

from ._expected import (
    ExpectedTable,
    ExpectedTableRefused,
    read_expected_table,
    refuse_policies_the_book_lacks,
    refuse_totals_over_another_book,
    the_id_column,
    write_expected_table,
)

__all__ = [
    "ExpectedTable",
    "ExpectedTableRefused",
    "read_expected_table",
    "refuse_policies_the_book_lacks",
    "refuse_totals_over_another_book",
    "the_id_column",
    "write_expected_table",
]
