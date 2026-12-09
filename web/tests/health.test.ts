import { describe, expect, it } from "vitest";

import * as route from "../app/healthz/route";

describe("healthz route", () => {
  it("exposes only GET", () => {
    expect(typeof route.GET).toBe("function");
    const exported = route as Record<string, unknown>;
    for (const verb of ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]) {
      expect(exported[verb]).toBeUndefined();
    }
  });

  it("GET responds 200 with ok JSON", async () => {
    const res = await route.GET();
    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/json");
    const body = (await res.json()) as { status: string };
    expect(body.status).toBe("ok");
  });
});
