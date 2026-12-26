"""The fit to charted lidar soundings (gisnav.sdb.charted, decision 0063). No network, no data."""
import numpy as np
import pytest

from gisnav.sdb import charted as C, settings


def test_a_shoal_is_not_moved_deeper_by_the_average_shift():
    assert C.shift(np.array([1.0, 3.0, 4.5, 6.0, 12.0]), 0.42, 0.9) == pytest.approx([0.42, 0.42, 0.66, 0.9, 0.9])


def test_the_shared_model_counts_only_where_it_reads_shallow():
    own, shared = np.array([9.0, 9.0, 9.0, 3.0]), np.array([4.0, 7.0, 8.5, 9.0])
    assert C.lower(own, shared) == pytest.approx([4.0, 8.0, 9.0, 3.0])


def test_the_window_draws_the_shallowest_only_on_uneven_ground_and_ignores_land():
    cm, wat = np.full((30, 30), 900, np.int16), np.ones((30, 30), bool)
    cm[10, 10], cm[20, 20], cm[5, 25], wat[5, 25] = 500, 700, 0, False
    o = C.shallowest_where_uneven(cm, wat)
    assert (o[7:14, 7:14] == 500).all() and o[14, 10] == 900 and o[20, 21] == 900 and o[5, 24] == 900


def test_context_is_the_mean_colour_around_and_leaves_land_out():
    a = np.full((4, 40, 40), 500, np.float32)
    wat = np.ones((40, 40), bool)
    a[1, :, 20:], a[0, :, :5] = 900, 3000
    wat[:, :5] = False
    x = C.context(a, wat)
    assert x.shape == (40, 40, 6) and np.isfinite(x[wat]).all()
    assert abs(x[20, 10, 4]) < 1e-3 and x[20, 20, 4] > 0.05 and x[20, 19, 4] < -0.05       # green against its surroundings


def test_only_the_tile_west_of_cay_sal_bank():
    assert settings("bahamas").charted_fit == ("17QNG",) and settings("south-florida").charted_fit == ()
