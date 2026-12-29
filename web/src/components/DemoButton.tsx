"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, saveSession } from "@/lib/api";
import type { User } from "@/lib/types";

export function DemoButton({ label = "Open the demo", role = "player", ghost = false }: {
  label?: string; role?: "player" | "coach"; ghost?: boolean;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function go() {
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ token: string; user: User; featured_clip_id?: string | null }>(`/auth/demo?role=${role}`, { method: "POST", auth: false });
      saveSession(r.token, r.user);
      router.push(role === "coach" ? "/players" : r.featured_clip_id ? `/clips/${r.featured_clip_id}` : "/library");
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div>
      <button className={`btn ${ghost ? "ghost" : "lime"}`} onClick={go} disabled={busy}>{busy ? "Opening…" : label} →</button>
      {error && <p className="error" style={{ marginTop: 12 }}>{error}</p>}
    </div>
  );
}
