import { Greeting } from "./greeting";

export default function Home() {
  return (
    <main style={{ maxWidth: 720, margin: "4rem auto", padding: "0 1.25rem" }}>
      <h1 style={{ fontSize: "1.75rem", marginBottom: "0.5rem" }}>
        Airline Operations Intelligence
      </h1>
      <p style={{ opacity: 0.75, marginTop: 0 }}>Served through FastAPI:</p>
      <Greeting />
    </main>
  );
}
