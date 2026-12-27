"""Mayaguana in today's pack: is there an empty corner in the imagery water, how strong is the seam, how much cloud is left?"""
import numpy as np
from gisnav.imagery import composite as K
from gisnav.imagery import orbview3 as O
from gisnav.imagery import tiles as T

x0, y0, x1, y1 = T.tile_range([-73.20, 22.27, -72.65, 22.50], 13)
n = 512
H, W = (y1 - y0 + 1) * n, (x1 - x0 + 1) * n
pic, wat = np.zeros((H, W, 4), np.uint8), np.zeros((H, W), bool)
for y in range(y0, y1 + 1):
    for x in range(x0, x1 + 1):
        s = np.s_[(y - y0) * n:(y - y0 + 1) * n, (x - x0) * n:(x - x0 + 1) * n]
        a = K.read_pack_z15("imagery-composite", x, y)
        if a is not None:
            pic[s] = a[::2, ::2]
        wat[s] = O._water(T.tile_bounds_3857(13, x, y), (n, n))
km2 = (T.res(14) * np.cos(np.radians(22.4))) ** 2 / 1e6
print("imagery water km2", round(wat.sum() * km2, 1), "of it empty in the pack", round((wat & (pic[..., 3] < 128)).sum() * km2, 2))
lum = pic[..., :3].astype(float).mean(-1)
deep = wat & (pic[..., 3] > 200) & (pic[..., 0] < 75) & (lum < 90) & (pic[..., 2].astype(int) - pic[..., 1] > 8)
c = int(((-72.961 + 180) / 360 * 8192 - x0) * n)                    # where the Sentinel-2 squares 18QXK and 18QYK meet
k = int(1000 / 7.07)                                                 # one km either side
a, b = (float(np.median(lum[:, q][deep[:, q]])) for q in (np.s_[c - k:c - 4], np.s_[c + 4:c + k]))
print("seam at 72.961 W: deep water is", round(a, 1), "grey levels west of it and", round(b, 1), "east of it")
w = np.zeros_like(deep)
w[:, :c] = True
for nm, k in (("west", w), ("east", ~w)):
    v = lum[deep & k]
    m = np.median(v)
    print(nm, "deep water km2", round((deep & k).sum() * km2, 1), "median", round(m, 1), "share over median + 12 (cloud left)", round(float((v > m + 12).mean()), 3),
          "under median - 8 (shadow)", round(float((v < m - 8).mean()), 3))
