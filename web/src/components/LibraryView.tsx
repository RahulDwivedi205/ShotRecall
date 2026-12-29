"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PosePreview } from "@/components/PosePreview";
import { StatusPill } from "@/components/StatusPill";
import { HandToggle } from "@/components/HandToggle";
import { Uploader } from "@/components/Uploader";
import { api } from "@/lib/api";
import type { Clip, Session, User } from "@/lib/types";
import { CoachPanel } from "./CoachPanel";

export type Player = { id: string; name: string; handedness: "L" | "R" };

type SessionDetail = Session & { clips: Clip[] };

function fmtDate(iso: string) {
  return new Date(iso + "T00:00:00").toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
}

/**
 * A batter's sessions and clips. Without `player` it is the signed-in user's own library;
 * with it, a coach looking at one of their players (no deleting, no settings).
 */
export function LibraryView({ user: initialUser, player }: { user: User; player?: Player }) {
  const [user, setUser] = useState<User>(initialUser);
  const coaching = Boolean(player);
  const query = player ? `?player=${player.id}` : "";
  const [sessions, setSessions] = useState<SessionDetail[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ label: "", recorded_on: new Date().toISOString().slice(0, 10) });
  const [openUpload, setOpenUpload] = useState<string | null>(null);
  const [uploads, setUploads] = useState(true);
  const [mode, setMode] = useState<"server" | "browser">("server");

  useEffect(() => {
    api<{ video_uploads: boolean; upload_mode?: "server" | "browser" }>("/health", { auth: false })
      .then((h) => { setUploads(h.video_uploads); setMode(h.upload_mode ?? "server"); })
      .catch(() => {});
  }, []);

  const load = useCallback(async () => {
    try {
      const list = await api<Session[]>(`/sessions${query}`);
      setSessions(await Promise.all(list.map((s) => api<SessionDetail>(`/sessions/${s.id}`))));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [query]);

  useEffect(() => { load(); }, [load]);

  // Poll while anything is still being indexed.
  const busy = sessions?.some((s) => s.clips.some((c) => ["queued", "processing", "pending_upload"].includes(c.status)));
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [busy, load]);

  async function createSession(e: React.FormEvent) {
    e.preventDefault();
    const s = await api<Session>("/sessions", { method: "POST", body: JSON.stringify({ ...form, player_id: player?.id }) });
    setForm({ ...form, label: "" });
    setOpenUpload(s.id);
    load();
  }

  async function removeSession(s: SessionDetail) {
    if (!confirm(`Delete "${s.label}" and its ${s.clips.length} clips? This removes videos, poses, notes and links.`)) return;
    await api(`/sessions/${s.id}`, { method: "DELETE" });
    load();
  }

  async function remove(clip: Clip) {
    if (!confirm(`Delete "${clip.title}" and everything derived from it?`)) return;
    await api(`/clips/${clip.id}`, { method: "DELETE" });
    load();
  }

  async function retry(clip: Clip) {
    await api(`/clips/${clip.id}/retry`, { method: "POST" });
    load();
  }

  const total = sessions?.reduce((n, s) => n + s.clips.length, 0) ?? 0;
  const indexing = sessions?.reduce((n, s) => n + s.clips.filter((c) => c.status === "queued" || c.status === "processing").length, 0) ?? 0;

  return (
    <main>
      <div className="row">
        <div>
          <p className="kicker">{player ? <><Link href="/players">Players</Link> / {player.name}</> : user.name}</p>
          <h2 className="display">{player ? `${player.name.split(" ")[0]}'s sessions` : "Your sessions"}</h2>
          <div style={{ marginTop: 10 }}>
            {player ? (
              <span className="pill">{player.handedness === "L" ? "left" : "right"}-handed batter</span>
            ) : user.demo ? (
              <span className="pill">shared demo: right-handed</span>
            ) : (
              <HandToggle user={user} onChange={(u) => { setUser(u); load(); }} />
            )}
          </div>
        </div>
        <form onSubmit={createSession} className="btn-row">
          <input className="input" style={{ width: 220 }} placeholder="New session, e.g. Nets 04" value={form.label}
            onChange={(e) => setForm({ ...form, label: e.target.value })} required />
          <input className="input" style={{ width: 160 }} type="date" value={form.recorded_on}
            onChange={(e) => setForm({ ...form, recorded_on: e.target.value })} required />
          <button className="btn">Add session</button>
        </form>
      </div>
      {user.demo && coaching && (
        <p className="callout" style={{ marginTop: 20 }}>
          <strong>You&apos;re the demo coach.</strong> Open a clip to search this batter&apos;s other sessions, compare two
          swings and pin notes the batter sees in their library. <a href="/login">Create a coach account</a> to invite
          your own squad.
        </p>
      )}
      {!coaching && <CoachPanel user={user} />}
      {user.demo && !coaching && (
        <p className="callout" style={{ marginTop: 20 }}>
          <strong>This is the shared demo.</strong> Everyone who clicks &ldquo;Open the demo&rdquo; sees this library, so
          uploads are off here. <a href="/login">Create your own account</a> to upload your own clips: the pose reading
          happens in your browser and the videos stay private to you.
        </p>
      )}
      {!uploads && (
        <p className="callout" style={{ marginTop: 20 }}>
          <strong>Uploads are switched off on this server.</strong> Search, comparisons, notes, review links and the pilot
          still work.
        </p>
      )}
      {indexing > 0 && (
        <div className="card" style={{ marginTop: 20 }}>
          <div className="row"><span>Indexing {indexing} of {total} clips…</span><span className="mono muted">pose extraction</span></div>
          <div className="progress" style={{ marginTop: 8 }}><span style={{ width: `${(100 * (total - indexing)) / Math.max(total, 1)}%` }} /></div>
        </div>
      )}
      {error && <p className="error">{error}</p>}
      {sessions?.length === 0 && <p className="muted section">No sessions yet. Add one, then upload clips.</p>}

      {sessions?.map((s) => (
        <section key={s.id} className="section">
          <div className="row" style={{ marginBottom: 12 }}>
            <div>
              <h3 style={{ margin: 0 }}>{s.label}</h3>
              <span className="mono muted" style={{ fontSize: 13 }}>{fmtDate(s.recorded_on)} · {s.camera_label} · {s.clips.length} clips</span>
            </div>
            <div className="btn-row">
              {uploads && !user.demo && (
                <button className="btn ghost small" onClick={() => setOpenUpload(openUpload === s.id ? null : s.id)}>
                  {openUpload === s.id ? "Close" : "Upload clips"}
                </button>
              )}
              {!user.demo && !coaching && <button className="btn danger small" onClick={() => removeSession(s)}>Delete session</button>}
            </div>
          </div>
          {openUpload === s.id && <div style={{ marginBottom: 16 }}><Uploader sessionId={s.id} mode={mode} onDone={load} /></div>}
          <div className="grid cols-5">
            {s.clips.map((c) => (
              <div key={c.id} className="result">
                {c.status === "ready" ? (
                  <Link href={`/clips/${c.id}`} className="thumb" title="Find the closest swings">
                    <PosePreview clip={c} animate={false} />
                  </Link>
                ) : (
                  <div className="thumb" style={{ aspectRatio: "1.2", display: "grid", placeItems: "center", color: "#cfe0da", padding: 12, fontSize: 13 }}>
                    <span>
                      {c.error ?? "Waiting for pose extraction"}
                      {c.quality?.advice?.[0] && <span style={{ display: "block", marginTop: 6, color: "#c6f26b" }}>Tip: {c.quality.advice[0].message}</span>}
                    </span>
                  </div>
                )}
                <strong>{c.title}</strong>
                <div className="btn-row" style={{ gap: 6 }}>
                  <StatusPill status={c.status} />
                  {c.synthetic && <span className="pill synthetic">synthetic</span>}
                </div>
                <div className="btn-row" style={{ marginTop: "auto" }}>
                  {c.status === "ready" && <Link className="btn small" href={`/clips/${c.id}`}>Find similar</Link>}
                  {(c.status === "failed" || c.status === "rejected") && <button className="btn ghost small" onClick={() => retry(c)}>Retry</button>}
                  {!user.demo && !coaching && <button className="btn ghost small" onClick={() => remove(c)} aria-label={`Delete ${c.title}`}>Delete</button>}
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
    </main>
  );
}
