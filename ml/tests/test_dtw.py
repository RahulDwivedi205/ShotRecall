import numpy as np

from shotrecall_ml.dtw import dtw_distances, dtw_path


def _seq(L=48, P=8, seed=0):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, L)[:, None, None]
    return np.sin(2 * np.pi * t * rng.uniform(0.5, 1.5, (1, P, 2))) + rng.normal(0, 0.01, (L, P, 2))


def test_identical_sequences_have_zero_distance():
    q = _seq()
    v = np.ones(q.shape[:2], bool)
    assert dtw_distances(q, v, q[None], v[None])[0] < 1e-12


def test_dtw_absorbs_a_tempo_change():
    q = _seq(seed=1)
    v = np.ones(q.shape[:2], bool)
    u = np.linspace(0, 1, 48) ** 1.3  # same motion, different speed profile
    warped = np.stack([[np.interp(u * 47, np.arange(48), q[:, p, d]) for d in range(2)] for p in range(8)]).transpose(2, 0, 1)
    other = _seq(seed=2)
    d = dtw_distances(q, v, np.stack([warped, other]), np.stack([v, v]))
    euclid = np.mean(np.sum((q - warped) ** 2, axis=-1))
    assert d[0] < euclid
    assert d[0] < d[1]


def test_hidden_joints_are_ignored_not_penalised():
    q = _seq()
    v = np.ones(q.shape[:2], bool)
    c = q.copy()
    c[:, 0] += 10.0  # joint 0 is wildly off...
    cv = v.copy()
    cv[:, 0] = False  # ...but hidden in the candidate
    assert dtw_distances(q, v, c[None], cv[None])[0] < 1e-9


def test_path_is_monotone_and_spans_both_sequences():
    q = _seq(seed=3)
    v = np.ones(q.shape[:2], bool)
    _, path = dtw_path(q, v, _seq(seed=4), v)
    assert path[0] == (0, 0) and path[-1] == (47, 47)
    assert all(b[0] >= a[0] and b[1] >= a[1] for a, b in zip(path, path[1:]))
