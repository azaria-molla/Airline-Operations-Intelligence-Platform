"""Risk modules may import from aoi.core only.

ADR 0002 says both risk modules "may import only from the core". The
import-linter contract names each forbidden sibling explicitly, so a newly
added module outside aoi.core would slip past it. This test walks the
import graph with grimp so the rule stays enforced for any future sibling.
"""

from __future__ import annotations

import grimp

RISK_PACKAGES = ("aoi.flight_risk", "aoi.baggage_risk")
CORE_PACKAGE = "aoi.core"


def test_risk_modules_only_depend_on_core() -> None:
    graph = grimp.build_graph("aoi")
    violations: list[str] = []
    for risk in RISK_PACKAGES:
        modules = {risk} | graph.find_descendants(risk)
        for module in modules:
            for imported in graph.find_modules_directly_imported_by(module):
                if imported == risk or imported.startswith(risk + "."):
                    continue
                if imported == CORE_PACKAGE or imported.startswith(CORE_PACKAGE + "."):
                    continue
                if imported != "aoi" and not imported.startswith("aoi."):
                    continue
                violations.append(f"{module} -> {imported}")
    assert not violations, "risk modules must depend only on aoi.core: " + ", ".join(violations)
