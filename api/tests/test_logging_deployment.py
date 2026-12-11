"""Startup log lines must carry `deployment`, not `run_id`.

`run_id` is reserved for Replay runs. The deployment/environment label is
bound at startup under a different key so grepping logs for a Replay run
can't match deployment-wide context lines.
"""

from __future__ import annotations

import json

import pytest
import structlog

from aoi.config import settings
from aoi.log import configure_logging, get_logger


def test_configure_logging_binds_deployment_not_run_id(
    capsys: pytest.CaptureFixture[str],
) -> None:
    prior = settings.deployment
    settings.deployment = "ci-test"
    try:
        configure_logging()
        get_logger("aoi.test").info("startup_sentinel")
    finally:
        settings.deployment = prior
        structlog.contextvars.clear_contextvars()

    out = capsys.readouterr().out.strip().splitlines()[-1]
    record = json.loads(out)
    assert record["deployment"] == "ci-test"
    assert "run_id" not in record
