"""Load scenarios from the repository's ``scenarios/`` directory."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from aoi.core.scenario import Scenario


class ScenarioNotFoundError(LookupError):
    """Raised when the requested scenario file does not exist on disk."""


class ScenarioInvalidError(ValueError):
    """Raised when a scenario file fails YAML parsing or schema validation."""

    def __init__(self, scenario_name: str, detail: str) -> None:
        super().__init__(f"scenario '{scenario_name}' is invalid: {detail}")
        self.scenario_name = scenario_name
        self.detail = detail


def load_scenario(scenario_name: str, scenarios_dir: Path) -> Scenario:
    if "/" in scenario_name or scenario_name.startswith("."):
        raise ScenarioInvalidError(scenario_name, "scenario name must not contain path separators")
    path = scenarios_dir / f"{scenario_name}.yaml"
    if not path.is_file():
        raise ScenarioNotFoundError(f"no scenario file at {path}")
    try:
        raw = yaml.safe_load(path.read_text())
    except (yaml.YAMLError, ValueError) as exc:
        # PyYAML raises ValueError (not YAMLError) on things like an
        # unquoted bogus date literal "2026-13-45" — catch it so the API
        # still returns a legible 400 instead of a 500.
        raise ScenarioInvalidError(scenario_name, f"YAML parse error: {exc}") from exc
    if not isinstance(raw, dict):
        raise ScenarioInvalidError(scenario_name, "top-level YAML must be a mapping")
    try:
        return Scenario.model_validate(raw)
    except ValidationError as exc:
        parts: list[str] = []
        for err in exc.errors(include_url=False):
            loc = ".".join(str(p) for p in err["loc"]) or "<root>"
            parts.append(f"{loc}: {err['msg']}")
        raise ScenarioInvalidError(scenario_name, "; ".join(parts)) from exc
