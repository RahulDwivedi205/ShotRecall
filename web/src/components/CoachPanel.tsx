"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";

type Coach = { id: string; name: string; since: string };
type CoachNote = { id: string; body: string; frame: number; author: string | null; created_at: string; comparison_id: string; clips: (string | null)[] };

/** On a player's own library: who coaches them, and the coaches' latest notes. */
export function CoachPanel({ user }: { user: User }) {
  const [coaches, setCoaches] = useState<Coach[]>([]);
  const [notes, setNotes] = useState<CoachNote[]>([]);

  const load = useCallback(() => {
    api<Coach[]>("/me/coaches").then(setCoaches).catch(() => {});
    api<CoachNote[]>("/me/notes?limit=5").then(setNotes).catch(() => {});
  }, []);
  useEffect(load, [load]);

  async function remove(c: Coach) {
    if (!confirm(`Stop ${c.name} seeing your clips? Their notes stay on your comparisons.`)) return;
    await api(`/me/coaches/${c.id}`, { method: "DELETE" });
    load();
  }

  if (coaches.length === 0 && notes.length === 0) return null;
  return (
    <section className="coach-panel">
      {notes.length > 0 && (
        <div>
          <p className="kicker" style={{ margin: "0 0 8px" }}>Latest from your coach</p>
          <div className="notes">
            {notes.map((n) => (
              <Link key={n.id} href={`/compare/${n.comparison_id}`} className="note" style={{ textDecoration: "none" }}>
                <span className="frame">{n.author}</span>
                <span style={{ flex: 1 }}>
                  {n.body}
                  <span className="mono muted" style={{ display: "block", fontSize: 12 }}>{n.clips.filter(Boolean).join(" vs ")}</span>
                </span>
              </Link>
            ))}
          </div>
        </div>
      )}
      <div>
        <p className="kicker" style={{ margin: "0 0 8px" }}>Coaches who can see your clips</p>
        {coaches.length === 0 && <p className="muted" style={{ margin: 0 }}>None.</p>}
        {coaches.map((c) => (
          <div key={c.id} className="row" style={{ padding: "6px 0" }}>
            <span><strong>{c.name}</strong> <span className="mono muted" style={{ fontSize: 12 }}>since {new Date(c.since).toLocaleDateString()}</span></span>
            {!user.demo && <button className="btn ghost small" onClick={() => remove(c)}>Remove</button>}
          </div>
        ))}
        <p className="muted" style={{ fontSize: 13, margin: "8px 0 0" }}>
          Coaches can watch, search and compare your clips, leave notes and upload clips for you. Only you can delete clips
          or share links.
        </p>
      </div>
    </section>
  );
}
