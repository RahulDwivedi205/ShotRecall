import { api } from "./api";
import type { Pose } from "./types";

const cache = new Map<string, Promise<Pose>>();

/** Fetch a clip's pose track once per page (review links use the token-scoped route). */
export function loadPose(clipId: string, reviewToken?: string): Promise<Pose> {
  const key = `${reviewToken ?? ""}:${clipId}`;
  if (!cache.has(key)) {
    const path = reviewToken ? `/review/${reviewToken}/pose/${clipId}` : `/clips/${clipId}/pose`;
    const p = api<Pose>(path, { auth: !reviewToken });
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return cache.get(key)!;
}

export const VIS = 0.5;

/** Joint positions at a fractional frame, linearly interpolated. */
export function jointsAt(pose: Pose, frame: number): ([number, number] | null)[] {
  const n = pose.frames.length;
  const f = Math.max(0, Math.min(n - 1, frame));
  const i = Math.floor(f);
  const j = Math.min(n - 1, i + 1);
  const t = f - i;
  return pose.frames[i].map((a, k) => {
    const b = pose.frames[j][k];
    if (a[2] < VIS && b[2] < VIS) return null;
    if (a[2] < VIS) return [b[0], b[1]];
    if (b[2] < VIS) return [a[0], a[1]];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  });
}

/** Bounding box of every visible joint across the clip (x, y in frame-height units). */
export function bounds(pose: Pose): { x0: number; y0: number; x1: number; y1: number } {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const f of pose.frames)
    for (const [x, y, v] of f) {
      if (v < VIS) continue;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x);
      y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
  if (!isFinite(x0)) return { x0: 0, y0: 0, x1: pose.aspect, y1: 1 };
  return { x0, y0, x1, y1 };
}
