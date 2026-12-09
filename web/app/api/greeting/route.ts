import { NextResponse } from "next/server";

import { fetchGreeting } from "@/lib/api";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const body = await fetchGreeting();
    return NextResponse.json(body);
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 502 });
  }
}
