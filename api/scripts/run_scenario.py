"""Minimal Scenario Harness: load → step-to-completion → diff vs. expected.

Reads a scenario by name, loads it via the running HTTP API (or an
in-process ``TestClient`` when ``--inprocess`` is set), steps the run to
completion, fetches the current Alert Versions, diffs them against the
scenario's hand-authored ``expected_alerts`` and prints one of:
``exact``, ``missing``, ``extra``, ``wrong_flight`` or ``wrong_risk``.

Usage:
    python scripts/run_scenario.py 02-single-rotation-hop
    python scripts/run_scenario.py 02-single-rotation-hop --inprocess
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCENARIOS_DIR = _REPO_ROOT / "scenarios"


@dataclass(frozen=True)
class ExpectedAlert:
    affected_flight_id: str
    risk_category: str
    confidence: str
    projected_delay_min: int


@dataclass(frozen=True)
class ProducedAlert:
    affected_flight_id: str
    risk_category: str
    confidence: str
    projected_delay_min: int


class _ApiClient(Protocol):
    def post(self, path: str, json: dict[str, Any] | None = None) -> Any: ...
    def get(self, path: str) -> Any: ...


def load_expected(scenario_name: str) -> list[ExpectedAlert]:
    path = _SCENARIOS_DIR / f"{scenario_name}.yaml"
    raw = yaml.safe_load(path.read_text())
    out: list[ExpectedAlert] = []
    for item in raw.get("expected_alerts", []):
        out.append(
            ExpectedAlert(
                affected_flight_id=item["affected_flight_id"],
                risk_category=item["risk_category"],
                confidence=item.get("confidence", "firm"),
                projected_delay_min=item["projected_delay_min"],
            ),
        )
    return out


def run_scenario(scenario_name: str, client: _ApiClient) -> list[ProducedAlert]:
    load = client.post("/scenarios/load", json={"scenario_name": scenario_name})
    assert load["status_code"] == 200, load  # inprocess client shape
    run_id = load["json"]["run_id"]

    while True:
        step = client.post(f"/runs/{run_id}/step")
        assert step["status_code"] == 200, step
        if step["json"]["event_consumed"] is None:
            break

    alerts = client.get(f"/runs/{run_id}/alerts")
    assert alerts["status_code"] == 200, alerts
    rows = alerts["json"]["alerts"]
    return [
        ProducedAlert(
            affected_flight_id=r["affected_flight_id"],
            risk_category=r["risk_category"],
            confidence=r["confidence"],
            projected_delay_min=r["projected_delay_min"],
        )
        for r in rows
    ]


@dataclass(frozen=True)
class Verdict:
    kind: str  # exact | missing | extra | wrong_flight | wrong_risk
    detail: str


def diff(expected: list[ExpectedAlert], produced: list[ProducedAlert]) -> Verdict:
    """Compare hand-authored expectations with the engine's output.

    Order of checks mirrors the harness contract the ticket calls for:
    - ``missing``   — an expected flight produced no alert
    - ``extra``     — the engine produced an alert for an unexpected flight
    - ``wrong_flight``/``wrong_risk`` — count matches but attributes disagree
    - ``exact``     — every expected alert matches on every field
    """
    e_by_flight = {e.affected_flight_id: e for e in expected}
    p_by_flight = {p.affected_flight_id: p for p in produced}
    missing = sorted(set(e_by_flight) - set(p_by_flight))
    extra = sorted(set(p_by_flight) - set(e_by_flight))
    if missing and extra:
        # Same count or not, when the flight sets are disjoint the
        # engine alerted on the wrong flight(s) entirely.
        return Verdict("wrong_flight", f"missing={missing}; extra={extra}")
    if missing:
        return Verdict("missing", ", ".join(missing))
    if extra:
        return Verdict("extra", ", ".join(extra))
    # Flight sets match; compare per-flight attributes.
    for fid, e in e_by_flight.items():
        p = p_by_flight[fid]
        if p.risk_category != e.risk_category:
            return Verdict(
                "wrong_risk",
                f"{fid}: expected {e.risk_category}, got {p.risk_category}",
            )
        if p.confidence != e.confidence:
            return Verdict(
                "wrong_risk",
                f"{fid} confidence: expected {e.confidence}, got {p.confidence}",
            )
        if p.projected_delay_min != e.projected_delay_min:
            return Verdict(
                "wrong_risk",
                f"{fid} projected_delay_min: expected {e.projected_delay_min}, "
                f"got {p.projected_delay_min}",
            )
    # The "wrong_flight" verdict is reserved for the special case of
    # equal counts but disjoint flight sets; that was ruled out above by
    # the ``missing``/``extra`` checks.
    return Verdict("exact", "")


class _InprocessClient:
    """Client that invokes the FastAPI app in-process via ``TestClient``.

    Lets ``scripts/run_scenario.py`` run against a live Postgres without a
    running Uvicorn; integration tests use the same entry point so the
    harness exercises what the demo runs.
    """

    def __init__(self) -> None:
        # Imported lazily so the module imports cleanly in environments
        # without the API package installed (e.g. docs-only tooling).
        from fastapi.testclient import TestClient

        from aoi.main import app

        self._client = TestClient(app)

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        res = self._client.post(path, json=json)
        return {"status_code": res.status_code, "json": res.json()}

    def get(self, path: str) -> Any:
        res = self._client.get(path)
        return {"status_code": res.status_code, "json": res.json()}


class _HttpClient:
    def __init__(self, base_url: str) -> None:
        import httpx

        self._client = httpx.Client(base_url=base_url, timeout=30.0)

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        res = self._client.post(path, json=json)
        return {"status_code": res.status_code, "json": res.json()}

    def get(self, path: str) -> Any:
        res = self._client.get(path)
        return {"status_code": res.status_code, "json": res.json()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario_name")
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Base URL of the running API (ignored with --inprocess).",
    )
    parser.add_argument(
        "--inprocess",
        action="store_true",
        help="Drive the FastAPI app directly, no network hop.",
    )
    args = parser.parse_args(argv)

    expected = load_expected(args.scenario_name)
    client: _ApiClient = _InprocessClient() if args.inprocess else _HttpClient(args.base_url)
    produced = run_scenario(args.scenario_name, client)
    verdict = diff(expected, produced)
    print(
        json.dumps(
            {
                "verdict": verdict.kind,
                "detail": verdict.detail,
                "expected": [e.__dict__ for e in expected],
                "produced": [p.__dict__ for p in produced],
            },
            indent=2,
        )
    )
    return 0 if verdict.kind == "exact" else 1


if __name__ == "__main__":
    sys.exit(main())
