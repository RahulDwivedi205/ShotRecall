"use client";

import { useEffect, useState } from "react";
import { loadPose } from "@/lib/pose";
import type { Clip, Pose } from "@/lib/types";
import { PoseCanvas } from "./PoseCanvas";

/** A small looping skeleton preview of a clip's active window. */
export function PosePreview({ clip, color = "#c6f26b", animate = true, aspect = 1.2 }: {
  clip: Clip; color?: string; animate?: boolean; aspect?: number;
}) {
  const [pose, setPose] = useState<Pose | null>(null);
  const [frame, setFrame] = useState(clip.events.plant_frame ?? 0);

  useEffect(() => {
    let alive = true;
    loadPose(clip.id).then((p) => alive && setPose(p)).catch(() => {});
    return () => { alive = false; };
  }, [clip.id]);

  useEffect(() => {
    if (!pose || !animate) return;
    const start = clip.events.active_start ?? 0;
    const end = clip.events.active_end ?? pose.frames.length;
    let raf = 0;
    let t0 = performance.now();
    const tick = (t: number) => {
      const elapsed = ((t - t0) / 1000) * pose.fps * 0.6;
      const span = end - start + 12; // hold briefly at the end
      setFrame(start + Math.min(end - start - 1, elapsed % span));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [pose, animate, clip.events.active_start, clip.events.active_end]);

  if (!pose) return <div style={{ aspectRatio: String(aspect), background: "var(--panel)" }} />;
  return <PoseCanvas pose={pose} frame={animate ? frame : clip.events.plant_frame ?? 0} color={color} aspect={aspect} grid={false} />;
}
