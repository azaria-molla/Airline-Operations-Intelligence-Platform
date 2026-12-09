import { NextResponse } from "next/server";

import { UpstreamError, fetchRunState } from "@/lib/api";
import { logger } from "@/lib/logger";

export const dynamic = "force-dynamic";

export async function GET(
  _req: Request,
  context: { params: Promise<{ runId: string }> },
) {
  const { runId } = await context.params;
  const start = Date.now();
  try {
    const body = await fetchRunState(runId);
    logger.info(
      {
        route: "/api/runs/[runId]/state",
        run_id: runId,
        status: 200,
        duration_ms: Date.now() - start,
      },
      "run_state_proxy_ok",
    );
    return NextResponse.json(body);
  } catch (err) {
    const message = String(err);
    const status = err instanceof UpstreamError && err.status === 404 ? 404 : 502;
    logger.error(
      {
        route: "/api/runs/[runId]/state",
        run_id: runId,
        status,
        duration_ms: Date.now() - start,
        err: message,
      },
      "run_state_proxy_error",
    );
    return NextResponse.json({ error: message }, { status });
  }
}
