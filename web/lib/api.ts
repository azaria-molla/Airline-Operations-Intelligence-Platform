export const apiBase = process.env.API_BASE_URL ?? "http://api:8000";

export type Greeting = { message: string };

export async function fetchGreeting(): Promise<Greeting> {
  const res = await fetch(`${apiBase}/greeting`, { cache: "no-store" });
  if (!res.ok) throw new Error(`api /greeting ${res.status}`);
  return res.json() as Promise<Greeting>;
}
