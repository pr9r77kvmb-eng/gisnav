"""The imagery trial's scorer (scripts/oneoff/imagery_trial_score_2026_12_27.py) on a made-up scene with known answers."""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "oneoff"))
S = pytest.importorskip("imagery_trial_score_2026_12_27")

N, PX = 512, 1.0
B = (0.0, 0.0, 512.0, 512.0)
HEADS = [(60, 60, 6), (60, 200, 12), (60, 380, 22), (200, 90, 6), (200, 260, 12), (200, 420, 22), (350, 70, 6), (350, 220, 12),
         (350, 400, 22), (450, 130, 12), (450, 300, 6)]


def disc(a, y, x, d, c=0.3):
    yy, xx = np.mgrid[:N, :N]
    r = np.hypot(yy - y, xx - x)
    return a * (1 - c / (1 + np.exp(np.clip((r - d / 2) / 0.6, -50, 50))))[..., None]


def tif(path, a):
    import rasterio
    from rasterio.transform import from_bounds
    with rasterio.open(path, "w", driver="GTiff", width=a.shape[1], height=a.shape[0], count=a.shape[2], dtype="uint8", crs="EPSG:3857",
                       transform=from_bounds(*B, a.shape[1], a.shape[0])) as d:
        d.write(np.moveaxis(np.clip(np.rint(a), 0, 255).astype(np.uint8), -1, 0))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    from scipy.ndimage import gaussian_filter
    d = tmp_path_factory.mktemp("sites") / "a"
    d.mkdir()
    sand = np.ones((N, N, 3), np.float32) * np.array([90, 190, 200], np.float32)
    rng = np.random.default_rng(0)
    sand = sand * (1 + 0.01 * gaussian_filter(rng.standard_normal((N, N)), 1.5)[..., None] * 5)
    sharp = sand
    for h in HEADS:
        sharp = disc(sharp, *h)
    soft = np.stack([gaussian_filter(sharp[..., c], 6) for c in range(3)], -1)
    tif(d / "truth.tif", sharp)
    tif(d / "s2.tif", soft)
    tif(d / "composite.tif", soft)
    tif(d / "masks.tif", np.full((N, N, 3), 255.0))
    (d / "site.json").write_text(json.dumps({"px_m": PX, "gain": 1.0, "dark": 0.0}))
    t = S.tone(S.luma(sharp))
    ok = np.ones((N, N), bool)
    rows = S.real_marks(S.curvature(t, ok, PX), np.exp(t), ok, ok, PX, 1)
    with open(d / "marks.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kind", "row", "col", "width_m", "contrast"])
        w.writerows([["dark", *r] for r in rows])
    return S.Site(d), sharp


def count(r, k, kind="dark"):
    return sum(c[k] for c in r["patches"][kind].values())


def test_marks_are_the_heads(site):
    s, _ = site
    m = s.marks["dark"]
    assert len(m) == len(HEADS)
    for y, x, d in HEADS:
        q = min(m, key=lambda v: np.hypot(v[0] - y, v[1] - x))
        assert np.hypot(q[0] - y, q[1] - x) < 2 and 0.6 < q[2] / d < 1.5 and 0.2 < q[3] < 0.42


def test_sharp_picture_finds_all_and_soft_picture_loses_the_small(site):
    s, sharp = site
    good, soft = s.score(sharp), s.score(s.today)
    assert count(good, "found") == len(HEADS) and count(good, "invented") == 0 and good["seams"] == 0
    assert soft["patches"]["dark"]["4-8 m"]["found"] == 0 and count(soft, "invented") == 0
    assert good["detail"]["5-20"]["r"] > 0.99 > soft["detail"]["5-20"]["r"] + 0.1
    assert good["colour"]["p95"] < 2 and soft["colour"]["mean"] < 0.1


def test_painted_heads_are_invented_and_made_up(site):
    s, sharp = site
    a = sharp
    for y, x in ((130, 150), (130, 330), (280, 160), (280, 340), (420, 440)):
        a = disc(a, y, x, 10)
    r = s.score(a)
    assert count(r, "invented") == count(r, "made up") == 5 and count(r, "found") == len(HEADS)


def test_erased_head_is_missed(site):
    s, sharp = site
    a = sharp.copy()
    a[170:230, 390:450] = a[100:160, 440:500]
    r = s.score(a)
    assert count(r, "missed") == 1 and count(r, "found") == len(HEADS) - 1


def test_colour_and_seam(site):
    s, sharp = site
    assert s.score(sharp * np.array([1, 1.08, 1]))["colour"]["mean"] > S.LIMITS["colour_mean"]
    a = sharp.copy()
    a[:, 256:] += 4
    assert s.score(a)["seams"] == 3
    b = sharp.copy()
    b[256:] += 4
    assert s.score(b)["seams"] == 3
    ramp = sharp + 20 * np.clip((np.arange(N) - 240) / 32, 0, 1)[None, :, None]     # a soft slope is no seam
    assert s.score(ramp)["seams"] == 0


def test_coarser_file_and_wrong_projection(site, tmp_path):
    s, sharp = site
    tif(tmp_path / "half.tif", sharp.reshape(256, 2, 256, 2, 3).mean((1, 3)))
    a = s.picture(tmp_path / "half.tif")
    assert a.shape == (N, N, 3) and abs(a[20:-20, 20:-20].mean() - sharp[20:-20, 20:-20].mean()) < 1
    import rasterio
    with rasterio.open(tmp_path / "x.tif", "w", driver="GTiff", width=8, height=8, count=3, dtype="uint8", crs="EPSG:4326") as d:
        d.write(np.zeros((3, 8, 8), np.uint8))
    with pytest.raises(ValueError):
        s.picture(tmp_path / "x.tif")


def test_verdict_passes_the_truth_and_fails_painted_heads(site):
    """Three copies of the scene as three sites: the sharp picture passes; with three painted heads at each it fails, by the
    made-up rule."""
    s, sharp = site
    bad = sharp
    for y, x in ((130, 150), (130, 330), (280, 160)):
        bad = disc(bad, y, x, 10)
    soft, good, painted = s.score(s.today), s.score(sharp), s.score(bad)
    ids = "abc"
    sites = {i: s for i in ids}

    def v(r):
        return S.verdict({i: r for i in ids}, {i: soft for i in ids}, {i: soft for i in ids}, sites)
    assert v(good)["pass"]
    assert not v(soft)["pass"]
    w = v(painted)
    assert not w["pass"] and not w["rules"]["made-up heads: worst site"]["ok"] and not w["rules"]["made-up heads: total"]["ok"]
