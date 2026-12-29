"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { loadPose } from "@/lib/pose";
import type { Clip, Comparison, Note, Pose } from "@/lib/types";
import { PoseCanvas } from "./PoseCanvas";

type SyncMode = "aligned" | "realtime";
const SPEEDS = [0.25, 0.5, 1];

function fmtDate(iso?: string) {
  return iso ? new Date(iso + "T00:00:00").toLocaleDateString(undefined, { day: "2-digit", month: "short" }).toUpperCase() : "";
}
const pad3 = (n: number) => String(Math.max(0, Math.round(n))).padStart(3, "0");

/** Map a query frame to the match frame under the chosen sync mode. */
export function mapFrame(qf: number, cmp: Comparison, mode: SyncMode, offset: number): number {
  const q = cmp.query, m = cmp.match;
  const ratio = (m.fps ?? 30) / (q.fps ?? 30);
  let mf: number;
  const a = cmp.alignment;
  if (mode === "aligned" && a.length > 1) {
    if (qf <= a[0][0]) mf = a[0][1] + (qf - a[0][0]) * ratio;
    else if (qf >= a[a.length - 1][0]) mf = a[a.length - 1][1] + (qf - a[a.length - 1][0]) * ratio;
    else {
      let i = 1;
      while (a[i][0] < qf) i++;
      const [q0, m0] = a[i - 1], [q1, m1] = a[i];
      mf = m0 + ((qf - q0) / (q1 - q0)) * (m1 - m0);
    }
  } else {
    const pq = q.events.plant_frame, pm = m.events.plant_frame;
    mf = pq != null && pm != null ? pm + (qf - pq) * ratio : qf * ratio;
  }
  return Math.max(0, Math.min((m.n_frames ?? 1) - 1, mf + offset));
}

