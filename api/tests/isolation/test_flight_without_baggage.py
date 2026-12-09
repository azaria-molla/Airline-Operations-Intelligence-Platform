"""Prove the flight-risk module runs with baggage_risk absent from sys.modules.

Static enforcement lives in import-linter; this is the runtime counterpart that
ADR 0002 calls for. Runs in a fresh subprocess so no cached module or attribute
from the parent interpreter can satisfy the baggage import.
"""

import subprocess
import sys
import textwrap


def test_flight_risk_imports_without_baggage_risk() -> None:
    script = textwrap.dedent(
        """
        import builtins, sys

        blocked = "aoi.baggage_risk"
        real_import = builtins.__import__

        def guard(name, globals=None, locals=None, fromlist=(), level=0):
            resolved = name
            if level == 0 and (name == blocked or name.startswith(blocked + ".")):
                raise AssertionError(f"flight_risk reached {name}")
            module = real_import(name, globals, locals, fromlist, level)
            if fromlist:
                for item in fromlist:
                    full = f"{module.__name__}.{item}"
                    if full == blocked or full.startswith(blocked + "."):
                        raise AssertionError(f"flight_risk reached {full}")
            return module

        builtins.__import__ = guard
        import aoi.flight_risk  # noqa: F401
        assert blocked not in sys.modules, blocked
        """
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
