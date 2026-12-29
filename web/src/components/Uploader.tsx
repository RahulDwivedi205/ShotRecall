"use client";

import { useState } from "react";
import { api, sha256Hex } from "@/lib/api";
import { extractPose } from "@/lib/extractPose";
import type { Clip } from "@/lib/types";

type Item = { name: string; state: string; error?: boolean };

type BlobUpload = { pathname: string; exp: number; sig: string; max_bytes: number };
type Created = { clip: Clip; duplicate: boolean; upload_url: string | null; blob_upload?: BlobUpload };

/**
 * Hash -> create the clip -> send the video. Duplicates are recognised by content.
 * Server mode: PUT the file to the API, a worker reads the poses.
 * Browser mode (hosted): read the poses here, put the video in private Blob storage,
 * then send the pose track to the API, which indexes it straight away.
 */
export function Uploader({ sessionId, onDone }: { sessionId: string; onDone: () => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [over, setOver] = useState(false);
  const [stroke, setStroke] = useState("");

  async function upload(files: FileList | File[]) {
    const list = Array.from(files);
    setItems(list.map((f) => ({ name: f.name, state: "hashing…" })));
    for (let i = 0; i < list.length; i++) {
      const f = list[i];
      const update = (state: string, error = false) =>
        setItems((prev) => prev.map((it, k) => (k === i ? { ...it, state, error } : it)));
      try {
        const sha256 = await sha256Hex(f);
        const r = await api<Created>(`/sessions/${sessionId}/clips`, {
          method: "POST",
          body: JSON.stringify({ title: f.name.replace(/\.[^.]+$/, ""), sha256, size_bytes: f.size, filename: f.name, stroke_tag: stroke || null }),
        });
        if (r.duplicate) {
          update(`already uploaded as "${r.clip.title}"`);
          continue;
        }
        if (r.blob_upload) {
          await viaBrowser(f, r.clip, r.blob_upload, update);
          continue;
        }
        if (!r.upload_url) throw new Error("The server did not return an upload link.");
        update("uploading…");
        const put = await fetch(r.upload_url, { method: "PUT", body: f });
        if (!put.ok) throw new Error((await put.json().catch(() => ({}))).detail ?? put.statusText);
        update("queued for indexing");
      } catch (e) {
        update((e as Error).message, true);
      }
    }
    onDone();
  }

  async function viaBrowser(f: File, clip: Clip, b: BlobUpload, update: (s: string, e?: boolean) => void) {
    update("loading the pose model…");
    const pose = await extractPose(f, (x) => update(`reading poses ${Math.round(x * 100)}%`));
    update("uploading video…");
    const { upload } = await import("@vercel/blob/client");
    await upload(b.pathname, f, {
      access: "private",
      handleUploadUrl: "/blob/upload",
      clientPayload: JSON.stringify({ exp: b.exp, sig: b.sig, max_bytes: b.max_bytes }),
      contentType: f.type || "video/mp4",
      multipart: f.size > 20 * 1024 * 1024,
      onUploadProgress: ({ percentage }) => update(`uploading video ${Math.round(percentage)}%`),
    });
    update("indexing…");
    const done = await api<Clip>(`/clips/${clip.id}/pose`, { method: "POST", body: JSON.stringify(pose) });
    if (done.status === "ready") update("indexed");
    else update(done.error ?? "could not be indexed", true);
  }

  return (
    <div
      className={`dropzone ${over ? "over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}
    >
      <p style={{ margin: "0 0 10px" }}><strong>Drop short side-on clips here</strong>, one stroke per clip, whole batter in frame.</p>
      <div className="btn-row" style={{ justifyContent: "center" }}>
        <select className="input" style={{ width: "auto" }} value={stroke} onChange={(e) => setStroke(e.target.value)} aria-label="Stroke tag">
          <option value="">Stroke tag (optional)</option>
          <option value="drive">Drive</option>
          <option value="pull">Pull</option>
          <option value="defence">Defence</option>
          <option value="other">Other</option>
        </select>
        <label className="btn small">
          Choose videos
          <input type="file" accept="video/*" multiple hidden onChange={(e) => e.target.files && upload(e.target.files)} />
        </label>
      </div>
      <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>The stroke tag is only used to measure search quality. The search never sees it.</p>
      {items.length > 0 && (
        <ul style={{ textAlign: "left", margin: "14px 0 0", paddingLeft: 18 }}>
          {items.map((it) => (
            <li key={it.name} style={{ color: it.error ? "var(--red)" : undefined }}>{it.name}: {it.state}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
