"use client";

import { useState } from "react";
import { api, getToken, saveSession } from "@/lib/api";
import type { User } from "@/lib/types";

/** Batting hand. Changing it re-indexes every clip, since poses are mirrored for left-handers. */
export function HandToggle({ user, onChange }: { user: User; onChange: (u: User, reindexing: number) => void }) {
  const [busy, setBusy] = useState(false);

  async function set(h: "L" | "R") {
    if (h === user.handedness) return;
    if (!confirm(`Switch to ${h === "L" ? "left" : "right"}-handed? Every clip will be re-indexed.`)) return;
    setBusy(true);
    const u = await api<User & { reindexing: number }>("/auth/me", { method: "PATCH", body: JSON.stringify({ handedness: h }) });
    saveSession(getToken()!, { id: u.id, email: u.email, name: u.name, handedness: u.handedness, demo: u.demo });
    setBusy(false);
    onChange(u, u.reindexing);
  }

  return (
    <div className="seg light" role="radiogroup" aria-label="Batting hand" style={{ opacity: busy ? 0.5 : 1 }}>
      <button className={user.handedness === "R" ? "on" : ""} onClick={() => set("R")} disabled={busy}>Right-handed</button>
      <button className={user.handedness === "L" ? "on" : ""} onClick={() => set("L")} disabled={busy}>Left-handed</button>
    </div>
  );
}
