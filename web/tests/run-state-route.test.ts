import { afterEach, describe, expect, it, vi } from "vitest";

import * as route from "../app/api/runs/[runId]/state/route";
import { apiBase } from "@/lib/api";

const fetchMock = vi.fn<typeof fetch>();
vi.stubGlobal("fetch", fetchMock);

function ctx(runId: string) {
  return { params: Promise.resolve({ runId }) };
}

describe("/api/runs/[runId]/state route", () => {
  afterEach(() => {
    fetchMock.mockReset();
  });

  it("exports a GET handler and no mutating-verb handlers", () => {
    // Next auto-handles HEAD and OPTIONS when only GET is exported, so we
    // only assert that mutating verbs are not exported (they fall through
    // to Next's 405 at the HTTP layer).
    expect(typeof route.GET).toBe("function");
    const exported = route as Record<string, unknown>;
    for (const verb of ["POST", "PUT", "PATCH", "DELETE"]) {
      expect(exported[verb]).toBeUndefined();
    }
  });

  it("proxies to FastAPI and returns 200 with its body", async () => {
    const body = {
      run_id: "abc123",
      scenario_name: "00-flights-only",
      clock_start_utc: "2026-12-15T05:00:00Z",
      flights: [],
      alerts: [],
    };
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(body), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );

    const res = await route.GET(new Request("http://x/"), ctx("abc123"));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${apiBase}/runs/abc123/state`);
    expect((init as RequestInit | undefined)?.cache).toBe("no-store");

    expect(res.status).toBe(200);
    expect(await res.json()).toEqual(body);
  });

  it("returns 404 when upstream says the run is unknown", async () => {
    fetchMock.mockResolvedValueOnce(new Response("nope", { status: 404 }));
    const res = await route.GET(new Request("http://x/"), ctx("nope"));
    expect(res.status).toBe(404);
  });

  it("returns 502 when upstream fails otherwise", async () => {
    fetchMock.mockResolvedValueOnce(new Response("boom", { status: 500 }));
    const res = await route.GET(new Request("http://x/"), ctx("abc"));
    expect(res.status).toBe(502);
  });

  it("URL-encodes the run id", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          run_id: "a/b",
          scenario_name: "s",
          clock_start_utc: "2026-01-01T00:00:00Z",
          flights: [],
          alerts: [],
        }),
        { status: 200, headers: { "content-type": "application/json" } },
      ),
    );
    await route.GET(new Request("http://x/"), ctx("a/b"));
    expect(fetchMock.mock.calls[0][0]).toBe(`${apiBase}/runs/a%2Fb/state`);
  });
});
