export const apiBase = process.env.API_BASE_URL ?? "http://api:8000";

export type Greeting = { message: string };

export async function fetchGreeting(): Promise<Greeting> {
  const res = await fetch(`${apiBase}/greeting`, { cache: "no-store" });
  if (!res.ok) throw new Error(`api /greeting ${res.status}`);
  return res.json() as Promise<Greeting>;
}

export type FlightView = {
  flight_id: string;
  iata_flight_number: string;
  origin: string;
  destination: string;
  scheduled_departure: string;
  scheduled_arrival: string;
  tail: string;
  aircraft_type: string;
};

export type RunState = {
  run_id: string;
  scenario_name: string;
  clock_start_utc: string;
  flights: FlightView[];
  alerts: unknown[];
};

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
