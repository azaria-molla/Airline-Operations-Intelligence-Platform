export const apiBase = process.env.API_BASE_URL ?? "http://api:8000";
export const webBase = process.env.WEB_BASE_URL ?? "http://localhost:3000";

export async function fetchGreetingViaRouteHandler(): Promise<{ message: string }> {
  const res = await fetch(`${webBase}/api/greeting`, { cache: "no-store" });
  if (!res.ok) throw new Error(`web /api/greeting ${res.status}`);
  return res.json() as Promise<{ message: string }>;
}
