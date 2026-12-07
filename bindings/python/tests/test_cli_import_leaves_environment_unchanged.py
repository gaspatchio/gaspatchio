# SPDX-FileCopyrightText: 2026 Opio Inc.
#
# SPDX-License-Identifier: Apache-2.0

"""Importing the command line reads no variable from a ``.env`` file.

``gspio`` read a ``.env`` file at start-up: ``gaspatchio.cli`` called
``load_dotenv()`` when it was imported, which searches upward from the
package's own directory for a ``.env`` and sets every variable it names that
the environment does not already hold. A ``.env`` beside a project, or in any
directory above where gaspatchio is installed, therefore reached every
``gspio`` command. Variables such as ``GASPATCHIO_API_URL`` are now read from
the environment only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import gaspatchio

_PROBE = """
import json, os
before = dict(os.environ)
import gaspatchio.cli  # noqa: F401
after = dict(os.environ)
print(json.dumps({k: after[k] for k in after if before.get(k) != after[k]}))
"""


def test_cli_import_leaves_environment_unchanged(tmp_path: Path) -> None:
    name = f"GASPATCHIO_DOTENV_PROBE_{uuid.uuid4().hex.upper()}"
    # The URL goes only in the test's own directory. Above the package, which
    # other checkouts share, only the probe's unique name is planted, so a run
    # killed before its cleanup leaves nothing an older gspio would act on.
    here = f"{name}=read\nGASPATCHIO_API_URL=https://example.invalid\n"
    shared = f"{name}=read\n"

    # The working directory, and the directory above the installed package:
    # load_dotenv() with no arguments walks up from the package's own files.
    package_parent = Path(gaspatchio.__file__).resolve().parent.parent
    planted = [tmp_path / ".env", package_parent / ".env"]
    if planted[1].exists():  # never overwrite a .env someone keeps there
        planted.pop()
    for path, lines in zip(planted, (here, shared), strict=False):
        path.write_text(lines)
    try:
        # The probe imports the gaspatchio under test, whatever else the
        # interpreter's own site-packages might resolve to.
        environment = {
            k: v
            for k, v in os.environ.items()
            if k not in {"GASPATCHIO_API_URL", "PYTHONPATH"}
        }
        environment["PYTHONPATH"] = str(package_parent)
        result = subprocess.run(  # noqa: S603 -- this interpreter, a fixed probe
            [sys.executable, "-c", _PROBE],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
    finally:
        for path in planted:
            path.unlink()

    # Only the .env's variables are judged: a library may set its own at
    # import (Polars sets its allocator's), and that is not this file's doing.
    changed = json.loads(result.stdout.strip().splitlines()[-1])
    read = {name, "GASPATCHIO_API_URL"} & set(changed)
    assert not read, f"importing gaspatchio.cli read {sorted(read)} from a .env file"
