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
from typing import Any, Literal, Protocol

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCENARIOS_DIR = _REPO_ROOT / "scenarios"


@dataclass(frozen=True)
class ExpectedAlert:
    affected_flight_id: str
    risk_category: str
    confidence: str
    projected_delay_min: int
    first_detected_after_event_id: str | None = None


@dataclass(frozen=True)
class ProducedAlert:
    affected_flight_id: str
    risk_category: str
    confidence: str
    projected_delay_min: int
    first_detected_after_event_id: str | None = None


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
                first_detected_after_event_id=item.get("first_detected_after_event_id"),
            ),
        )
    return out


def run_scenario(scenario_name: str, client: _ApiClient) -> list[ProducedAlert]:
    load = client.post("/scenarios/load", json={"scenario_name": scenario_name})
    assert load["status_code"] == 200, load  # inprocess client shape
    run_id = load["json"]["run_id"]

    # First-detection event per affected flight: the ``event_consumed``
    # of the step whose response first lists an alert on that flight.
    first_detected: dict[str, str] = {}
    while True:
        step = client.post(f"/runs/{run_id}/step")
        assert step["status_code"] == 200, step
        body = step["json"]
        if body["event_consumed"] is None:
            break
        for a in body["new_alerts"]:
            first_detected.setdefault(a["affected_flight_id"], body["event_consumed"])

    alerts = client.get(f"/runs/{run_id}/alerts")
    assert alerts["status_code"] == 200, alerts
    rows = alerts["json"]["alerts"]
    return [
        ProducedAlert(
            affected_flight_id=r["affected_flight_id"],
            risk_category=r["risk_category"],
            confidence=r["confidence"],
            projected_delay_min=r["projected_delay_min"],
            first_detected_after_event_id=first_detected.get(r["affected_flight_id"]),
        )
        for r in rows
    ]


VerdictKind = Literal["exact", "missing", "extra", "wrong_flight", "wrong_risk"]


@dataclass(frozen=True)
class Verdict:
    kind: VerdictKind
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
        if (
            e.first_detected_after_event_id is not None
            and p.first_detected_after_event_id != e.first_detected_after_event_id
        ):
            return Verdict(
                "wrong_risk",
                f"{fid} first_detected_after_event_id: expected "
                f"{e.first_detected_after_event_id}, got {p.first_detected_after_event_id}",
            )
    # The "wrong_flight" verdict is reserved for the special case of
    # equal counts but disjoint flight sets; that was ruled out above by
    # the ``missing``/``extra`` checks.
    return Verdict("exact", "")


class _Client:
    """Thin adapter over an underlying HTTP-like transport.

    Both ``TestClient`` (in-process) and ``httpx.Client`` (network) share
    ``.get``/``.post``, so one adapter class with a transport factory is
    enough. The harness only needs ``{status_code, json}`` from each call.
    """

    def __init__(self, transport: Any) -> None:
        self._transport = transport

    @classmethod
    def inprocess(cls) -> _Client:
        # Imported lazily so the module imports cleanly in environments
        # without the API package installed (e.g. docs-only tooling).
        from fastapi.testclient import TestClient

        from aoi.main import app

        return cls(TestClient(app))

    @classmethod
    def http(cls, base_url: str) -> _Client:
        import httpx

        return cls(httpx.Client(base_url=base_url, timeout=30.0))

    @staticmethod
    def _wrap(res: Any) -> dict[str, Any]:
        return {"status_code": res.status_code, "json": res.json()}

    def post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        return self._wrap(self._transport.post(path, json=json))

    def get(self, path: str) -> Any:
        return self._wrap(self._transport.get(path))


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
    client: _ApiClient = _Client.inprocess() if args.inprocess else _Client.http(args.base_url)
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
