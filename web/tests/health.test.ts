import { describe, expect, it } from "vitest";

import * as route from "../app/healthz/route";

describe("healthz route", () => {
  it("exposes only GET", () => {
    expect(typeof route.GET).toBe("function");
    expect((route as Record<string, unknown>).POST).toBeUndefined();
    expect((route as Record<string, unknown>).PUT).toBeUndefined();
    expect((route as Record<string, unknown>).DELETE).toBeUndefined();
  });

  it("GET responds 200 with ok JSON", async () => {
    const res = await route.GET();
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/json");
    const body = (await res.json()) as { status: string };
    expect(body.status).toBe("ok");
  });
});
