# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Importing gaspatchio loads no telemetry or HTTP-client package.

``logfire`` and ``platformdirs`` were runtime dependencies that nothing in
the package imported, so every install carried them and their own
dependencies (OpenTelemetry, ``requests``, ``urllib3``) for no use. They are
no longer installed with gaspatchio. A development environment still has
them, through the tools in the ``dev`` group, which is what lets this test
see a regression: if any module imported at ``import gaspatchio`` started to
pull one in, it would appear in ``sys.modules`` here.

The probe turns off pydantic's plugin discovery. Pydantic imports every
plugin installed beside it when the first model is built, and ``logfire``
registers one, so in a development environment ``import gaspatchio`` loads
it through pydantic rather than through anything gaspatchio wrote. A user's
install has no ``logfire`` and so no such plugin; a direct import by
gaspatchio is still seen.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import gaspatchio

_ABSENT = ("logfire", "opentelemetry", "requests", "urllib3")

_PROBE = f"""
import json, sys
import gaspatchio  # noqa: F401
loaded = sorted({{m.split(".")[0] for m in sys.modules}} & set({list(_ABSENT)!r}))
print(json.dumps(loaded))
"""


def test_import_loads_only_declared_runtime_packages(tmp_path: Path) -> None:
    # The probe imports the gaspatchio under test, whatever else the
    # interpreter's own site-packages might resolve to.
    package_parent = Path(gaspatchio.__file__).resolve().parent.parent
    environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    environment["PYTHONPATH"] = str(package_parent)
    environment["PYDANTIC_DISABLE_PLUGINS"] = "__all__"
    result = subprocess.run(  # noqa: S603 -- this interpreter, a fixed probe
        [sys.executable, "-c", _PROBE],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    assert loaded == [], f"import gaspatchio loaded {loaded}"
