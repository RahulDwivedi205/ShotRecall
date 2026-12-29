"use client";

import { useCallback, useEffect, useState } from "react";
import { Stopwatch } from "@/components/Stopwatch";
import { api } from "@/lib/api";
import { useRequireAuth } from "@/lib/useAuth";

type Trial = { id: string; method: "manual" | "shotrecall"; seconds: number; changed_practice: boolean; note: string | null };
type Participant = { id: string; name: string; first_method: "manual" | "shotrecall"; returned: boolean | null; trials: Trial[] };
type Pilot = {
  participants: Participant[];
  summary: {
    median_seconds_manual: number | null;
    median_seconds_shotrecall: number | null;
    speedup: number | null;
    trials: Record<string, number>;
    changed_practice: number;
    returned: number;
    decision_rule: string;
    app_measured_time_to_three: number | null;
  };
  next_first_method: string;
};

const METHOD = { manual: "Their usual way", shotrecall: "ShotRecall" } as const;
const fmt = (s: number | null) => (s == null ? "–" : s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${s} s`);

export default function PilotPage() {
  const user = useRequireAuth();
  const [data, setData] = useState<Pilot | null>(null);
  const [name, setName] = useState("");
  const [changed, setChanged] = useState<Record<string, boolean>>({});

  const load = useCallback(() => api<Pilot>("/pilot").then(setData), []);
  useEffect(() => { if (user) load(); }, [user, load]);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    await api("/pilot/participants", { method: "POST", body: JSON.stringify({ name }) });
    setName("");
    load();
  }

  async function record(p: Participant, method: Trial["method"], seconds: number) {
    await api("/pilot/trials", { method: "POST", body: JSON.stringify({
      participant_id: p.id, method, seconds, changed_practice: Boolean(changed[`${p.id}:${method}`]) }) });
    load();
  }

  async function setReturned(p: Participant, returned: boolean | null) {
    await api(`/pilot/participants/${p.id}`, { method: "PATCH", body: JSON.stringify({ returned }) });
    load();
  }

  async function removeTrial(t: Trial) {
    await api(`/pilot/trials/${t.id}`, { method: "DELETE" });
    load();
  }

  if (!user || !data) return null;
  const s = data.summary;
  return (
    <main>
      <p className="kicker">Milestone 01 / test the search idea before training a model</p>
      <h2 className="display">Manual pilot</h2>
      <p className="lede">
        Time five teammates finding three comparable attempts from a previous practice: once their usual way (phone gallery,
        Drive), once with ShotRecall on a different example. The order alternates. Then invite each of them to send a fresh
        session within seven days. A compliment doesn&apos;t count as a return.
      </p>

      <div className="grid cols-3 section">
        <div className="card"><p className="kicker">Median, usual way</p><div className="rank">{fmt(s.median_seconds_manual)}</div><span className="muted">{s.trials.manual} trials</span></div>
        <div className="card"><p className="kicker">Median, ShotRecall</p><div className="rank">{fmt(s.median_seconds_shotrecall)}</div><span className="muted">{s.trials.shotrecall} trials{s.speedup ? ` · ${s.speedup}× faster` : ""}</span></div>
        <div className="card"><p className="kicker">Measured by the app</p><div className="rank">{fmt(s.app_measured_time_to_three)}</div><span className="muted">search opened → third comparison</span></div>
      </div>
      <p className="callout section"><strong>Decision rule.</strong> {s.decision_rule} {s.changed_practice > 0 && `${s.changed_practice} comparisons changed what a player would practise next.`}</p>

      <section className="section">
        <form onSubmit={add} className="btn-row" style={{ marginBottom: 16 }}>
          <input className="input" style={{ width: 260 }} placeholder="Teammate's name or code" value={name} onChange={(e) => setName(e.target.value)} required />
          <button className="btn">Add participant</button>
          <span className="muted">Next participant starts with: {METHOD[data.next_first_method as keyof typeof METHOD]}</span>
        </form>
        <div className="grid">
          {data.participants.map((p) => {
            const order: Trial["method"][] = p.first_method === "manual" ? ["manual", "shotrecall"] : ["shotrecall", "manual"];
            return (
              <div key={p.id} className="card">
                <div className="row">
                  <h3 style={{ margin: 0 }}>{p.name}</h3>
                  <div className="seg light" role="radiogroup" aria-label="Returned within 7 days">
                    <button className={p.returned === null ? "on" : ""} onClick={() => setReturned(p, null)}>Not yet known</button>
                    <button className={p.returned === true ? "on" : ""} onClick={() => setReturned(p, true)}>Returned in 7 days</button>
                    <button className={p.returned === false ? "on" : ""} onClick={() => setReturned(p, false)}>Didn&apos;t return</button>
                  </div>
                </div>
                {order.map((m, i) => {
                  const done = p.trials.filter((t) => t.method === m);
                  return (
                    <div key={m} className="row" style={{ marginTop: 12, borderTop: "1px solid var(--line)", paddingTop: 12 }}>
                      <span><span className="mono muted">{i + 1}.</span> <strong>{METHOD[m]}</strong>{" "}
                        {done.map((t) => (
                          <span key={t.id} className="pill" style={{ marginLeft: 6 }}>
                            {fmt(t.seconds)}{t.changed_practice ? " · changed practice" : ""}
                            <button onClick={() => removeTrial(t)} aria-label="Delete trial" style={{ border: 0, background: "none", cursor: "pointer" }}>×</button>
                          </span>
                        ))}
                      </span>
                      <span className="btn-row">
                        <label style={{ fontSize: 14, display: "flex", gap: 6, alignItems: "center" }}>
                          <input type="checkbox" checked={Boolean(changed[`${p.id}:${m}`])}
                            onChange={(e) => setChanged({ ...changed, [`${p.id}:${m}`]: e.target.checked })} />
                          Changed what they&apos;d practise
                        </label>
                        <Stopwatch label="Start timing" onStop={(sec) => record(p, m, sec)} />
                      </span>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
      </section>
    </main>
  );
}
