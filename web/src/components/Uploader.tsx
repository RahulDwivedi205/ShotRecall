"use client";

import { useEffect, useState } from "react";
import { api, sha256Hex } from "@/lib/api";
import { extractPose, type Snapshot } from "@/lib/extractPose";
import type { Clip } from "@/lib/types";
import { CaptureGuide } from "./CaptureGuide";
import { PrecheckCard, type Precheck } from "./PrecheckCard";

type Checked = { check: Precheck; snapshot: Snapshot | null; frames: number[][][]; aspect: number };
type Item = { name: string; state: string; error?: boolean; checked?: Checked };

type BlobUpload = { pathname: string; exp: number; sig: string; max_bytes: number };
type Created = { clip: Clip; duplicate: boolean; upload_url: string | null; blob_upload?: BlobUpload };

const GUIDE_SEEN = "shotrecall.captureGuide.v1";

/**
 * Upload clips into one session. Duplicates are recognised by content.
 *
 * Server mode (local, Docker): hash -> create the clip -> PUT the file; a worker reads the poses.
 * Browser mode (hosted): read the poses here -> pre-check them against the server's quality
 * gate -> only if usable, create the clip, put the video in private Blob storage and send the
 * pose track, which is indexed at once. Clips the search can't use are never uploaded.
 */
export function Uploader({ sessionId, mode, onDone }: { sessionId: string; mode: "server" | "browser"; onDone: () => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [over, setOver] = useState(false);
  const [stroke, setStroke] = useState("");
  const [guide, setGuide] = useState(false);

  useEffect(() => setGuide(!localStorage.getItem(GUIDE_SEEN)), []);

  function closeGuide() {
    localStorage.setItem(GUIDE_SEEN, "1");
    setGuide(false);
  }

  async function upload(files: FileList | File[]) {
    const list = Array.from(files);
    setItems(list.map((f) => ({ name: f.name, state: "waiting…" })));
    for (let i = 0; i < list.length; i++) {
      const f = list[i];
      const set = (patch: Partial<Item>) => setItems((prev) => prev.map((it, k) => (k === i ? { ...it, ...patch } : it)));
      const update = (state: string, error = false) => set({ state, error });
      try {
        update("hashing…");
        const sha256 = await sha256Hex(f);
        if (mode === "browser") await viaBrowser(f, sha256, set, update);
        else await viaServer(f, sha256, update);
      } catch (e) {
        update((e as Error).message, true);
      }
    }
    onDone();
  }

  function create(f: File, sha256: string) {
    return api<Created>(`/sessions/${sessionId}/clips`, {
      method: "POST",
      body: JSON.stringify({ title: f.name.replace(/\.[^.]+$/, ""), sha256, size_bytes: f.size, filename: f.name, stroke_tag: stroke || null }),
    });
  }

  async function viaServer(f: File, sha256: string, update: (s: string, e?: boolean) => void) {
    const r = await create(f, sha256);
    if (r.duplicate) return update(`already uploaded as "${r.clip.title}"`);
    if (!r.upload_url) throw new Error("The server did not return an upload link.");
    update("uploading…");
    const put = await fetch(r.upload_url, { method: "PUT", body: f });
    if (!put.ok) throw new Error((await put.json().catch(() => ({}))).detail ?? put.statusText);
    update("queued for indexing");
  }

  async function viaBrowser(f: File, sha256: string, set: (p: Partial<Item>) => void, update: (s: string, e?: boolean) => void) {
    update("loading the pose model…");
    const { snapshot, ...pose } = await extractPose(f, (x) => update(`reading poses ${Math.round(x * 100)}%`));
    update("checking the clip…");
    const check = await api<Precheck>(`/clips/precheck?session_id=${sessionId}`, { method: "POST", body: JSON.stringify(pose) });
    const checked = { check, snapshot, frames: pose.frames, aspect: pose.aspect };
    if (!check.usable) return set({ state: "not uploaded", error: true, checked });

    const r = await create(f, sha256);
    if (r.duplicate) return update(`already uploaded as "${r.clip.title}"`);
    if (!r.blob_upload) throw new Error("The server did not return an upload link.");
    const b = r.blob_upload;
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
    const done = await api<Clip>(`/clips/${r.clip.id}/pose`, { method: "POST", body: JSON.stringify(pose) });
    if (done.status === "ready") set({ state: "indexed", checked: { ...checked, check: { ...check, usable: true } } });
    else set({ state: done.error ?? "could not be indexed", error: true, checked });
  }

  if (guide) return <CaptureGuide onClose={closeGuide} />;

  return (
    <div
      className={`dropzone ${over ? "over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}
    >
      <p style={{ margin: "0 0 10px" }}>
        <strong>Drop short side-on clips here</strong>, one stroke per clip, whole batter in frame.{" "}
        <button className="linkish" onClick={() => setGuide(true)}>How to film</button>
      </p>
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
      <p className="muted" style={{ fontSize: 13, margin: "10px 0 0" }}>
        {mode === "browser"
          ? "Your browser reads the poses first, so clips the search can't use are never uploaded. "
          : ""}
        The stroke tag is only used to measure search quality. The search never sees it.
      </p>
      {items.length > 0 && (
        <div style={{ textAlign: "left", marginTop: 14 }}>
          {items.map((it, k) =>
            it.checked && (it.state === "indexed" || it.state === "not uploaded") ? (
              <PrecheckCard key={k} name={it.name} check={it.checked.check} snapshot={it.checked.snapshot}
                frames={it.checked.frames} aspect={it.checked.aspect} />
            ) : (
              <p key={k} style={{ margin: "4px 0", color: it.error ? "var(--red)" : undefined }}>{it.name}: {it.state}</p>
            ),
          )}
        </div>
      )}
    </div>
  );
}
