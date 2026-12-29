"use client";

import { useEffect, useRef } from "react";
import type { Snapshot } from "@/lib/extractPose";

export type Precheck = {
  usable: boolean;
  problems: string[];
  advice: { code: string; message: string }[];
  bones: [number, number][];
};

/** The pre-upload check: what the camera saw, and how to film it better. */
export function PrecheckCard({ name, check, snapshot, frames, aspect }: {
  name: string; check: Precheck; snapshot: Snapshot | null; frames: number[][][]; aspect: number;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const c = canvas.current;
    if (!c || !snapshot) return;
    const img = new Image();
    img.onload = () => {
      c.width = img.width;
      c.height = img.height;
      const g = c.getContext("2d")!;
      g.drawImage(img, 0, 0);
      const pts = frames[snapshot.frame].map(([x, y, v]) => (v >= 0.5 ? [(x / aspect) * c.width, y * c.height] : null));
      g.strokeStyle = "#c6f26b";
      g.lineWidth = 3;
      g.lineCap = "round";
      for (const [a, b] of check.bones) {
        const p = pts[a], q = pts[b];
        if (!p || !q) continue;
        g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke();
      }
      g.fillStyle = "#fff";
      for (const p of pts) if (p) { g.beginPath(); g.arc(p[0], p[1], 3.5, 0, Math.PI * 2); g.fill(); }
    };
    img.src = snapshot.url;
  }, [snapshot, frames, aspect, check.bones]);

  const tips = check.advice.map((a) => a.message);
  return (
    <div className={`precheck ${check.usable ? "ok" : "bad"}`}>
      {snapshot ? <canvas ref={canvas} aria-label="What the camera saw" /> : <div className="precheck-empty">No batter found</div>}
      <div>
        <strong>{name}</strong>
        <p style={{ margin: "4px 0 8px" }}>
          {check.usable ? "Indexed. It can be searched now." : "Not uploaded: the search couldn't use this clip."}
        </p>
        {!check.usable && check.problems.map((p) => <p key={p} className="precheck-problem">{p}</p>)}
        {tips.length > 0 && (
          <>
            <p className="kicker" style={{ margin: "10px 0 4px" }}>{check.usable ? "To film it even better" : "How to fix it"}</p>
            <ul style={{ margin: 0, paddingLeft: 18 }}>{tips.map((t) => <li key={t}>{t}</li>)}</ul>
          </>
        )}
      </div>
    </div>
  );
}
