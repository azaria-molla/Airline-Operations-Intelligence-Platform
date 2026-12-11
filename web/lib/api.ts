import type { components } from "./api-types";

export const apiBase = process.env.API_BASE_URL ?? "http://api:8000";

// Response-body types for the three endpoints the web app consumes, re-exported
// from the generated OpenAPI snapshot so a schema drift between FastAPI and the
// frontend fails `tsc --noEmit` and CI's `git diff --exit-code` on the
// committed `lib/api-types.ts`.
export type Greeting = components["schemas"]["Greeting"];
export type FlightView = components["schemas"]["FlightView"];
export type RunState = components["schemas"]["RunStateResponse"];
export type AlertVersion = components["schemas"]["AlertVersionView"];

export async function fetchGreeting(): Promise<Greeting> {
  const res = await fetch(`${apiBase}/greeting`, { cache: "no-store" });
  if (!res.ok) throw new Error(`api /greeting ${res.status}`);
  return res.json() as Promise<Greeting>;
}

export class UpstreamError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "UpstreamError";
  }
}

export async function fetchRunState(runId: string): Promise<RunState> {
  const res = await fetch(`${apiBase}/runs/${encodeURIComponent(runId)}/state`, {
    cache: "no-store",
  });
  if (!res.ok) throw new UpstreamError(res.status, `/runs/${runId}/state ${res.status}`);
  return res.json() as Promise<RunState>;
}
