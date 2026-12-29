"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useRequireAuth } from "@/lib/useAuth";

type PlayerRow = {
  id: string; name: string; handedness: "L" | "R"; since: string; clips: number; ready: number; sessions: number;
  last_session: { label: string; recorded_on: string } | null;
};
type Invite = { id: string; url: string | null; uses: number; expires_at: string; revoked: boolean };

export default function Players() {
  const user = useRequireAuth();
  const [players, setPlayers] = useState<PlayerRow[] | null>(null);
  const [invites, setInvites] = useState<Invite[]>([]);
  const [fresh, setFresh] = useState<Invite | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<PlayerRow[]>("/coach/players").then(setPlayers).catch((e) => setError((e as Error).message));
    api<Invite[]>("/coach/invites").then(setInvites).catch(() => {});
  }, []);
  useEffect(() => { if (user?.role === "coach") load(); }, [user, load]);

  async function invite() {
    setError(null);
    try {
      setFresh(await api<Invite>("/coach/invites", { method: "POST", body: JSON.stringify({ days: 14 }) }));
      setCopied(false);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function withdraw(i: Invite) {
    await api(`/coach/invites/${i.id}`, { method: "DELETE" });
    if (fresh?.id === i.id) setFresh(null);
    load();
  }

  if (!user) return null;
  if (user.role !== "coach") {
    return (
      <main>
        <h2 className="display">Players</h2>
        <p className="muted">This page is for coach accounts. <Link href="/library">Go to your library</Link>.</p>
      </main>
    );
  }

  return (
    <main>
      <div className="row">
        <div>
          <p className="kicker">{user.name}</p>
          <h2 className="display">Your players</h2>
        </div>
        <button className="btn" onClick={invite}>Invite players</button>
      </div>
      {error && <p className="error" style={{ marginTop: 16 }}>{error}</p>}

      {fresh?.url && (
        <div className="callout" style={{ marginTop: 20 }}>
          <strong>Send this link to your squad</strong>, for example in the team&apos;s group chat. Each player signs in
          (or creates an account) and accepts; nothing is shared until they do. It works for 14 days and is shown only once.
          <div className="btn-row" style={{ marginTop: 10 }}>
            <input className="input mono" style={{ flex: 1, minWidth: 260 }} readOnly value={fresh.url} onFocus={(e) => e.target.select()} />
            <button className="btn small" onClick={() => { navigator.clipboard.writeText(fresh.url!); setCopied(true); }}>
              {copied ? "Copied ✓" : "Copy link"}
            </button>
          </div>
        </div>
      )}

      {players?.length === 0 && (
        <p className="muted section">No players yet. Invite your squad: each player accepts the link, then their clips appear here.</p>
      )}
      <div className="grid cols-3 section">
        {players?.map((p) => (
          <Link key={p.id} href={`/players/${p.id}`} className="card player-card">
            <strong style={{ fontSize: 20 }}>{p.name}</strong>
            <span className="mono muted" style={{ fontSize: 13 }}>{p.handedness === "L" ? "left" : "right"}-handed</span>
            <span>{p.ready} clips ready · {p.sessions} sessions</span>
            <span className="muted" style={{ fontSize: 14 }}>
              {p.last_session ? `Latest: ${p.last_session.label}, ${new Date(p.last_session.recorded_on + "T00:00:00").toLocaleDateString()}` : "No sessions yet"}
            </span>
          </Link>
        ))}
      </div>

      {invites.length > 0 && (
        <section className="section">
          <h3>Open invite links</h3>
          {invites.map((i) => (
            <div key={i.id} className="row" style={{ padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
              <span className="mono" style={{ fontSize: 14 }}>
                {i.uses} joined · expires {new Date(i.expires_at).toLocaleDateString()}
              </span>
              <button className="btn ghost small" onClick={() => withdraw(i)}>Withdraw</button>
            </div>
          ))}
        </section>
      )}
    </main>
  );
}
