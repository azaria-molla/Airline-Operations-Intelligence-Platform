import { GET as runStateHandler } from "@/app/api/runs/[runId]/state/route";
import type { AlertVersion, FlightView, RunState } from "@/lib/api";

export const dynamic = "force-dynamic";

type OpsPageProps = {
  searchParams: Promise<{ run_id?: string }>;
};

function formatInstant(iso: string): string {
  // Scenarios are all UTC; show as "YYYY-MM-DD HH:MM" to keep the table compact
  // and avoid locale-dependent rendering between server and client.
  return iso.replace("T", " ").replace(/:\d\d(?:\.\d+)?Z?$/, "").slice(0, 16);
}

function arrivalDeltaMinutes(scheduledIso: string, estimatedIso: string): number {
  // Both instants are UTC ISO-8601 from the API; Date.parse yields ms since
  // epoch regardless of timezone offset, so the diff is timezone-safe.
  return Math.round((Date.parse(estimatedIso) - Date.parse(scheduledIso)) / 60000);
}

function formatDelta(minutes: number): string {
  if (minutes === 0) return "on time";
  const sign = minutes > 0 ? "+" : "";
  return `${sign}${minutes}m`;
}

function FlightRow({ f }: { f: FlightView }) {
  const est = f.estimated_arrival;
  const deltaCell = est ? formatDelta(arrivalDeltaMinutes(f.scheduled_arrival, est)) : "—";
  return (
    <tr>
      <td>{f.flight_id}</td>
      <td>{f.origin}</td>
      <td>{f.destination}</td>
      <td>{formatInstant(f.scheduled_departure)}</td>
      <td>{formatInstant(f.scheduled_arrival)}</td>
      <td>{est ? formatInstant(est) : "—"}</td>
      <td>{deltaCell}</td>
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
          <th style={{ padding: "0.4rem 0.5rem" }}>estimated_arrival</th>
          <th style={{ padding: "0.4rem 0.5rem" }}>delta</th>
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

function riskBadgeColor(risk: string): string {
  if (risk === "high") return "#c04040";
  if (risk === "medium") return "#c08040";
  return "#8080c0";
}

function AlertRow({ a }: { a: AlertVersion }) {
  const muted = a.confidence === "tentative";
  return (
    <tr style={muted ? { opacity: 0.65 } : undefined}>
      <td>
        <span
          style={{
            background: riskBadgeColor(a.risk_category),
            color: "white",
            padding: "0.1rem 0.5rem",
            borderRadius: 4,
            fontSize: "0.75rem",
            textTransform: "uppercase",
          }}
        >
          {a.risk_category}
        </span>
      </td>
      <td>{a.affected_flight_id}</td>
      <td>{a.projected_delay_min}m</td>
      <td>{a.lead_time_min}m</td>
      <td>{a.triggering_event_id}</td>
      <td>{a.dependency_summary}</td>
      <td>{a.confidence}</td>
    </tr>
  );
}

function AlertsPanel({ alerts }: { alerts: AlertVersion[] }) {
  // Spec: sort by Lead Time ascending so most urgent (least minutes until
  // scheduled_departure) are at the top. The API already returns the list
  // sorted, but re-sort defensively in case a future handler re-orders.
  const sorted = [...alerts].sort((a, b) => a.lead_time_min - b.lead_time_min);
  if (sorted.length === 0) {
    return (
      <section style={{ marginTop: "2rem" }}>
        <h2 style={{ fontSize: "1.15rem" }}>Alerts</h2>
        <p style={{ opacity: 0.7 }}>No active alerts</p>
      </section>
    );
  }
  return (
    <section style={{ marginTop: "2rem" }}>
      <h2 style={{ fontSize: "1.15rem" }}>Alerts</h2>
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
            <th style={{ padding: "0.4rem 0.5rem" }}>risk</th>
            <th style={{ padding: "0.4rem 0.5rem" }}>affected_flight</th>
            <th style={{ padding: "0.4rem 0.5rem" }}>projected_delay</th>
            <th style={{ padding: "0.4rem 0.5rem" }}>lead_time</th>
            <th style={{ padding: "0.4rem 0.5rem" }}>triggering_event</th>
            <th style={{ padding: "0.4rem 0.5rem" }}>dependency</th>
            <th style={{ padding: "0.4rem 0.5rem" }}>confidence</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((a) => (
            <AlertRow key={a.alert_id} a={a} />
          ))}
        </tbody>
      </table>
    </section>
  );
}

async function loadState(
  runId: string,
): Promise<{ ok: true; state: RunState } | { ok: false; error: string }> {
  // Spec rule: Ops Board fetches run state via the server-side route handler,
  // not FastAPI directly. Invoke the route's GET in-process so the page
  // routes through the same handler the browser would hit — no HTTP self-hop
  // (and so no trusted-Host-header problem).
  const url = `http://internal/api/runs/${encodeURIComponent(runId)}/state`;
  const res = await runStateHandler(new Request(url), {
    params: Promise.resolve({ runId }),
  });
  if (res.ok) {
    const state = (await res.json()) as RunState;
    return { ok: true, state };
  }
  const text = await res.text();
  return { ok: false, error: `${res.status} ${text}` };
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
          <AlertsPanel alerts={result.state.alerts} />
        </>
      )}
    </main>
  );
}
