"""Prove the flight-risk module runs with baggage_risk absent from sys.modules.

Static enforcement lives in import-linter; this is the runtime counterpart that
ADR 0002 calls for.
"""

import builtins
import sys


def test_flight_risk_imports_without_baggage_risk() -> None:
    blocked = "aoi.baggage_risk"

    for mod in [m for m in list(sys.modules) if m.startswith("aoi.")]:
        del sys.modules[mod]

    real_import = builtins.__import__

    def guard(name: str, *args: object, **kwargs: object) -> object:
        if name == blocked or name.startswith(blocked + "."):
            raise AssertionError(f"flight_risk reached {name}")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    builtins.__import__ = guard  # type: ignore[assignment]
    try:
        import aoi.flight_risk  # noqa: F401
    finally:
        builtins.__import__ = real_import

    assert blocked not in sys.modules
