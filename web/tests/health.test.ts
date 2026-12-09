import { describe, it, expect } from "vitest";
import { GET } from "../app/healthz/route";

describe("healthz", () => {
  it("returns ok", async () => {
    const res = GET();
    const body = (await res.json()) as { status: string };
    expect(body.status).toBe("ok");
  });
});
