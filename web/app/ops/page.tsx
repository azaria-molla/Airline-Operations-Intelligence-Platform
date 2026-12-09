import { headers } from "next/headers";

import type { FlightView, RunState } from "@/lib/api";

export const dynamic = "force-dynamic";

async function fetchRunStateViaRouteHandler(
  runId: string,
): Promise<{ ok: true; state: RunState } | { ok: false; status: number; error: string }> {
  // Per T02 spec, the Ops Board calls GET /runs/{id}/state via a server-side
  // route handler, not direct to FastAPI — which also keeps API_BASE_URL out
  // of this component and lets the handler log the proxy hop.
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "localhost:3000";
  const proto = h.get("x-forwarded-proto") ?? "http";
  const res = await fetch(
    `${proto}://${host}/api/runs/${encodeURIComponent(runId)}/state`,
    { cache: "no-store" },
  );
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return { ok: false, status: res.status, error: text || res.statusText };
  }
  return { ok: true, state: (await res.json()) as RunState };
}

type OpsPageProps = {
  searchParams: Promise<{ run_id?: string }>;
};

function formatInstant(iso: string): string {
  // Scenarios are all UTC; show as "YYYY-MM-DD HH:MM" to keep the table compact
  // and avoid locale-dependent rendering between server and client.
  return iso.replace("T", " ").replace(/:\d\d(?:\.\d+)?Z?$/, "").slice(0, 16);
}

function FlightRow({ f }: { f: FlightView }) {
  return (
    <tr>
      <td>{f.flight_id}</td>
      <td>{f.origin}</td>
      <td>{f.destination}</td>
      <td>{formatInstant(f.scheduled_departure)}</td>
      <td>{formatInstant(f.scheduled_arrival)}</td>
      <td>{f.tail}</td>
      <td>{f.aircraft_type}</td>
    </tr>
  );
}

function FlightTable({ flights }: { flights: FlightView[] }) {
  if (flights.length === 0) {
    return <p style={{ opacity: 0.7 }}>No flights in this run.</p>;
  }
  return (
    <table
      style={{
        width: "100%",
        borderCollapse: "collapse",
        marginTop: "0.5rem",
        fontSize: "0.9rem",
      }}
    >
      <thead>
        <tr style={{ textAlign: "left", borderBottom: "1px solid #334" }}>
          <th style={{ padding: "0.4rem 0.5rem" }}>flight_id</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>origin</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>destination</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>scheduled_departure</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>scheduled_arrival</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>tail</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>aircraft_type</th>
        </tr>
      </thead>
      <tbody>
        {flights.map((f) => (
          <FlightRow key={f.flight_id} f={f} />
        ))}
      </tbody>
    </table>
  );
}

function AlertsPanel() {
  return (
    <section style={{ marginTop: "2rem" }}>
      <h2 style={{ fontSize: "1.15rem" }}>Alerts</h2>
      <p style={{ opacity: 0.7 }}>No active alerts</p>
    </section>
  );
}

async function loadState(
  runId: string,
): Promise<{ ok: true; state: RunState } | { ok: false; error: string }> {
  try {
    const result = await fetchRunStateViaRouteHandler(runId);
    if (result.ok) return result;
    return { ok: false, error: `${result.status} ${result.error}` };
  } catch (err) {
    return { ok: false, error: String(err) };
  }
}

export default async function OpsBoardPage({ searchParams }: OpsPageProps) {
  const { run_id } = await searchParams;
  const result = run_id ? await loadState(run_id) : null;
  return (
    <main style={{ maxWidth: 1100, margin: "2.5rem auto", padding: "0 1.25rem" }}>
      <h1 style={{ fontSize: "1.6rem", marginBottom: "0.25rem" }}>Ops Board</h1>
      {!run_id && (
        <p style={{ opacity: 0.75 }}>
          Append <code>?run_id=&lt;id&gt;</code> to view a loaded scenario&apos;s flights.
        </p>
      )}
      {result && !result.ok && (
        <p style={{ color: "#f88" }}>
          Could not load run <code>{run_id}</code>: {result.error}
        </p>
      )}
      {result && result.ok && (
        <>
          <p style={{ opacity: 0.75, marginTop: 0 }}>
            Scenario <code>{result.state.scenario_name}</code> · run{" "}
            <code>{result.state.run_id}</code>
          </p>
          <section>
            <h2 style={{ fontSize: "1.15rem" }}>Flights</h2>
            <FlightTable flights={result.state.flights} />
          </section>
          <AlertsPanel />
        </>
      )}
    </main>
  );
}
