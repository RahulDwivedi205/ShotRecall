import collections

import numpy as np

from shotrecall_ml import synthetic


def test_dataset_matches_the_brief(dataset):
    tracks, metas = dataset
    assert len(metas) == 180
    assert collections.Counter(m.stroke for m in metas) == {"drive": 60, "pull": 60, "defence": 60}
    assert {m.player_id for m in metas} == {"P1", "P2", "P3", "P4", "P5"}
    assert all(tracks[m.clip_id].shape == (m.n_frames, 13, 3) for m in metas)


def test_generation_is_deterministic():
    a, _ = synthetic.generate(seed=3, players=1, sessions=1)
    b, _ = synthetic.generate(seed=3, players=1, sessions=1)
    assert all(np.array_equal(a[k], b[k]) for k in a)


def test_coach_label_needs_same_stroke(dataset):
    _, metas = dataset
    drive = next(m for m in metas if m.stroke == "drive")
    pull = next(m for m in metas if m.stroke == "pull")
    assert synthetic.coach_useful(drive, drive)
    assert not synthetic.coach_useful(drive, pull)
