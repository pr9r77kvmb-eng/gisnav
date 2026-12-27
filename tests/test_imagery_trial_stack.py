"""Imagery trial, method B: the stacker on made-up ground whose answer is known."""
import os
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

os.environ["STACK_CPU"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "oneoff"))
import imagery_trial_b_stack_2026_12_27 as B  # noqa: E402

N, Q = B.WIN, 4                                             # window in 10 m pixels, ground pixels of 2.5 m in each


def passes(ground, shifts, noise, seed=0):
    """The ground through the instrument: blurred, moved by whole 2.5 m steps, one sample every 10 m, noise."""
    g = gaussian_filter(ground, B.SIGMA / 2.5, mode="wrap")
    rng = np.random.default_rng(seed)
    y = np.stack([np.roll(g, (dy, dx), (0, 1))[::Q, ::Q] for dx, dy in shifts])
    return (y + rng.normal(0, noise, y.shape)).astype(np.float32), np.array(shifts, np.float32) / Q


def on_5m(ground):
    f = np.fft.fft2(ground)                                 # the ground as a 5 m picture can hold it, on the same sample points
    k = np.abs(np.fft.fftfreq(N * Q)) < 0.25
    return np.fft.ifft2(f * k[:, None] * k[None]).real[::2, ::2]


def fine(a):
    """Waves of about 14 to 40 m."""
    return gaussian_filter(a, 0.5) - gaussian_filter(a, 1.5)


SHIFTS = [(dx, dy) for dx in (-1, 0, 1, 2) for dy in (-1, 0, 1, 2)]


def test_stack_finds_more_real_detail_than_one_pass_and_uses_the_shifts():
    rng = np.random.default_rng(3)
    ground = gaussian_filter(rng.normal(0, 1, (N * Q, N * Q)), 1.6, mode="wrap")
    ground *= 300 / ground.std()
    y, sh = passes(ground, SHIFTS, 5.0)
    truth = fine(on_5m(ground))

    def r(y, sh):
        x, _ = B.window(np.repeat(y[:, None], 3, 1), sh, B.SIGMA, 1.0, 1, 200, 0.6)
        return np.corrcoef(fine(B.host(x)[0]).ravel(), truth.ravel())[0, 1]
    whole, blind, few = (1 - r(*v) ** 2 for v in ((y, sh), (y, sh * 0), (y[:4], sh[:4])))        # the part not explained
    assert whole < 0.1 and whole < blind / 2 and whole < few


def test_shift_sign_and_size():
    rng = np.random.default_rng(5)
    ground = 300 * gaussian_filter(rng.normal(0, 8, (N * Q, N * Q)), 6, mode="wrap")
    y, sh = passes(ground, [(0, 0), (1, 0), (0, 1)], 0.0)
    for k in (1, 2):
        dx, dy, g, _ = B.shift_gain(y[k], y[0])
        assert abs(dx - sh[k, 0]) < 0.05 and abs(dy - sh[k, 1]) < 0.05 and abs(g - 1) < 0.1


def test_plain_ground_stays_plain():
    y, sh = passes(np.zeros((N * Q, N * Q)), SHIFTS, 30.0)
    x, _ = B.window(np.repeat(y[:, None], 3, 1), sh, B.SIGMA, B.PRIOR, 1, 200, 0.6)
    assert B.host(x).std() < 30.0 / 2                       # 16 passes of noise 30: under 7.5 by averaging alone, no blow-up


def test_picture_keeps_todays_colours():
    today = np.dstack([np.full((200, 200), v, np.float32) for v in (40, 120, 130)])
    x = np.random.default_rng(1).normal(0, 50, (3, 200, 200)).astype(np.float32)
    p = B.picture(x, today, 2.1, *B.SETTINGS["stack"])
    assert np.abs(p.reshape(-1, 3).mean(0) - (40, 120, 130)).max() < 1
