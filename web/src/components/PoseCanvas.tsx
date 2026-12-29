"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { bounds, jointsAt } from "@/lib/pose";
import type { Pose } from "@/lib/types";

type Props = {
  pose: Pose;
  frame: number;
  color: string;
  /** "fit": skeleton scaled to the panel. "overlay": drawn in video coordinates on top of a <video>. */
  mode?: "fit" | "overlay";
  aspect?: number; // width / height of the drawing area in fit mode
  trail?: [number, number]; // frame range for the faint wrist path (the bat's proxy)
  className?: string;
  grid?: boolean;
};

const WRISTS = [5, 6];

export function PoseCanvas({ pose, frame, color, mode = "fit", aspect = 1.1, trail, className, grid = true }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const box = useMemo(() => bounds(pose), [pose]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el || !size.w) return;
    const dpr = window.devicePixelRatio || 1;
    el.width = Math.round(size.w * dpr);
    el.height = Math.round(size.h * dpr);
    const ctx = el.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size.w, size.h);

    let toPx: (x: number, y: number) => [number, number];
    if (mode === "overlay") {
      const s = size.h; // pose units are fractions of frame height
      toPx = (x, y) => [x * s, y * s];
    } else {
      const pad = 18;
      const bw = box.x1 - box.x0, bh = box.y1 - box.y0;
      const s = Math.min((size.w - 2 * pad) / bw, (size.h - 2 * pad) / bh);
      const ox = (size.w - bw * s) / 2 - box.x0 * s;
      const oy = (size.h - bh * s) / 2 - box.y0 * s;
      toPx = (x, y) => [x * s + ox, y * s + oy];

      if (grid) {
        ctx.strokeStyle = "rgba(255,255,255,0.06)";
        ctx.lineWidth = 1;
        for (let gx = 0; gx <= size.w; gx += size.w / 8) { ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, size.h); ctx.stroke(); }
        for (let gy = 0; gy <= size.h; gy += size.h / 6) { ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(size.w, gy); ctx.stroke(); }
      }
      const ground = toPx(0, box.y1)[1] + 4;
      ctx.strokeStyle = "rgba(255,255,255,0.35)";
      ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(8, ground); ctx.lineTo(size.w - 8, ground); ctx.stroke();
    }

    if (trail) {
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.22;
      ctx.lineWidth = 2;
      ctx.setLineDash([3, 4]);
      ctx.beginPath();
      let started = false;
      for (let f = trail[0]; f <= Math.min(trail[1], frame); f++) {
        const j = jointsAt(pose, f);
        const pts = WRISTS.map((w) => j[w]).filter(Boolean) as [number, number][];
        if (!pts.length) continue;
        const [x, y] = toPx(pts.reduce((a, p) => a + p[0], 0) / pts.length, pts.reduce((a, p) => a + p[1], 0) / pts.length);
        if (started) ctx.lineTo(x, y); else { ctx.moveTo(x, y); started = true; }
      }
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
    }

    const joints = jointsAt(pose, frame);
    const unit = mode === "overlay" ? size.h / 120 : Math.max(2.5, size.h / 110);
    ctx.lineCap = "round";
    ctx.strokeStyle = color;
    ctx.lineWidth = unit * 1.6;
    for (const [a, b] of pose.bones) {
      const pa = joints[a], pb = joints[b];
      if (!pa || !pb) continue;
      const [x1, y1] = toPx(pa[0], pa[1]);
      const [x2, y2] = toPx(pb[0], pb[1]);
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    }
    // head
    const nose = joints[0];
    if (nose) {
      const [x, y] = toPx(nose[0], nose[1]);
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(x, y, unit * 4, 0, Math.PI * 2); ctx.fill();
    }
    ctx.fillStyle = "#ffffff";
    joints.forEach((p, k) => {
      if (!p || k === 0) return;
      const [x, y] = toPx(p[0], p[1]);
      ctx.beginPath(); ctx.arc(x, y, unit * 1.3, 0, Math.PI * 2); ctx.fill();
    });
  }, [pose, frame, color, mode, size, box, trail, grid]);

  return (
    <canvas
      ref={ref}
      className={className}
      style={mode === "fit" ? { width: "100%", aspectRatio: String(aspect) } : undefined}
    />
  );
}
