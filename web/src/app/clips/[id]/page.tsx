"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { PosePreview } from "@/components/PosePreview";
import { api, track } from "@/lib/api";
import { useRequireAuth } from "@/lib/useAuth";
import type { Method, SearchResponse, SearchResult } from "@/lib/types";

function fmtDate(iso?: string) {
  return iso ? new Date(iso + "T00:00:00").toLocaleDateString(undefined, { day: "2-digit", month: "short" }).toUpperCase() : "";
}

export default function SearchPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const user = useRequireAuth();
  const [methods, setMethods] = useState<Method[]>([]);
  const [method, setMethod] = useState<"A" | "B" | "C">("B");
  const [data, setData] = useState<SearchResponse | null>(null);
  const [hidden, setHidden] = useState<SearchResult[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const opened = useRef(false);

  const search = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api<SearchResponse>(`/clips/${id}/similar?method=${method}&k=5`));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [id, method]);

  useEffect(() => { if (user) api<Method[]>("/methods").then(setMethods).catch(() => {}); }, [user]);
  useEffect(() => { if (user) search(); }, [user, search]);
  useEffect(() => {
    if (user && !opened.current) { opened.current = true; track("search_opened", { query: id, at: Date.now() }); }
  }, [user, id]);

  async function feedback(r: SearchResult, label: "irrelevant" | "useful") {
    // Respond immediately; the re-ranked list follows once the server has it.
    if (label === "irrelevant") {
      setData((d) => d && { ...d, results: d.results.filter((x) => x.clip.id !== r.clip.id) });
    } else {
      setData((d) => d && { ...d, results: d.results.map((x) => (x.clip.id === r.clip.id ? { ...x, marked_useful: true } : x)) });
    }
    await api("/feedback", { method: "POST", body: JSON.stringify({ query_clip_id: id, match_clip_id: r.clip.id, label, method }) });
    if (label === "irrelevant") setHidden((h) => [...h, r]);
    search();
  }

  async function undo(r: SearchResult) {
    await api(`/feedback?query_clip_id=${id}&match_clip_id=${r.clip.id}`, { method: "DELETE" });
    setHidden((h) => h.filter((x) => x.clip.id !== r.clip.id));
    search();
  }

  async function compare(r: SearchResult) {
    const c = await api<{ id: string }>("/comparisons", {
      method: "POST", body: JSON.stringify({ query_clip_id: id, match_clip_id: r.clip.id, method }),
    });
    router.push(`/compare/${c.id}`);
  }

  if (!user) return null;
  const q = data?.query;

  return (
    <main>
      <p className="kicker">
        {user.role === "coach" && q?.owner_id ? <Link href={`/players/${q.owner_id}`}>Player library</Link> : <Link href="/library">Library</Link>} / Search
      </p>
      <div className="row" style={{ alignItems: "flex-end" }}>
        <div>
          <h2 className="display">{q ? q.title : "…"}</h2>
          {q && (
            <p className="mono muted" style={{ margin: "6px 0 0" }}>
              {q.session?.label} · {fmtDate(q.session?.recorded_on)}
              {q.events.plant_frame != null && ` · ${q.events.plant_side === "back" ? "back" : "front"} foot down at frame ${q.events.plant_frame}`}
              {q.synthetic && " · synthetic"}
            </p>
          )}
        </div>
        <div className="seg light" role="radiogroup" aria-label="Search method">
          {methods.map((m) => (
            <button key={m.id} className={method === m.id ? "on" : ""} onClick={() => setMethod(m.id)} title={m.detail}>
              {m.id} · {m.label}{m.retained === false ? " (not kept)" : ""}
            </button>
          ))}
        </div>
      </div>

      <div className="search-layout">
        <div>
          <div className="stage" style={{ padding: 12 }}>
            <div className="pane-head" style={{ padding: "0 4px 8px" }}><span className="tag-lime" style={{ color: "var(--lime)" }}>QUERY</span><span>{fmtDate(q?.session?.recorded_on)}</span></div>
            {q && <PosePreview clip={q} aspect={0.95} />}
          </div>
          {method === "C" && methods.find((m) => m.id === "C")?.retained === false && (
            <p className="callout" style={{ fontSize: 14, marginTop: 12 }}>
              <strong>Experimental.</strong> The trained ranker didn&apos;t beat joint paths on held-out sessions, so it isn&apos;t the default.{" "}
              <Link href="/evaluation">See why</Link>.
            </p>
          )}
        </div>

        <div>
          <div className="row" style={{ marginBottom: 12 }}>
            <h3 style={{ margin: 0 }}>
              {data?.scope === "same_session" ? "Closest swings in this session" : "Five closest swings from other sessions"}
            </h3>
            {data && <span className="mono muted" style={{ fontSize: 13 }}>searched {data.searched} clips{data.hidden_as_irrelevant ? ` · ${data.hidden_as_irrelevant} hidden` : ""}</span>}
          </div>
          {error && <p className="error">{error}</p>}
          {data?.scope === "same_session" && data.results.length > 0 && (
            <p className="callout" style={{ fontSize: 14, marginBottom: 12 }}>
              There are no other sessions yet, so these come from the same session. Upload another day&apos;s
              nets to find this swing in your history.
            </p>
          )}
          {loading && !data && <p className="muted">Ranking…</p>}
          <div className="grid cols-5" style={{ opacity: loading ? 0.6 : 1 }}>
            {data?.results.map((r) => (
              <article key={r.clip.id} className="result">
                <div className="row"><span className="rank">{r.rank}</span><span className="mono muted" style={{ fontSize: 12 }}>{fmtDate(r.clip.session?.recorded_on)}</span></div>
                <button className="thumb" onClick={() => compare(r)} style={{ border: 0, padding: 0, cursor: "pointer" }} aria-label={`Compare with ${r.clip.title}`}>
                  <PosePreview clip={r.clip} color="#6ee0c8" />
                </button>
                <div>
                  <strong>{r.clip.title}</strong>
                  <div className="mono muted" style={{ fontSize: 12 }}>{r.clip.session?.label} · distance {r.distance.toFixed(3)}</div>
                </div>
                <div className="btn-row">
                  <button className="btn small" onClick={() => compare(r)}>Compare</button>
                  <button className="btn ghost small" onClick={() => feedback(r, "irrelevant")} title="Hide this match for this clip">Not relevant</button>
                  <button className={`btn small ${r.marked_useful ? "lime" : "ghost"}`} onClick={() => (r.marked_useful ? undo(r) : feedback(r, "useful"))}
                    aria-pressed={r.marked_useful} title="Mark as a useful comparison (training data for the ranker)">
                    {r.marked_useful ? "Useful ✓" : "Useful"}
                  </button>
                </div>
              </article>
            ))}
          </div>
          {data && data.results.length === 0 && <p className="muted">No other indexed clips yet.</p>}
          {hidden.length > 0 && (
            <p className="muted" style={{ marginTop: 16, fontSize: 14 }}>
              Hidden as not relevant:{" "}
              {hidden.map((h) => (
                <button key={h.clip.id} className="btn ghost small" style={{ marginRight: 6 }} onClick={() => undo(h)}>Undo {h.clip.title}</button>
              ))}
            </p>
          )}
        </div>
      </div>
    </main>
  );
}
