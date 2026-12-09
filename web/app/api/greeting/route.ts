import { NextResponse } from "next/server";

import { apiBase } from "@/lib/api";

export const dynamic = "force-dynamic";

export async function GET() {
  const upstream = await fetch(`${apiBase}/greeting`, { cache: "no-store" });
  if (!upstream.ok) {
    return NextResponse.json(
      { error: `api /greeting ${upstream.status}` },
      { status: 502 },
    );
  }
  const body = (await upstream.json()) as { message: string };
  return NextResponse.json(body);
}
