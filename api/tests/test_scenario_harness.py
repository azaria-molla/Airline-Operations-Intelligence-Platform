"""End-to-end check of the Scenario Harness against 02-single-rotation-hop.

Loads the authored scenario, steps the run to completion via the in-process
``TestClient``, diffs produced alerts against the YAML's ``expected_alerts``
and asserts the harness reports ``exact``. This is the AC that proves the
full stack — rotation derivation, MTT math, projection walk, Alert Version
persistence and the ``/runs/{id}/alerts`` surface — agrees with the
hand-authored expectation.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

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


@pytest.fixture(scope="module")
def run_scenario_mod() -> Iterator[ModuleType]:
    """Import the ``scripts/run_scenario.py`` harness as a module.

    ``scripts/`` isn't on ``sys.path`` for the test session; add it once
    at module scope so both tests share the import.
    """
    scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts_dir))
    try:
        import run_scenario  # type: ignore[import-not-found]

        yield run_scenario
    finally:
        sys.path.remove(str(scripts_dir))


def test_single_rotation_hop_matches_expected_exactly(
    engine: Engine, scenarios_dir: Path, run_scenario_mod: ModuleType
) -> None:
    client = run_scenario_mod._Client.inprocess()
    expected = run_scenario_mod.load_expected("02-single-rotation-hop")
    produced = run_scenario_mod.run_scenario("02-single-rotation-hop", client)
    verdict = run_scenario_mod.diff(expected, produced)
    assert verdict.kind == "exact", (verdict, produced, expected)


def test_harness_diff_detects_missing_extra_and_wrong_risk(
    run_scenario_mod: ModuleType,
) -> None:
    rs = run_scenario_mod
    expected = [
        rs.ExpectedAlert(
            affected_flight_id="F1",
            risk_category="medium",
            confidence="firm",
            projected_delay_min=30,
        )
    ]
    # missing
    assert rs.diff(expected, []).kind == "missing"
    # extra
    assert (
        rs.diff(
            [],
            [
                rs.ProducedAlert(
                    affected_flight_id="F1",
                    risk_category="medium",
                    confidence="firm",
                    projected_delay_min=30,
                )
            ],
        ).kind
        == "extra"
    )
    # wrong_flight: disjoint flight sets
    assert (
        rs.diff(
            expected,
            [
                rs.ProducedAlert(
                    affected_flight_id="F2",
                    risk_category="medium",
                    confidence="firm",
                    projected_delay_min=30,
                )
            ],
        ).kind
        == "wrong_flight"
    )
    # wrong_risk: same flight, different risk
    assert (
        rs.diff(
            expected,
            [
                rs.ProducedAlert(
                    affected_flight_id="F1",
                    risk_category="high",
                    confidence="firm",
                    projected_delay_min=30,
                )
            ],
        ).kind
        == "wrong_risk"
    )
