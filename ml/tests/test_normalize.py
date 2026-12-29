import numpy as np

from shotrecall_ml.normalize import _SWAP, canonicalize


def _mirror(track, width=16 / 9):
    out = track.copy()
    out[:, :, 0] = width - out[:, :, 0]
    return out


def test_camera_side_does_not_change_canonical_pose(dataset):
    tracks, metas = dataset
    m = next(m for m in metas if m.handedness == "R" and not m.failure)
    a = canonicalize(tracks[m.clip_id])
    b = canonicalize(_mirror(tracks[m.clip_id]))
    assert a.flipped_x != b.flipped_x
    np.testing.assert_allclose(np.nan_to_num(a.xy), np.nan_to_num(b.xy), atol=1e-6)


def test_left_hander_maps_to_the_same_frame_as_a_right_hander(dataset):
    tracks, metas = dataset
    m = next(m for m in metas if m.handedness == "R" and not m.failure)
    right = canonicalize(tracks[m.clip_id], "R")
    as_left = _mirror(tracks[m.clip_id])[:, _SWAP]  # same swing, played left-handed
    left = canonicalize(as_left, "L")
    np.testing.assert_allclose(np.nan_to_num(right.xy), np.nan_to_num(left.xy), atol=1e-6)


def test_units_are_torso_lengths(dataset):
    tracks, metas = dataset
    c = canonicalize(tracks[metas[0].clip_id], metas[0].handedness)
    stance_hip = np.nanmean(c.xy[:5, [7, 8]], axis=(0, 1))
    assert np.allclose(stance_hip, 0, atol=0.1)
