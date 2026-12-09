import { afterEach, describe, expect, it, vi } from "vitest";

import * as route from "../app/api/greeting/route";
import { apiBase } from "@/lib/api";

const fetchMock = vi.fn<typeof fetch>();
vi.stubGlobal("fetch", fetchMock);

describe("/api/greeting route", () => {
  afterEach(() => {
    fetchMock.mockReset();
  });

  it("exports only a GET handler", () => {
    expect(typeof route.GET).toBe("function");
    const exported = route as Record<string, unknown>;
    for (const verb of ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]) {
      expect(exported[verb]).toBeUndefined();
    }
  });

  it("GET fetches the upstream greeting and returns 200 with its body", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ message: "hello from fastapi" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );

    const res = await route.GET();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${apiBase}/greeting`);
    expect((init as RequestInit | undefined)?.cache).toBe("no-store");

    expect(res.status).toBe(200);
    expect(res.headers.get("content-type")).toContain("application/json");
    expect(await res.json()).toEqual({ message: "hello from fastapi" });
  });

  it("GET returns 502 when the upstream responds non-2xx", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("boom", { status: 500 }),
    );

    const res = await route.GET();

    expect(res.status).toBe(502);
    const body = (await res.json()) as { error: string };
    expect(body.error).toContain("/greeting 500");
  });
});
