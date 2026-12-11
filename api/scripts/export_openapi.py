"""Dump FastAPI's OpenAPI schema as JSON to stdout.

Produces a deterministic (sorted-keys) snapshot of ``app.openapi()`` with
no running server and no database connection required, so the generated
TypeScript types in ``web/lib/api-types.ts`` can be regenerated from the
app object alone — in CI and locally — and the committed file compared
with ``git diff --exit-code``.
"""

from __future__ import annotations

import json
import sys

from aoi.main import app


def main() -> None:
    json.dump(app.openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
