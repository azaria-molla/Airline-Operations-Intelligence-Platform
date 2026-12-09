"use client";

import { useEffect, useState } from "react";

import type { Greeting as GreetingBody } from "@/lib/api";

type State =
  | { status: "loading" }
  | { status: "ok"; message: string }
  | { status: "error"; error: string };

export function Greeting() {
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/greeting", { cache: "no-store", signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(`/api/greeting ${res.status}`);
        return (await res.json()) as GreetingBody;
      })
      .then((body) => setState({ status: "ok", message: body.message }))
      .catch((err) => {
        if (controller.signal.aborted) return;
        setState({ status: "error", error: String(err) });
      });
    return () => controller.abort();
  }, []);

  const text =
    state.status === "loading"
      ? "Loading…"
      : state.status === "ok"
        ? state.message
        : "API not reachable.";

  return (
    <pre
      style={{
        background: "#121a33",
        padding: "1rem",
        borderRadius: 8,
        border: "1px solid #223",
      }}
    >
      {text}
    </pre>
  );
}
