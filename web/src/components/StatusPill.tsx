import type { ClipStatus } from "@/lib/types";

const LABEL: Record<ClipStatus, string> = {
  pending_upload: "uploading",
  queued: "queued",
  processing: "indexing",
  ready: "indexed",
  rejected: "rejected",
  failed: "failed",
};

export function StatusPill({ status }: { status: ClipStatus }) {
  return <span className={`pill ${status}`}><span className="dot" />{LABEL[status]}</span>;
}
