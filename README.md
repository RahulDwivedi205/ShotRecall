# ShotRecall

[![ci](https://github.com/RahulDwivedi205/ShotRecall/actions/workflows/ci.yml/badge.svg)](https://github.com/RahulDwivedi205/ShotRecall/actions/workflows/ci.yml)

**Pick a shot. Find your five closest swings.**

A search engine for cricket practice videos. A batter picks one clip, ShotRecall finds the most similar movements from earlier sessions, and the batter sends a synchronised comparison to a coach.

**[Live demo → shotrecall-web.vercel.app](https://shotrecall-web.vercel.app)**: one click, no sign-up. Try it as a batter or as a coach.

![Open the demo, see the five closest swings, compare two synced at the foot plant](docs/demo.gif)

> **About the data.** Search quality is **evaluated on synthetic data**: 180 generated pose tracks from 5 batters with known ground truth, which is also what the demo shows. It was then **smoke-tested on 7 real nets clips** from a phone. That exposed four problems the synthetic data never had, which are now fixed ([docs/real-clips.md](docs/real-clips.md)). Accuracy on real players isn't measured yet; that is what [the pilot](docs/pilot.md) is for. See also [the evaluation](docs/evaluation/results.md) and [what changed from the brief](docs/brief-review.md).

**Stack:** Python · FastAPI · MediaPipe (server and in-browser WebAssembly) · NumPy DTW · SQLAlchemy · PostgreSQL (Neon) · Next.js 16 · React 19 · TypeScript · Vercel Blob · GitHub Actions

## The 45-second demo

1. **Choose a clip.** *Open the demo* lands on a preloaded drive and shows the five closest clips from other sessions, each with a date and a preview.
2. **Compare two swings.** Scrub both together, synced at the front-foot landing (motion sync, using DTW). Switch to *real time* to see whether the tempo changed. If the sync is off, correct it frame by frame.
3. **Close the loop.** Mark a match as not relevant, pin a note to a frame, then open the read-only review link as a teammate.

| Compare, synced at the foot plant | Five closest swings | Coach's players |
|---|---|---|
| ![Compare](docs/screenshots/3-compare.png) | ![Search](docs/screenshots/2-search.png) | ![Coach dashboard](docs/screenshots/8-coach.png) |

## How it searches

| Method | What it does | Status |
|---|---|---|
| A · Mean pose | Hip-centred, torso-scaled average pose, compared by cosine distance | Baseline |
| **B · Joint paths** | Masked multivariate DTW over the wrist, knee, ankle and shoulder paths, so the same movement at a different speed still matches. Hidden joints are ignored, not penalised | **Default** |
| C · Trained ranker | Regularised logistic regression on per-joint path distances, angle differences and the speed ratio | Kept only if it beats B (on synthetic data it does not) |

Before search, every track is **canonicalised**: left-handers are mirrored, the camera side is normalised, and the origin is the stance hip with one unit = one torso length. A **quality gate** rejects clips where the wrists or ankles are hidden, with a message saying how to re-film. The **foot plant** is detected automatically and can be corrected by hand. The bat itself is not tracked: the wrist path stands in for it.

### Results on synthetic data (held-out session 3)

| Method | Same stroke in top 5 | Coach-approved in top 3 | MRR |
|---|---|---|---|
| Random clips with the same stroke tag | 100% | 61% | 0.46 |
| A · Mean pose | 96% | 85% | 0.68 |
| **B · Joint paths** | 95% | **88%** | **0.83** |
| C · Trained ranker | 95% | 88% | 0.79 |

Only 52 of the 59 queries have *any* coach-approved clip to find (88%), so B finds one in the top three whenever one exists. Reproduce with `shotrecall eval`. Held-out-batter results, the breakdown by stroke and batter, and the rejected clips are in [docs/evaluation/results.md](docs/evaluation/results.md).

### First real clips

Seven real nets clips (portrait, hand-held, through netting, sent over WhatsApp) broke four assumptions the synthetic data never tested: the camera swinging to the kit bags mid-clip, dropped frames, the camera following the ball, and a first upload having no other session to search. What changed, and what is still open, is in [docs/real-clips.md](docs/real-clips.md). The synthetic benchmark above didn't move.

### Learning from feedback

"Useful" and "Not relevant" clicks are stored as labelled pairs. `python -m shotrecall_api.train` retrains ranker C on them (with the synthetic coach pairs as a prior). The new ranker is kept only if its held-out AUC beats method B's, using grouped cross-validation so pairs from one query never appear on both sides of a split.

### The pilot

The brief's first milestone is a manual pilot, not a model. The **Pilot** page times each teammate finding three comparable clips their usual way and with ShotRecall, alternating the order. It records whether each player returns with new footage within 7 days and applies the decision rule: fewer than 3 of 5 returning means interview before adding features. See [docs/pilot.md](docs/pilot.md).

## Architecture

```
web/   Next.js 16 + TypeScript   library, uploads, search, synced compare, notes, review links
api/   FastAPI + worker          signed uploads, Postgres job queue, FFmpeg + MediaPipe, search
ml/    shotrecall_ml (numpy)     canonicalisation, quality gate, events, methods A/B/C, eval, CLI
```

Details: [docs/architecture.md](docs/architecture.md). Pilot protocol: [docs/pilot.md](docs/pilot.md).

## Run it locally

Requirements: Python 3.12 and Node 22. FFmpeg is optional (used for transcoding real uploads).

```bash
# 1. Python environment
python3.12 -m venv .venv && source .venv/bin/activate
pip install numpy scikit-learn fastapi "uvicorn[standard]" sqlalchemy "psycopg[binary]" \
            pydantic-settings httpx pytest mediapipe opencv-python-headless
export PYTHONPATH=$PWD/ml:$PWD/api

# 2. Seed the demo account (36 synthetic clips) and start the API and worker
python -m shotrecall_api.seed
uvicorn shotrecall_api.main:app --port 8000 &
python -m shotrecall_api.worker &

# 3. Web app
cd web && npm install && npm run dev
```

Open <http://localhost:3000> and click **Open the demo**. Or try the hosted version at <https://shotrecall-web.vercel.app>. SQLite is the default database. Set `SHOTRECALL_DATABASE_URL` to use Postgres.

With Docker (Postgres, API, worker and web):

```bash
docker compose -f infra/compose.yaml up --build
docker compose -f infra/compose.yaml exec api python -m shotrecall_api.seed
```

The container image includes FFmpeg and MediaPipe. Real uploads are transcoded, pose-extracted and quality-gated in the worker.

## Coaches and players

Accounts are **players** (their own library) or **coaches**. A coach creates an invite link on **Players** and sends it to the squad; each player opens it and accepts, and nothing is shared until they do. A coach can then watch, search and compare that player's clips, pin notes (the player sees them under *Latest from your coach*) and upload clips they filmed into the player's sessions. Only the player deletes clips or makes share links, and either side can end the link at any time. Comparisons belong to the batter, so coach and player write in the same place. Try it with **Try it as a coach** on the home page (the demo coach coaches the demo batter).

## Filming guide and pre-upload check

Before a user's first upload the uploader shows a one-screen guide: side-on and level with the crease, whole batter in frame at about half its height, steady (don't follow the ball), one stroke per clip, and the original file rather than a WhatsApp copy. On the hosted site the browser reads the poses first and runs them through the server's own quality gate (`POST /clips/precheck`), plus filming advice from `shotrecall_ml/capture.py` (batter too small, cut off at the edges, tracking jumping to something else, dropped frames, too long). A clip the search couldn't use is never uploaded: the user sees a snapshot of what the camera saw, with the detected skeleton, and how to fix it.

## Deployed on Vercel

| | URL | Vercel project |
|---|---|---|
| Web app | <https://shotrecall-web.vercel.app> | `shotrecall-web` (root `web/`, Next.js) |
| API | <https://shotrecall-api.vercel.app> | `shotrecall-api` (repo root, `vercel_app.py`, Python) |

The API runs in **serverless mode**: Postgres on Neon (Vercel Marketplace, free plan) holds the data and the pose tracks, because functions have no persistent disk.

**Uploads on the hosted site** work without a worker. The browser runs MediaPipe itself (`web/src/lib/extractPose.ts`: the same lite model and 13 joints as the server path), the video goes straight from the browser into a private Vercel Blob store, and the API receives only the pose track and indexes it at once. Playback links are signed by the API and checked by the web app, which redirects to a Blob URL that expires after 10 minutes. Deleting a clip deletes its video. On two public match clips, browser and server poses differed by a median of 0.2% of the frame height. The shared demo account can't upload, because every visitor sees it.

| | Local / Docker | Vercel |
|---|---|---|
| Who reads the poses | worker (Python MediaPipe) | the uploader's browser (MediaPipe web) |
| Where videos live | `data/storage` | private Vercel Blob store `shotrecall-videos` |
| Setting | `SHOTRECALL_UPLOAD_MODE=server` | `SHOTRECALL_UPLOAD_MODE=browser` (default on Vercel) |

Environment variables: `SHOTRECALL_SECRET_KEY` (required, and the **same value on both projects**: the web app checks the API's upload and playback signatures with it), `SHOTRECALL_WEB_ORIGIN`, `SHOTRECALL_PUBLIC_API_URL` and `DATABASE_URL` (set by the Neon integration) on the API project; `NEXT_PUBLIC_API_URL` and `BLOB_READ_WRITE_TOKEN` (set by the Blob store) on the web project.

```bash
npx vercel deploy --prod                 # API, from the repository root
cd web && npx vercel deploy --prod       # web app
# (re)seed the hosted demo: pull the env, then
SHOTRECALL_DATABASE_URL=$DATABASE_URL SHOTRECALL_STORAGE_BACKEND=database python -m shotrecall_api.seed
```

## Command line

```bash
python -m shotrecall_ml.cli generate                       # write the synthetic dataset
python -m shotrecall_ml.cli search --clip P1-S3-C01 -k 5   # review the top five in the terminal
python -m shotrecall_ml.cli eval                           # full protocol -> docs/evaluation/
```

## Tests

```bash
pytest -q ml/tests api/tests    # 58 tests: normalisation, DTW, events, search, uploads, links, deletion, retraining, pilot, coaching, real-clip failure modes
cd web && npm run build         # type-check and build
```

## Limitations

* Demo and evaluation data are synthetic. Real accuracy comes from the pilot (5 players × 3 sessions × 12 clips). The first seven real clips were a smoke test: they led to trimming tracking jumps, using real frame timestamps, a stroke-bounded foot plant and retuned filming advice. See [docs/real-clips.md](docs/real-clips.md).
* On a hand-held camera the foot plant can run about 0.2 s late, because camera movement looks like foot movement. Coaches can correct it by hand.
* One batter per frame, short side-on clips, a single phone camera. There is no ball tracking, technique score or live streaming.
* The bat isn't tracked. Coach labels on synthetic data are a stand-in rule.
