"""End-to-end check of the Scenario Harness against 02-single-rotation-hop.

Loads the authored scenario, steps the run to completion via the in-process
``TestClient``, diffs produced alerts against the YAML's ``expected_alerts``
and asserts the harness reports ``exact``. This is the AC that proves the
full stack — rotation derivation, MTT math, projection walk, Alert Version
persistence and the ``/runs/{id}/alerts`` surface — agrees with the
hand-authored expectation.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.engine import Engine

from aoi.config import settings


@pytest.fixture
def scenarios_dir() -> Iterator[Path]:
    original = settings.scenarios_dir
    settings.scenarios_dir = Path(__file__).resolve().parents[2] / "scenarios"
    try:
        yield settings.scenarios_dir
    finally:
        settings.scenarios_dir = original


def test_single_rotation_hop_matches_expected_exactly(engine: Engine, scenarios_dir: Path) -> None:
    # Imported here so the module imports cleanly even without
    # ``scripts/`` on ``sys.path`` in environments that only consume the
    # package (see tests/conftest.py adds ``src``, not ``scripts``).
    import sys

    scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts_dir))
    try:
        import run_scenario
    finally:
        sys.path.remove(str(scripts_dir))

    client = run_scenario._InprocessClient()
    expected = run_scenario.load_expected("02-single-rotation-hop")
    produced = run_scenario.run_scenario("02-single-rotation-hop", client)
    verdict = run_scenario.diff(expected, produced)
    assert verdict.kind == "exact", (verdict, produced, expected)


def test_harness_diff_detects_missing_extra_and_wrong_risk() -> None:
    import sys

    scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts_dir))
    try:
        import run_scenario
    finally:
        sys.path.remove(str(scripts_dir))

    expected = [
        run_scenario.ExpectedAlert(
            affected_flight_id="F1",
            risk_category="medium",
            confidence="firm",
            projected_delay_min=30,
        )
    ]
    # missing
    v = run_scenario.diff(expected, [])
    assert v.kind == "missing"
    # extra
    v = run_scenario.diff(
        [],
        [
            run_scenario.ProducedAlert(
                affected_flight_id="F1",
                risk_category="medium",
                confidence="firm",
                projected_delay_min=30,
            )
        ],
    )
    assert v.kind == "extra"
    # wrong_flight: disjoint flight sets
    v = run_scenario.diff(
        expected,
        [
            run_scenario.ProducedAlert(
                affected_flight_id="F2",
                risk_category="medium",
                confidence="firm",
                projected_delay_min=30,
            )
        ],
    )
    assert v.kind == "wrong_flight"
    # wrong_risk: same flight, different risk
    v = run_scenario.diff(
        expected,
        [
            run_scenario.ProducedAlert(
                affected_flight_id="F1",
                risk_category="high",
                confidence="firm",
                projected_delay_min=30,
            )
        ],
    )
    assert v.kind == "wrong_risk"
