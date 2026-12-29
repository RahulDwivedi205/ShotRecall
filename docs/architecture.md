# Architecture

```
 web (Next.js, :3000)  ──HTTP──▶  api (FastAPI, :8000)  ──SQL──▶  Postgres / SQLite
                                   │   ▲                              ▲
              signed PUT / GET ────┘   │ jobs table (SKIP LOCKED)     │
                                   storage (private)  ◀── worker ─────┘
                                   videos/ poses/         FFmpeg → MediaPipe → shotrecall_ml
```

## Packages

| Path | What it does |
|---|---|
| `ml/shotrecall_ml` | Pure-numpy core: skeleton, canonicalisation, quality gate, foot-plant detection, features, methods A/B/C, synthetic data, evaluation, CLI. |
| `api/shotrecall_api` | HTTP API, job queue, worker, MediaPipe/FFmpeg pipeline, demo seed. |
| `web/` | Library, search, synced comparison, frame notes, review links, evaluation page. |

## Indexing a clip

1. The browser hashes the file (SHA-256) and asks `POST /sessions/{id}/clips` for an upload URL. A known hash returns the existing clip, so duplicates are never stored twice.
2. The browser `PUT`s the file to the signed URL. The API checks the hash and size, then enqueues one `index` job (never two open jobs per clip).
3. The worker claims the job, transcodes it to H.264 30 fps at most 720p (if FFmpeg is installed), runs the MediaPipe Pose Landmarker (lite) in VIDEO mode and stores a `(T, 13, 3)` track.
4. `shotrecall_ml` canonicalises the track, gates its quality and detects the active window and the foot plant. The clip becomes `ready` or `rejected` (with a message), and the model version is recorded.
5. A failure retries with exponential backoff up to 3 attempts. Retries overwrite the same derived files.

## Search

`GET /clips/{id}/similar?method=B` ranks the batter's own **ready** clips from **other sessions**. It excludes the query, duplicates of its file and anything marked not relevant for it. Features are cached in memory per clip and model version.

## Privacy

* Videos and poses are private. Media is served through URLs that expire after 1 hour, and uploads through URLs that expire after 15 minutes.
* Review links expire (1–30 days), can be revoked, and store only a SHA-256 of the token.
* Deleting a clip deletes its video, playback file, pose track, feedback, comparisons and notes.
