import { NextResponse } from "next/server";

import { fetchGreeting } from "@/lib/api";
import { logger } from "@/lib/logger";

export const dynamic = "force-dynamic";

export async function GET() {
  const start = Date.now();
  try {
    const body = await fetchGreeting();
    logger.info(
      { route: "/api/greeting", status: 200, duration_ms: Date.now() - start },
      "greeting_proxy_ok",
    );
    return NextResponse.json(body);
  } catch (err) {
    logger.error(
      {
        route: "/api/greeting",
        status: 502,
        duration_ms: Date.now() - start,
        err: String(err),
      },
      "greeting_proxy_error",
    );
    return NextResponse.json({ error: String(err) }, { status: 502 });
  }
}
