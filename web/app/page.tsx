import { fetchGreetingViaRouteHandler } from "@/lib/api";
import { logger } from "@/lib/logger";

export const dynamic = "force-dynamic";

export default async function Home() {
  let message: string;
  try {
    const greeting = await fetchGreetingViaRouteHandler();
    message = greeting.message;
    logger.info({ event: "home_rendered" }, "home page rendered");
  } catch (err) {
    logger.error({ event: "home_api_error", err: String(err) });
    message = "API not reachable.";
  }

  return (
    <main style={{ maxWidth: 720, margin: "4rem auto", padding: "0 1.25rem" }}>
      <h1 style={{ fontSize: "1.75rem", marginBottom: "0.5rem" }}>
        Airline Operations Intelligence
      </h1>
      <p style={{ opacity: 0.75, marginTop: 0 }}>Served through FastAPI:</p>
      <pre
        style={{
          background: "#121a33",
          padding: "1rem",
          borderRadius: 8,
          border: "1px solid #223",
        }}
      >
        {message}
      </pre>
    </main>
  );
}
