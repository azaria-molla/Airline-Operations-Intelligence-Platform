export const apiBase = process.env.API_BASE_URL ?? "http://api:8000";

export async function fetchGreeting(): Promise<{ message: string }> {
  const res = await fetch(`${apiBase}/greeting`, { cache: "no-store" });
  if (!res.ok) throw new Error(`api /greeting ${res.status}`);
  return res.json() as Promise<{ message: string }>;
}
