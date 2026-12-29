# ShotRecall evaluation

> **Synthetic data.** These numbers come from generated pose tracks, not real players. They show that the pipeline and the protocol work; they say nothing yet about real footage.

180 clips from 5 batters; 5 failed the pose-quality gate; 59 session-3 queries, each searched against the same batter's sessions 1-2; only 52 of them have any coach-approved clip to find, which caps coach@3 for every method.

## Held-out session

| Method | P@5 same stroke | Coach-approved in top 3 | MRR |
|---|---|---|---|
| Random same-tag clips | 100% | 61% | 0.46 |
| A  Mean pose (cosine) | 96% | 85% | 0.68 |
| B  Joint paths (DTW) | 95% | 88% | 0.83 |
| C  Trained ranker | 95% | 88% | 0.79 |

## Held-out batter (ranker retrained without the query's batter)

| Method | P@5 same stroke | Coach-approved in top 3 | MRR |
|---|---|---|---|
| Random same-tag clips | 100% | 61% | 0.46 |
| A  Mean pose (cosine) | 96% | 85% | 0.68 |
| B  Joint paths (DTW) | 95% | 88% | 0.83 |
| C  Trained ranker | 95% | 88% | 0.78 |

**Ranker C not retained**: coach@3 0.881 vs B 0.881, MRR 0.791 vs B 0.828, P@5 0.946 vs B 0.946. Trained on 1344 cross-session pairs (132 positive).

## Errors by stroke and batter (method B)

| Group | P@5 | Coach@3 | MRR | Queries |
|---|---|---|---|---|
| defence | 98% | 84% | 0.76 | 19 |
| drive | 86% | 90% | 0.87 | 20 |
| pull | 100% | 90% | 0.85 | 20 |
| P1 | 95% | 83% | 0.71 | 12 |
| P2 | 100% | 100% | 0.95 | 11 |
| P3 | 100% | 100% | 0.94 | 12 |
| P4 | 87% | 67% | 0.67 | 12 |
| P5 | 92% | 92% | 0.88 | 12 |

## Where method B was wrong (13 queries with an unhelpful top result)

- `P1-S3-C01` (drive) → `P1-S2-C10` (drive): footwork differs by 0.25 torso lengths
- `P1-S3-C02` (pull) → `P1-S2-C01` (pull): footwork differs by 0.16 torso lengths
- `P1-S3-C05` (defence) → `P1-S1-C07` (defence): footwork differs by 0.19 torso lengths
- `P1-S3-C08` (defence) → `P1-S1-C07` (defence): footwork differs by 0.19 torso lengths
- `P1-S3-C12` (pull, mishit) → `P1-S1-C08` (pull): footwork differs by 0.12 torso lengths
- `P2-S3-C02` (defence) → `P2-S2-C09` (defence): footwork differs by 0.22 torso lengths
- `P3-S3-C01` (drive) → `P3-S1-C09` (drive): footwork differs by 0.15 torso lengths
- `P4-S3-C03` (defence, mishit) → `P4-S1-C03` (defence, mishit): footwork differs by 0.24 torso lengths
- `P4-S3-C04` (defence, mishit) → `P4-S1-C03` (defence, mishit): footwork differs by 0.29 torso lengths
- `P4-S3-C07` (pull) → `P4-S1-C02` (pull): footwork differs by 0.36 torso lengths
- `P4-S3-C12` (drive, mishit) → `P4-S1-C03` (defence, mishit): different stroke
- `P5-S3-C05` (defence) → `P5-S1-C08` (defence): footwork differs by 0.32 torso lengths
- `P5-S3-C12` (pull) → `P5-S2-C09` (pull): footwork differs by 0.16 torso lengths

## Clips rejected by the quality gate

- `P2-S3-C01`: front ankle, back ankle hidden in 83% of frames. Film side-on with the whole batter in frame.
- `P3-S2-C09`: front ankle, back ankle hidden in 86% of frames. Film side-on with the whole batter in frame.
- `P3-S2-C11`: front wrist, back wrist hidden in 100% of frames. Film side-on with the whole batter in frame.
- `P4-S1-C06`: front wrist, back wrist hidden in 100% of frames. Film side-on with the whole batter in frame.
- `P5-S2-C07`: front wrist, back wrist hidden in 100% of frames. Film side-on with the whole batter in frame.

Time to find three clips vs manual search: pending: measured in the pilot (see docs/pilot.md).