function Pane({ clip, pose, frame, color, label, tag, readOnly, onPlant }: {
  clip: Clip; pose: Pose | null; frame: number; color: string; label: string; tag: string;
  readOnly: boolean; onPlant: (frame: number) => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const plant = clip.events.plant_frame;
  const atPlant = plant != null && Math.abs(frame - plant) < 1.5;
  const fps = clip.fps ?? 30;

  useEffect(() => {
    const v = video.current;
    if (v && v.readyState >= 1) {
      const t = frame / fps;
      if (Math.abs(v.currentTime - t) > 0.5 / fps) v.currentTime = t;
    }
  }, [frame, fps]);

  const aspect = clip.aspect ?? 16 / 9;
  return (
    <div className="pane">
      <div className="pane-head">
        <span>{label} &nbsp; {fmtDate(clip.session?.recorded_on)}</span>
        <span>{clip.title.toUpperCase()}</span>
      </div>
      {clip.video_url ? (
        <div className="media" style={{ aspectRatio: String(aspect) }}>
          <video ref={video} src={clip.video_url} muted playsInline preload="auto" />
          {pose && <PoseCanvas className="overlay" pose={pose} frame={frame} color={color} mode="overlay" />}
        </div>
      ) : (
        <div className="media">
          {pose ? (
            <PoseCanvas pose={pose} frame={frame} color={color} aspect={1.25}
              trail={[clip.events.active_start ?? 0, clip.events.active_end ?? pose.frames.length]} />
          ) : (
            <div style={{ aspectRatio: "1.25" }} />
          )}
        </div>
      )}
      <div className="pane-foot">
        <span>FRAME {pad3(frame)}</span>
        <span className={tag} style={{ opacity: atPlant ? 1 : 0.35 }}>
          {clip.events.plant_side === "back" ? "BACK" : "FRONT"} FOOT DOWN{clip.events.plant_corrected ? " (CORRECTED)" : ""}
        </span>
      </div>
      {!readOnly && (
        <div style={{ marginTop: 8, textAlign: "right" }}>
          <button className="iconbtn" onClick={() => onPlant(Math.round(frame))} title="If the detected foot plant is wrong, set it to this frame">
            Set foot plant to frame {Math.round(frame)}
          </button>
        </div>
      )}
    </div>
  );
}

export function CompareView({ initial, readOnly = false, reviewToken }: {
  initial: Comparison; readOnly?: boolean; reviewToken?: string;
}) {
  const [cmp, setCmp] = useState(initial);
  const [poses, setPoses] = useState<{ q: Pose | null; m: Pose | null }>({ q: null, m: null });
  const [qf, setQf] = useState(initial.query.events.plant_frame ?? 0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(0.25);
  const [mode, setMode] = useState<SyncMode>("aligned");
  const [offset, setOffset] = useState(initial.sync_offset);
  const [draft, setDraft] = useState({ clip: "query" as "query" | "match", body: "" });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([loadPose(cmp.query.id, reviewToken), loadPose(cmp.match.id, reviewToken)])
      .then(([q, m]) => setPoses({ q, m }))
      .catch((e) => setError((e as Error).message));
  }, [cmp.query.id, cmp.match.id, reviewToken]);

  const nQ = cmp.query.n_frames ?? 1;
  const mf = useMemo(() => mapFrame(qf, cmp, mode, offset), [qf, cmp, mode, offset]);

  // Playback clock: advances the query frame; the match follows through mapFrame.
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const fps = cmp.query.fps ?? 30;
    const tick = (t: number) => {
      const dt = (t - last) / 1000;
      last = t;
      setQf((f) => {
        const next = f + dt * fps * speed;
        return next >= nQ - 1 ? 0 : next;
      });
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, nQ, cmp.query.fps]);

  const refresh = useCallback(async () => {
    if (readOnly) return;
    setCmp(await api<Comparison>(`/comparisons/${cmp.id}`));
  }, [cmp.id, readOnly]);

  async function saveOffset(v: number) {
    setOffset(v);
    if (!readOnly) await api(`/comparisons/${cmp.id}`, { method: "PATCH", body: JSON.stringify({ sync_offset: v }) }).catch(() => {});
  }

  async function setPlant(clip: Clip, frame: number) {
    await api(`/clips/${clip.id}`, { method: "PATCH", body: JSON.stringify({ plant_override: frame }) });
    await refresh();
  }

  async function addNote(e: React.FormEvent) {
    e.preventDefault();
    const clip = draft.clip === "query" ? cmp.query : cmp.match;
    const frame = Math.round(draft.clip === "query" ? qf : mf);
    try {
      await api<Note>(`/comparisons/${cmp.id}/notes`, { method: "POST", body: JSON.stringify({ clip_id: clip.id, frame, body: draft.body }) });
      setDraft({ ...draft, body: "" });
      await refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function deleteNote(n: Note) {
    await api(`/comparisons/${cmp.id}/notes/${n.id}`, { method: "DELETE" });
    await refresh();
  }

  function jumpTo(n: Note) {
    setPlaying(false);
    if (n.clip_id === cmp.query.id) return setQf(n.frame);
    // Find the query frame whose mapped match frame is closest to the note's frame.
    let best = 0, bestD = Infinity;
    for (let f = 0; f < nQ; f += 0.25) {
      const d = Math.abs(mapFrame(f, cmp, mode, offset) - n.frame);
      if (d < bestD) { bestD = d; best = f; }
    }
    setQf(best);
  }

  const tq = (cmp.query.events as { active_seconds?: number }).active_seconds;
  const tm = (cmp.match.events as { active_seconds?: number }).active_seconds;
  const tempo = tq && tm ? Math.round(((tq - tm) / tm) * 100) : null;

  return (
    <div>
      <section className="stage">
        <div className="stage-head">
          <span><span className="accent">COMPARE</span> &nbsp;/&nbsp; METHOD {cmp.method}{readOnly ? " · READ ONLY" : ""}</span>
          <span>{cmp.query.synthetic ? "SYNTHETIC POSES" : cmp.query.video_url ? "VIDEO + POSE" : "POSE ONLY"}</span>
        </div>
        <div className="stage-grid">
          <Pane clip={cmp.query} pose={poses.q} frame={qf} color="#c6f26b" label="QUERY" tag="tag-lime" readOnly={readOnly} onPlant={(f) => setPlant(cmp.query, f)} />
          <Pane clip={cmp.match} pose={poses.m} frame={mf} color="#6ee0c8" label="MATCH" tag="tag-teal" readOnly={readOnly} onPlant={(f) => setPlant(cmp.match, f)} />
        </div>

        <div className="scrubber">
          <button className="iconbtn" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Pause" : "Play"} style={{ minWidth: 72 }}>
            {playing ? "❚❚ PAUSE" : "▶ PLAY"}
          </button>
          <span>{speed}×</span>
          <input type="range" min={0} max={nQ - 1} step={0.25} value={qf} aria-label="Scrub both clips"
            onChange={(e) => { setPlaying(false); setQf(Number(e.target.value)); }} />
          <span>SYNC {mode === "aligned" ? "ON" : "OFF"}</span>
        </div>

        <div className="row" style={{ marginTop: 14, fontFamily: "var(--font-mono)", fontSize: 12 }}>
          <div className="btn-row">
            <div className="seg" role="radiogroup" aria-label="Speed">
              {SPEEDS.map((s) => <button key={s} className={speed === s ? "on" : ""} onClick={() => setSpeed(s)}>{s}×</button>)}
            </div>
            <div className="seg" role="radiogroup" aria-label="Sync mode">
              <button className={mode === "aligned" ? "on" : ""} onClick={() => setMode("aligned")} title="Warp the match so the same movement phases line up">MOTION SYNC</button>
              <button className={mode === "realtime" ? "on" : ""} onClick={() => setMode("realtime")} title="Both clips at their real speed, lined up at the foot plant">REAL TIME</button>
            </div>
            <button className="iconbtn" onClick={() => { setPlaying(false); setQf(cmp.query.events.plant_frame ?? 0); }}>JUMP TO FOOT PLANT</button>
          </div>
          <div className="btn-row">
            <span>MATCH OFFSET</span>
            <button className="iconbtn" onClick={() => saveOffset(offset - 1)} aria-label="Shift match one frame earlier">−1</button>
            <span style={{ minWidth: 28, textAlign: "center" }}>{offset > 0 ? `+${offset}` : offset}</span>
            <button className="iconbtn" onClick={() => saveOffset(offset + 1)} aria-label="Shift match one frame later">+1</button>
          </div>
        </div>
        {tempo !== null && (
          <p className="kicker" style={{ marginTop: 14 }}>
            Swing tempo: query {tq!.toFixed(2)} s · match {tm!.toFixed(2)} s ·{" "}
            {Math.abs(tempo) < 5 ? "about the same" : tempo > 0 ? `${tempo}% slower now` : `${-tempo}% faster now`}
            {mode === "aligned" && " · switch to REAL TIME to see it"}
          </p>
        )}
      </section>

      {error && <p className="error" style={{ marginTop: 16 }}>{error}</p>}

      <section className="section">
        <h3>Frame notes</h3>
        <div className="notes">
          {cmp.notes.length === 0 && <p className="muted" style={{ margin: 0 }}>No notes yet.</p>}
          {cmp.notes.map((n) => (
            <div key={n.id} className="note" onClick={() => jumpTo(n)} role="button" tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && jumpTo(n)}>
              <span className="frame">{n.clip_id === cmp.query.id ? "QUERY" : "MATCH"} {pad3(n.frame)}</span>
              <span style={{ flex: 1 }}>
                {n.body}
                {n.author && !n.mine && <span className="note-author" style={{ display: "block" }}>{n.author}</span>}
              </span>
              {!readOnly && (n.mine || cmp.is_owner) && <button className="btn ghost small" onClick={(e) => { e.stopPropagation(); deleteNote(n); }}>Delete</button>}
            </div>
          ))}
        </div>
        {!readOnly && (
          <form onSubmit={addNote} className="btn-row" style={{ marginTop: 12 }}>
            <select className="input" style={{ width: "auto" }} value={draft.clip} aria-label="Pin to clip"
              onChange={(e) => setDraft({ ...draft, clip: e.target.value as "query" | "match" })}>
              <option value="query">Pin to query · frame {Math.round(qf)}</option>
              <option value="match">Pin to match · frame {Math.round(mf)}</option>
            </select>
            <input className="input" style={{ flex: 1, minWidth: 220 }} placeholder="e.g. Head falls away before contact" value={draft.body}
              onChange={(e) => setDraft({ ...draft, body: e.target.value })} required maxLength={2000} />
            <button className="btn">Pin note</button>
          </form>
        )}
      </section>
    </div>
  );
}
