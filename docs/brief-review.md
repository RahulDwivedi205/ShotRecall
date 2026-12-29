# Review of the project brief, and what changed

The brief (ShotRecall project proposal, 30 Dec 2026) was the starting point. These are the changes made while building it, and why.

## Changes to what gets built

| # | Change | Why |
|---|---|---|
| 1 | **Synthetic pose generator** (`ml/shotrecall_ml/synthetic.py`): 5 batters × 3 sessions × 12 clips, with mishits, tempo changes, hidden joints, a left-hander, both camera sides and planted quality failures. | The demo and the evaluation both need 180 labelled clips before any footage exists. The pipeline, UI and protocol can now be built and tested from day one. Real clips replace it with no code change. Always labelled synthetic. |
| 2 | **Handedness and camera-side normalisation.** Left-handers are mirrored and their sides swapped so `l_*` always means the front side. | A left-hander's cover drive is the mirror image of a right-hander's. The brief didn't cover this. |
| 3 | **Automatic foot-plant detection with manual correction.** | Synced playback needs a plant frame on every clip, not just the labelled ones. Hand-marking doesn't scale. |
| 4 | **Pose-quality gate at upload** with a fix-it message ("front wrist hidden in 40% of frames. Film side-on…"). | The brief's own evidence: reviewers struggled when the camera angle hid key details. Bad clips are rejected openly instead of silently giving bad matches. |
| 5 | **"Not relevant" and "Useful" become training pairs** for the ranker (`python -m shotrecall_api.train`). It is kept only if its held-out AUC on feedback beats method B's, using grouped cross-validation over query clips. | The brief's method C needs labelled pairs, including confusing same-stroke pairs. User feedback provides exactly those. |
| 6 | **Postgres as the job queue** (`FOR UPDATE SKIP LOCKED`) instead of Redis. Uploads are identified by their SHA-256 hash. | One less service. Retries are safe, and a duplicate upload maps to the existing clip. |
| 7 | **HMAC-signed upload and media URLs** behind a storage interface. | Private by default and works locally without a cloud account. S3/R2 is a drop-in. |
| 8 | **Review links show skeletons only by default.** Only a hash of the token is stored. | More private: a coach sees the movement, not the person's face. Lighter on a phone. |

## Changes to the evaluation

* Added **MRR** next to Precision@5 and coach@3, and a **random same-tag baseline** (as the brief asks).
* The report counts **queries that have any coach-approved candidate**. Without this, coach@3 looks lower than the methods deserve.
* **Leave-one-batter-out** retraining for the held-out-batter split.
* The ranker is kept **only if it beats B**. On the synthetic data it doesn't, so B stays the default and C is marked experimental in the UI.
* Failure cases and rejected clips are written to `docs/evaluation/results.md` automatically.

## Stated limitations

* **The bat is not tracked.** MediaPipe finds body joints. The wrist path stands in for the bat swing.
* The coach labels on synthetic data are a stand-in rule (same stroke, like-for-like outcome, stride within 0.15 torso lengths). Real coach labels come from the pilot.
* Time to find three clips needs the timed user test. The **pilot page** (`/pilot`) times each player's usual way against ShotRecall, alternates which comes first, tracks the 7-day return and applies the 3-of-5 decision rule. The app also measures search-to-third-comparison time from its own events.

## Timeline

Building the web UI on synthetic data in weeks 2–3, before real uploads, lowers the risk of the 6-week plan at 12–15 h/week.
