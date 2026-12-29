"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Score = { p5: number | null; coach3: number | null; mrr: number | null; n: number };
type Report = {
  synthetic: boolean;
  counts: Record<string, number>;
  summary: Record<"held_out_session" | "held_out_batter", Record<string, Score>>;
  ranker: { retained: boolean; reason: string; weights: Record<string, number> };
  best_method: string;
  breakdown: Record<"by_stroke" | "by_player", Record<string, Score>>;
  failures: { query: string; query_stroke: string; query_mishit: boolean; top1: string; top1_stroke: string; top1_mishit: boolean; why: string }[];
  rejected_clips: { clip: string; problems: string[] }[];
  time_to_three_clips: string;
};

const LABELS: Record<string, string> = {
  random: "Random clips with the same stroke tag",
  A: "A · Mean pose (cosine)",
  B: "B · Joint paths (DTW)",
  C: "C · Trained ranker",
};
const pct = (x: number | null) => (x == null ? "–" : `${Math.round(x * 100)}%`);

function ScoreTable({ rows, best }: { rows: Record<string, Score>; best: string }) {
  return (
    <table className="data">
      <thead><tr><th>Method</th><th>Same stroke in top 5</th><th>Coach-approved in top 3</th><th>MRR</th></tr></thead>
      <tbody>
        {["random", "A", "B", "C"].map((m) => (
          <tr key={m} className={m === best ? "best" : ""}>
            <td>{LABELS[m]}{m === best && " ★"}</td>
            <td className="num">{pct(rows[m].p5)}</td>
            <td className="num">{pct(rows[m].coach3)}</td>
            <td className="num">{rows[m].mrr?.toFixed(2)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Evaluation() {
  const [r, setR] = useState<Report | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api<Report>("/evaluation", { auth: false }).then(setR).catch((e) => setError((e as Error).message)); }, []);

  return (
    <main>
      <p className="kicker">ML experiment / reproducible with <span className="mono">shotrecall eval</span></p>
      <h2 className="display">Can a model find the right swing?</h2>
      {error && <p className="error">{error}</p>}
      {r && (
        <>
          {r.synthetic && (
            <p className="callout" style={{ marginTop: 20 }}>
              <strong>Synthetic data.</strong> These results come from generated pose tracks, not real players. They show that the
              pipeline and the protocol work end to end. Real numbers come from the pilot: 5 players × 3 sessions × 12 clips.
            </p>
          )}
          <p className="lede">
            {r.counts.clips} clips from {r.counts.players} batters. {r.counts.failed_pose_quality} failed the pose-quality gate.{" "}
            {r.counts.queries} session-3 queries, each searched against the same batter&apos;s sessions 1 and 2, with the models
            frozen first. Only {r.counts.queries_with_a_coach_approved_candidate} queries have any coach-approved clip to find.
          </p>

          <section className="section">
            <h3>Held-out session</h3>
            <ScoreTable rows={r.summary.held_out_session} best={r.best_method} />
          </section>
          <section className="section">
            <h3>Held-out batter</h3>
            <p className="muted" style={{ marginTop: 0 }}>The ranker is retrained without the query&apos;s batter. A and B have nothing to train, so they score the same.</p>
            <ScoreTable rows={r.summary.held_out_batter} best={r.best_method} />
          </section>

          <section className="section callout">
            <strong>Ranker C {r.ranker.retained ? "kept" : "not kept"}.</strong> It is kept only if it beats B on held-out data: {r.ranker.reason}.
          </section>

          <section className="section">
            <h3>Errors by stroke and batter (method {r.best_method})</h3>
            <table className="data">
              <thead><tr><th>Group</th><th>Same stroke in top 5</th><th>Coach-approved in top 3</th><th>MRR</th><th>Queries</th></tr></thead>
              <tbody>
                {(["by_stroke", "by_player"] as const).flatMap((k) =>
                  Object.entries(r.breakdown[k]).map(([g, s]) => (
                    <tr key={k + g}><td>{g}</td><td className="num">{pct(s.p5)}</td><td className="num">{pct(s.coach3)}</td><td className="num">{s.mrr?.toFixed(2)}</td><td className="num">{s.n}</td></tr>
                  )),
                )}
              </tbody>
            </table>
          </section>

          <section className="section">
            <h3>Where it was wrong ({r.failures.length} queries with an unhelpful top result)</h3>
            <table className="data">
              <thead><tr><th>Query</th><th>Top result</th><th>Why it was unhelpful</th></tr></thead>
              <tbody>
                {r.failures.map((f) => (
                  <tr key={f.query}>
                    <td className="mono">{f.query} · {f.query_stroke}{f.query_mishit ? " (mishit)" : ""}</td>
                    <td className="mono">{f.top1} · {f.top1_stroke}{f.top1_mishit ? " (mishit)" : ""}</td>
                    <td>{f.why}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="section">
            <h3>Clips rejected by the quality gate</h3>
            <ul>{r.rejected_clips.map((c) => <li key={c.clip}><span className="mono">{c.clip}</span>: {c.problems.join(" ")}</li>)}</ul>
            <p className="muted">
              Time to find three clips vs manual search: {r.time_to_three_clips}. Record it on the <a href="/pilot">pilot page</a>.
            </p>
          </section>
        </>
      )}
    </main>
  );
}
