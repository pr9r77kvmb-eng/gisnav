"""The fit to charted lidar soundings (gisnav.sdb.charted, decision 0063). No network, no data."""
import numpy as np
import pytest

from gisnav.sdb import charted as C, settings


def test_a_shoal_is_not_moved_deeper_by_the_average_shift():
    assert C.shift(np.array([1.0, 3.0, 4.5, 6.0, 12.0]), 0.42, 0.9) == pytest.approx([0.42, 0.42, 0.66, 0.9, 0.9])


def test_the_shared_model_counts_only_where_it_reads_shallow():
    own, shared = np.array([11.0, 11.0, 11.0, 3.0]), np.array([4.0, 9.0, 10.5, 11.0])
    assert C.lower(own, shared) == pytest.approx([4.0, 10.0, 11.0, 3.0])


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
