export type User = { id: string; email: string; name: string; handedness: "L" | "R"; role?: "player" | "coach"; demo?: boolean };

export type Session = {
  id: string;
  label: string;
  recorded_on: string;
  camera_label: string;
  clip_count: number;
  status_counts: Record<string, number>;
};

export type ClipStatus = "pending_upload" | "queued" | "processing" | "ready" | "rejected" | "failed";

export type Clip = {
  id: string;
  owner_id?: string;
  title: string;
  status: ClipStatus;
  session: { id: string; label: string; recorded_on: string } | null;
  stroke_tag: string | null;
  fps: number | null;
  n_frames: number | null;
  aspect: number | null;
  quality: {
    usable: boolean;
    visibility: Record<string, number>;
    problems: string[];
    advice?: { code: string; message: string }[];
  } | null;
  events: {
    plant_frame: number | null;
    plant_detected: number | null;
    plant_corrected: boolean;
    plant_side?: "front" | "back" | null;
    active_start?: number;
    active_end?: number;
  };
  error: string | null;
  synthetic: boolean;
  model_version: string | null;
  video_url: string | null;
};

export type Pose = {
  fps: number;
  aspect: number;
  joints: string[];
  bones: [number, number][];
  frames: number[][][]; // [frame][joint][x, y, visibility]
};

export type Method = { id: "A" | "B" | "C"; label: string; detail: string; default?: boolean; retained?: boolean; reason?: string };

export type SearchResult = { rank: number; distance: number; marked_useful: boolean; clip: Clip };

export type SearchResponse = {
  query: Clip;
  method: string;
  /** "same_session" until the batter has a second session with indexed clips. */
  scope: "other_sessions" | "same_session";
  searched: number;
  hidden_as_irrelevant: number;
  results: SearchResult[];
};

export type Note = { id: string; clip_id: string; frame: number; body: string; author?: string | null; mine?: boolean };

export type Comparison = {
  id: string;
  method: string;
  sync_offset: number;
  query: Clip;
  match: Clip;
  alignment: [number, number][];
  notes: Note[];
  read_only?: boolean;
  owner_id?: string;
  is_owner?: boolean;
  expires_at?: string;
};

export type ReviewLink = { id: string; url: string | null; show_video: boolean; expires_at: string; revoked: boolean };
