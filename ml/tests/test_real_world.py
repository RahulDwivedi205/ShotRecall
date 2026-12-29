"""Failure modes first seen in real nets footage (docs/real-clips.md), rebuilt synthetically."""

import numpy as np

from shotrecall_ml.features import extract_features
from shotrecall_ml.segment import main_segment
from shotrecall_ml.skeleton import J


def _clip(dataset, stroke="drive"):
    tracks, metas = dataset
    m = next(m for m in metas if m.stroke == stroke and not m.mishit and m.failure is None)
    return tracks[m.clip_id].copy(), m.fps


def test_a_ghost_on_the_kit_bags_is_cut_away(dataset):
    """The camera drops to the bags and MediaPipe draws a tiny jittery 'person' there."""
    track, fps = _clip(dataset)
    T = len(track)
    rng = np.random.default_rng(1)
    ghost = np.zeros((60, track.shape[1], 3), np.float32)
    ghost[..., 0] = 1.4 + rng.normal(0, 0.02, (60, track.shape[1]))  # far to one side
    ghost[..., 1] = 0.9 + rng.normal(0, 0.02, (60, track.shape[1]))  # small, near the bottom
    ghost[..., 2] = rng.uniform(0.5, 0.9, (60, track.shape[1]))
    standing = np.repeat(track[-1:], 40, axis=0)  # the batter waiting afterwards
    messy = np.concatenate([track, ghost, standing])

    seg = main_segment(messy, fps)
    assert (seg.start, seg.end) == (0, T) and seg.breaks == 2

    clean = extract_features("clean", track, fps)
    trimmed = extract_features("messy", messy, fps)
    assert trimmed.quality.usable and trimmed.quality.segment == (0, T)
    assert trimmed.events.plant_frame == clean.events.plant_frame
    assert np.allclose(np.nan_to_num(trimmed.path), np.nan_to_num(clean.path), atol=1e-6)


def test_a_steady_clip_is_left_alone(dataset):
    track, fps = _clip(dataset)
    seg = main_segment(track, fps)
    assert (seg.start, seg.end, seg.breaks) == (0, len(track), 0)
    assert extract_features("x", track, fps).quality.segment is None


def test_front_wrist_hidden_in_the_follow_through_is_still_usable(dataset):
    """Pull shots: the front arm disappears behind the body for half the clip."""
    track, fps = _clip(dataset, "pull")
    hide = np.arange(len(track)) >= len(track) // 2
    track[hide, J["l_wrist"], 2] = 0.0
    assert extract_features("pull", track, fps).quality.usable

    track[:, J["r_wrist"], 2] = 0.0  # but not with both hands gone
    q = extract_features("pull", track, fps).quality
    assert not q.usable and "back wrist" in q.problems[0]
