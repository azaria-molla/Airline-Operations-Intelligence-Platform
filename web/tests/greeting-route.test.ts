import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => ({
  fetchGreeting: vi.fn(),
}));

import { fetchGreeting } from "@/lib/api";
import * as route from "../app/api/greeting/route";

const fetchGreetingMock = vi.mocked(fetchGreeting);

describe("/api/greeting route", () => {
  afterEach(() => {
    fetchGreetingMock.mockReset();
  });

  it("exposes only GET", () => {
    expect(typeof route.GET).toBe("function");
    const exported = route as Record<string, unknown>;
    for (const verb of ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]) {
      expect(exported[verb]).toBeUndefined();
    }
  });

  it("GET returns 200 with the upstream greeting body", async () => {
    fetchGreetingMock.mockResolvedValueOnce({ message: "hello from fastapi" });

    const res = await route.GET();

    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/json");
    expect(await res.json()).toEqual({ message: "hello from fastapi" });
  });

  it("GET returns 502 when the upstream call fails", async () => {
    fetchGreetingMock.mockRejectedValueOnce(new Error("api /greeting 500"));

    const res = await route.GET();

    expect(res.status).toBe(502);
    const body = (await res.json()) as { error: string };
    expect(body.error).toContain("api /greeting 500");
  });
});
