import { describe, expect, it } from "vitest";

import { GET } from "../app/healthz/route";

describe("healthz", () => {
  it("returns ok", async () => {
    const res = await GET();
    const body = (await res.json()) as { status: string };
    expect(body.status).toBe("ok");
  });
});
