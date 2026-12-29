"use client";

import { useCallback, useEffect, useState } from "react";
import { api, track } from "@/lib/api";
import type { ReviewLink } from "@/lib/types";

/** Create, copy and revoke read-only review links for one comparison. */
export function SharePanel({ comparisonId, hasVideo }: { comparisonId: string; hasVideo: boolean }) {
  const [links, setLinks] = useState<ReviewLink[]>([]);
  const [fresh, setFresh] = useState<ReviewLink | null>(null);
  const [days, setDays] = useState(7);
  const [showVideo, setShowVideo] = useState(false);
  const [copied, setCopied] = useState(false);

  const load = useCallback(() => api<ReviewLink[]>(`/comparisons/${comparisonId}/links`).then(setLinks), [comparisonId]);
  useEffect(() => { load(); }, [load]);

  async function create() {
    const l = await api<ReviewLink>(`/comparisons/${comparisonId}/links`, {
      method: "POST", body: JSON.stringify({ days, show_video: showVideo }),
    });
    setFresh(l);
    setCopied(false);
    track("link_shared", { comparison: comparisonId });
    load();
  }

  async function revoke(l: ReviewLink) {
    await api(`/comparisons/${comparisonId}/links/${l.id}`, { method: "DELETE" });
    if (fresh?.id === l.id) setFresh(null);
    load();
  }

  return (
    <div className="card">
      <h3>Send to your coach</h3>
      <p className="muted" style={{ marginTop: 0 }}>
        A read-only link to this comparison and its notes. No account needed. It shows skeletons only unless you include the video.
      </p>
      <div className="btn-row">
        <select className="input" style={{ width: "auto" }} value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Link lifetime">
          {[1, 7, 14, 30].map((d) => <option key={d} value={d}>Expires in {d} day{d > 1 ? "s" : ""}</option>)}
        </select>
        <label style={{ display: "flex", gap: 6, alignItems: "center", opacity: hasVideo ? 1 : 0.5 }}>
          <input type="checkbox" checked={showVideo} disabled={!hasVideo} onChange={(e) => setShowVideo(e.target.checked)} />
          Include video
        </label>
        <button className="btn" onClick={create}>Create link</button>
      </div>
      {fresh?.url && (
        <div className="callout" style={{ marginTop: 14 }}>
          <div className="mono" style={{ wordBreak: "break-all", fontSize: 13 }}>{fresh.url}</div>
          <div className="btn-row" style={{ marginTop: 10 }}>
            <button className="btn small" onClick={() => { navigator.clipboard.writeText(fresh.url!); setCopied(true); }}>{copied ? "Copied" : "Copy link"}</button>
            <a className="btn ghost small" href={fresh.url} target="_blank" rel="noreferrer">Open as a teammate ↗</a>
          </div>
          <p style={{ fontSize: 13, margin: "8px 0 0" }}>The link is shown only once. Only a hash of it is stored.</p>
        </div>
      )}
      {links.length > 0 && (
        <table className="data" style={{ marginTop: 14 }}>
          <thead><tr><th>Link</th><th>Expires</th><th>Video</th><th></th></tr></thead>
          <tbody>
            {links.map((l) => (
              <tr key={l.id}>
                <td className="mono">…{l.id.slice(-6)}</td>
                <td>{new Date(l.expires_at).toLocaleDateString()}</td>
                <td>{l.show_video ? "yes" : "skeleton only"}</td>
                <td style={{ textAlign: "right" }}>
                  {l.revoked ? <span className="pill rejected">revoked</span> : <button className="btn danger small" onClick={() => revoke(l)}>Revoke</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
