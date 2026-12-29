/**
 * Pose extraction in the browser, for hosts with no worker (browser upload mode).
 *
 * Same model and the same 13 joints as the server path (api/shotrecall_api/pose.py):
 * MediaPipe Pose Landmarker lite, VIDEO mode, x scaled by the frame aspect, y by height.
 */

import type { PoseLandmarker } from "@mediapipe/tasks-vision";

const VERSION = "1.5.0"; // keep in step with package.json
const WASM = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${VERSION}/wasm`;
const MODEL =
  "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task";
const MEDIAPIPE_INDEX = [0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]; // shotrecall_ml.skeleton
const SAMPLE_FPS = 30;
const MAX_SECONDS = 40;

export const POSE_MODEL = `mediapipe-web-${VERSION}/pose_landmarker_lite`;

/** freeze_*: seconds the picture stood still (dropped frames), as the server measures them. */
export type PoseTrack = {
  fps: number; aspect: number; frames: number[][][]; model: string;
  freeze_longest: number; freeze_total: number;
};

/** What the camera saw: the frame where the most joints were found, as a small JPEG. */
export type Snapshot = { url: string; frame: number };

type Vision = typeof import("@mediapipe/tasks-vision");
let runtime: Promise<{ vision: Vision; fileset: Awaited<ReturnType<Vision["FilesetResolver"]["forVisionTasks"]>> }> | null = null;
let delegate: "GPU" | "CPU" = "GPU";

/** A fresh detector per clip, like the server: VIDEO mode tracks across frames, so one
 *  clip must not inherit the last clip's tracking state (or its timestamps). */
async function newLandmarker(): Promise<PoseLandmarker> {
  runtime ??= (async () => {
    const vision = await import("@mediapipe/tasks-vision");
    return { vision, fileset: await vision.FilesetResolver.forVisionTasks(WASM) };
  })();
  runtime.catch(() => (runtime = null));
  const { vision, fileset } = await runtime;
  const make = (d: "GPU" | "CPU") =>
    vision.PoseLandmarker.createFromOptions(fileset, {
      baseOptions: { modelAssetPath: MODEL, delegate: d },
      runningMode: "VIDEO",
      numPoses: 1,
    });
  try {
    return await make(delegate);
  } catch (e) {
    if (delegate === "CPU") throw e;
    delegate = "CPU"; // no WebGL (some phones, headless browsers)
    return make("CPU");
  }
}

function once(el: HTMLVideoElement, event: string, ms = 15000): Promise<void> {
  return new Promise((resolve, reject) => {
    const done = () => { clearTimeout(t); el.removeEventListener(event, done); el.removeEventListener("error", fail); resolve(); };
    const fail = () => { clearTimeout(t); el.removeEventListener(event, done); reject(new Error("This browser can't read the video. Try an MP4 (H.264) file.")); };
    const t = setTimeout(() => { el.removeEventListener(event, done); reject(new Error("The video took too long to load.")); }, ms);
    el.addEventListener(event, done, { once: true });
    el.addEventListener("error", fail, { once: true });
  });
}

/** Step through the video at 30 fps and record the 13 joints in every frame. */
export async function extractPose(
  file: File,
  onProgress?: (fraction: number) => void,
): Promise<PoseTrack & { snapshot: Snapshot | null }> {
  const model = await newLandmarker();
  const url = URL.createObjectURL(file);
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.preload = "auto";
  video.src = url;
  try {
    await once(video, "loadeddata");
    const { videoWidth: w, videoHeight: h, duration } = video;
    if (!w || !h || !Number.isFinite(duration)) throw new Error("This browser can't read the video. Try an MP4 (H.264) file.");
    if (duration > MAX_SECONDS) throw new Error(`Clips must be under ${MAX_SECONDS} seconds. Trim it to the stroke.`);
    const aspect = w / h;
    const n = Math.max(1, Math.floor(duration * SAMPLE_FPS));
    const frames: number[][][] = [];
    const canvas = document.createElement("canvas");
    canvas.width = 480;
    canvas.height = Math.round(480 / aspect);
    let best = { seen: -1, frame: -1 };
    const freeze = new FreezeMeter(aspect);
    for (let i = 0; i < n; i++) {
      const t = Math.min(i / SAMPLE_FPS, duration - 0.001);
      if (Math.abs(video.currentTime - t) > 1e-4) {
        const seeked = once(video, "seeked");
        video.currentTime = t;
        await seeked;
      }
      freeze.add(video);
      const result = model.detectForVideo(video, Math.round((i * 1000) / SAMPLE_FPS) + 1);
      const lms = result.landmarks[0];
      frames.push(
        MEDIAPIPE_INDEX.map((idx) => {
          const lm = lms?.[idx];
          return lm ? [round(lm.x * aspect), round(lm.y), round(lm.visibility ?? 1)] : [0, 0, 0];
        }),
      );
      const seen = lms ? MEDIAPIPE_INDEX.filter((idx) => (lms[idx]?.visibility ?? 0) >= 0.5).length : 0;
      if (seen > best.seen) {
        best = { seen, frame: i };
        canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
      }
      if (i % 5 === 0) onProgress?.(i / n);
    }
    onProgress?.(1);
    const snapshot = best.frame >= 0 ? { url: canvas.toDataURL("image/jpeg", 0.8), frame: best.frame } : null;
    return { fps: SAMPLE_FPS, aspect, frames, model: POSE_MODEL, snapshot, ...freeze.result(SAMPLE_FPS) };
  } finally {
    model.close();
    video.removeAttribute("src");
    video.load();
    URL.revokeObjectURL(url);
  }
}

const round = (v: number) => Math.round(v * 10000) / 10000;

/** Phone and WhatsApp videos drop frames: seeking 1/30 s ahead then lands on the same
 *  picture. A 24-pixel-wide grey thumbnail is enough to tell. */
class FreezeMeter {
  private ctx: CanvasRenderingContext2D | null;
  private last: Uint8ClampedArray | null = null;
  private run = 0;
  private runs: number[] = [];
  constructor(aspect: number, private w = 24, private h = Math.max(8, Math.round(24 / aspect))) {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    this.ctx = c.getContext("2d", { willReadFrequently: true });
  }
  add(video: HTMLVideoElement) {
    if (!this.ctx) return;
    this.ctx.drawImage(video, 0, 0, this.w, this.h);
    const px = this.ctx.getImageData(0, 0, this.w, this.h).data;
    let same = this.last !== null;
    for (let k = 0; same && k < px.length; k += 4) same = Math.abs(px[k] - this.last![k]) + Math.abs(px[k + 1] - this.last![k + 1]) <= 2;
    if (same) this.run++;
    else { if (this.run >= 2) this.runs.push(this.run); this.run = 0; }
    this.last = px;
  }
  /** Runs of 2+ repeated frames (a single repeat is ordinary 29.97 vs 30 fps jitter). */
  result(fps: number) {
    const runs = this.run >= 2 ? [...this.runs, this.run] : this.runs;
    return {
      freeze_longest: round(Math.max(0, ...runs) / fps),
      freeze_total: round(runs.reduce((a, b) => a + b, 0) / fps),
    };
  }
}
