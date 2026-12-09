import { UpstreamError, fetchRunState, type FlightView, type RunState } from "@/lib/api";

export const dynamic = "force-dynamic";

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
  // Server-side render: call the same fetcher the /api/runs/[runId]/state
  // route handler uses, in-process. Keeps the browser off FastAPI (spec rule)
  // without an HTTP self-hop through an untrusted Host header.
  try {
    const state = await fetchRunState(runId);
    return { ok: true, state };
  } catch (err) {
    if (err instanceof UpstreamError) {
      return { ok: false, error: `${err.status} ${err.message}` };
    }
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
