import numpy as np

from shotrecall_ml.features import extract_features


def test_quality_gate_rejects_the_planted_failures(dataset):
    tracks, metas = dataset
    for m in metas:
        f = extract_features(m.clip_id, tracks[m.clip_id], m.fps, m.handedness)
        assert f.quality.usable == (m.failure is None), (m.clip_id, f.quality.problems)


def test_failure_messages_say_what_to_fix(dataset):
    tracks, metas = dataset
    m = next(m for m in metas if m.failure == "wrists_hidden")
    f = extract_features(m.clip_id, tracks[m.clip_id], m.fps, m.handedness)
    assert "wrist" in f.quality.problems[0] and "side-on" in f.quality.problems[0]


def test_foot_plant_within_three_frames_for_most_clips(dataset):
    tracks, metas = dataset
    errors, sides = [], []
    for m in metas:
        if m.failure:
            continue
        f = extract_features(m.clip_id, tracks[m.clip_id], m.fps, m.handedness)
        if f.events.plant_frame is None:  # no clear stride: reported, not guessed
            errors.append(99)
            continue
        errors.append(abs(f.events.plant_frame - m.plant_frame))
        sides.append(f.events.plant_side == ("back" if m.stroke == "pull" else "front"))
    assert np.mean(np.array(errors) <= 3) > 0.85
    assert np.mean(sides) > 0.97


def test_static_clip_has_too_little_motion(dataset):
    tracks, metas = dataset
    still = np.repeat(tracks[metas[0].clip_id][:1], 60, axis=0)
    f = extract_features("still", still, 30.0)
    assert not f.quality.usable
    assert any("motion" in p for p in f.quality.problems)
