"""Startup log lines must carry `deployment`, not `run_id`.

`run_id` is reserved for Replay runs. The deployment/environment label is
bound at startup under a different key so grepping logs for a Replay run
can't match deployment-wide context lines. The test exercises the real
FastAPI lifespan so a future refactor that stops configuring logging or
stops emitting `api_startup` from the lifespan would fail it.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from aoi.config import settings
from aoi.main import app


def test_api_startup_log_has_deployment_not_run_id(
    capsys: pytest.CaptureFixture[str],
    engine: object,
) -> None:
    prior = settings.deployment
    settings.deployment = "ci-test"
    try:
        with TestClient(app):
            pass
    finally:
        settings.deployment = prior

    startup_lines = [
        json.loads(line)
        for line in capsys.readouterr().out.strip().splitlines()
        if line.startswith("{")
    ]
    startup = next(r for r in startup_lines if r.get("event") == "api_startup")
    assert startup["deployment"] == "ci-test"
    assert "run_id" not in startup
