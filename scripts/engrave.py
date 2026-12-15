#!/usr/bin/env python3
"""Procedural wood-engraving bookplate: Italian coast, ruined temple, cypresses, vermilion sun.

Every mark is a variable-width ribbon (a filled polygon), so lines swell in shadow and thin
to nothing in light, the way a graver cuts. Objects occlude one another through a painter's
label raster: an object only cuts lines inside its own silhouette, eroded slightly so a hair
of white paper separates it from whatever stands in front.

    python3 scripts/engrave.py          # writes public/exlibris.svg
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 960, 400
INK, RED = "#28251f", "#d74b2d"
HORIZON = 262.0
SX, SY, SR = 548.0, 142.0, 80.0          # the sun
rng = np.random.default_rng(1729)


# ---------------------------------------------------------------- helpers
def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


class N1:
    """Smooth 1-D noise in about [-1, 1]: a few detuned sines."""

    def __init__(self, n=4, base=0.02):
        self.f = base * 2.03 ** np.arange(n) * rng.uniform(0.85, 1.2, n)
        self.p = rng.uniform(0, 2 * np.pi, n)
        a = 0.55 ** np.arange(n)
        self.a = a / a.sum()

    def __call__(self, x):
        x = np.asarray(x, float)[..., None]
        return (np.sin(x * self.f + self.p) * self.a).sum(-1)


class N2:
    def __init__(self, n=7, base=0.02):
        ang = rng.uniform(0, np.pi, n)
        fr = base * 1.8 ** np.arange(n) * rng.uniform(0.85, 1.2, n)
        self.kx, self.ky = np.cos(ang) * fr, np.sin(ang) * fr
        self.p = rng.uniform(0, 2 * np.pi, n)
        a = 0.6 ** np.arange(n)
        self.a = a / a.sum()

    def __call__(self, x, y):
        x = np.asarray(x, float)[..., None]
        y = np.asarray(y, float)[..., None]
        return (np.sin(x * self.kx + y * self.ky + self.p) * self.a).sum(-1)


def gsmooth(y, sigma):
    if sigma <= 0.3:
        return y
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(y, r, mode="edge"), k, mode="valid")


def curve(ctrl, xs, rough=0.0, nz=None, sigma=5.0):
    cx, cy = np.array(ctrl, float).T
    y = gsmooth(np.interp(xs, cx, cy), sigma)
    if rough and nz is not None:
        y = y + rough * nz(xs)
    return y


def lerp_path(C, n=60, sigma=2.5):
    C = np.asarray(C, float)
    seg = np.hypot(*np.diff(C, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    ts = np.linspace(0, s[-1], n)
    P = np.stack([np.interp(ts, s, C[:, 0]), np.interp(ts, s, C[:, 1])], 1)
    return np.stack([gsmooth(P[:, 0], sigma), gsmooth(P[:, 1], sigma)], 1)


# ---------------------------------------------------------------- fades
_vph = rng.uniform(0, 2 * np.pi, 6)
_vk = np.array([2, 3, 5, 7, 11, 17])
_va = np.array([0.05, 0.05, 0.04, 0.03, 0.02, 0.012])


def vignette(x, y, grow=1.0):
    """Atmosphere fade: 1 inside, tapering to 0 along an irregular wide oval."""
    dx = (np.asarray(x, float) - 480) / (478 * grow)
    dy = (np.asarray(y, float) - 208) / (200 * grow)
    ang = np.arctan2(dy, dx)
    wob = 1 + (np.sin(ang[..., None] * _vk + _vph) * _va).sum(-1)
    r = (np.abs(dx) ** 2.3 + np.abs(dy) ** 2.3) ** (1 / 2.3) * wob
    return smooth(1.0, 0.70, r)


_enz = N2(5, 0.03)


def edge(x, y, m=30.0):
    """Framing fade: solid objects dissolve only within a ragged margin of the plate."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    k = m * (1 + 0.45 * _enz(x, y))
    return (smooth(-3, k, x) * smooth(W + 3, W - k, x) *
            smooth(-3, 0.7 * k, y) * smooth(H + 3, H - 1.2 * k, y))


# ---------------------------------------------------------------- plate
def _num(t):
    neg = t < 0
    t = abs(t)
    s = str(t // 10) if t % 10 == 0 else f"{t // 10}.{t % 10}"
    if s.startswith("0."):
        s = s[1:]
    return ("-" if neg else "") + s


def _join(vals):
    out = []
    for v in vals:
        s = _num(int(v))
        if out and not s.startswith("-") and not (s.startswith(".") and "." in out[-1]):
            out.append(" ")
        out.append(s)
    return "".join(out)


def rdp(P, eps):
    """Ramer–Douglas–Peucker simplification of an open polyline."""
    n = len(P)
    if n < 3:
        return P
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        A, B = P[a], P[b]
        d = B - A
        L = np.hypot(*d)
        Q = P[a + 1:b] - A
        dist = np.abs(Q[:, 0] * d[1] - Q[:, 1] * d[0]) / L if L > 1e-9 else np.hypot(Q[:, 0], Q[:, 1])
        i = int(np.argmax(dist))
        if dist[i] > eps:
            m = a + 1 + i
            keep[m] = True
            stack += [(a, m), (m, b)]
    return P[keep]


class Plate:
    def __init__(self):
        self.paths = {"ink": [], "red": [], "sun": []}

    def poly(self, pts, layer="ink"):
        q = np.round(np.asarray(pts, float) * 10).astype(int)
        keep = np.concatenate([[True], np.any(np.diff(q, axis=0) != 0, axis=1)])
        q = q[keep]
        if len(q) < 3:
            return
        d = np.diff(q, axis=0)
        self.paths[layer].append("M" + _join(q[0]) + "l" + _join(d.ravel()) + "z")

    def ribbon(self, P, w, layer="ink"):
        P = np.asarray(P, float)
        if len(P) < 2:
            return
        t = np.gradient(P, axis=0)
        n = np.hypot(t[:, 0], t[:, 1])[:, None]
        n[n == 0] = 1
        t = t / n
        nor = np.stack([-t[:, 1], t[:, 0]], 1)
        hw = (np.asarray(w, float) / 2)[:, None]
        L = rdp(P + nor * hw, 0.07)
        R = rdp(P - nor * hw, 0.07)
        self.poly(np.concatenate([L, R[::-1]]), layer)

    def stroke(self, P, w, mask=None, layer="ink", wmin=0.2, taper=3.5, minlen=1.2):
        """Cut a line; split it where too thin or masked; taper every run's ends."""
        P = np.asarray(P, float)
        w = np.asarray(w, float) * np.ones(len(P))
        ok = w >= wmin
        if mask is not None:
            ok &= mask
        if not ok.any():
            return
        idx = np.flatnonzero(np.diff(np.concatenate([[0], ok.astype(int), [0]])))
        for a, b in zip(idx[::2], idx[1::2]):
            if b - a < 2:
                continue
            Q, ww = P[a:b], w[a:b].copy()
            seg = np.hypot(*np.diff(Q, axis=0).T)
            s = np.concatenate([[0], np.cumsum(seg)])
            Lt = s[-1]
            if Lt < minlen:
                continue
            tl = min(taper, Lt / 2.5)
            env = np.minimum(1, np.minimum(s, Lt - s) / tl + 0.08) ** 0.7
            self.ribbon(Q, ww * env, layer)

    def spindle(self, p0, p1, w, bend=0.0, mask_fn=None, layer="ink"):
        """One graver tick: a lens between two quadratic curves, swollen in the middle.

        bend bows it sideways (crescent leaves, flame tufts). mask_fn, when given, decides
        visibility: hidden start → skipped; hidden end → shortened to its midpoint.
        """
        p0 = np.asarray(p0, float)
        p1 = np.asarray(p1, float)
        if mask_fn is not None:
            mid = (p0 + p1) / 2
            ok = mask_fn(np.array([p0, mid, p1]))
            if not ok[0]:
                return
            if not ok[2]:
                if not ok[1]:
                    return
                p1, w = mid, w * 0.8
        if w < 0.15:
            return
        d = p1 - p0
        L = np.hypot(*d)
        if L < 0.6:
            return
        n = np.array([-d[1], d[0]]) / L
        cm = (p0 + p1) / 2
        c1 = cm + n * (2 * bend + w)
        c2 = cm + n * (2 * bend - w)
        q = np.round(np.array([p0, c1, p1, c2]) * 10).astype(int)
        a, b, c, e = q
        self.paths[layer].append("M" + _join(a) + "q" + _join(np.concatenate([b - a, c - a])) +
                                 "q" + _join(np.concatenate([e - c, a - c])) + "z")

    def dot(self, x, y, r, layer="ink"):
        a = rng.uniform(0, np.pi)
        k = np.arange(5) * 2 * np.pi / 5 + a
        rr = r * rng.uniform(0.75, 1.15, 5)
        self.poly(np.stack([x + rr * np.cos(k), y + rr * np.sin(k)], 1), layer)


plate = Plate()


# ---------------------------------------------------------------- occlusion raster
S = 3
_regions = []
_next = [1]
_cache = {}
_L = None


def new_id():
    _next[0] += 1
    return _next[0] - 1


def region(i, pts=None, ellipse=None):
    _regions.append((i, len(_regions), pts, ellipse))


def paint_all():
    global _L
    img = Image.new("L", (W * S, H * S), 0)
    dr = ImageDraw.Draw(img)
    for i, _, pts, ell in sorted(_regions, key=lambda r: (r[0], r[1])):
        if pts is not None:
            dr.polygon([(float(x) * S, float(y) * S) for x, y in pts], fill=i)
        else:
            cx, cy, rx, ry = ell
            dr.ellipse([(cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S], fill=i)
    _L = np.asarray(img)


def _mask(key):
    if key not in _cache:
        kind, i, er = key
        m = (_L == i) if kind == "in" else (_L <= i)
        img = Image.fromarray((m * 255).astype(np.uint8))
        if er > 0:
            img = img.filter(ImageFilter.MinFilter(2 * er + 1))
        _cache[key] = np.asarray(img) > 127
    return _cache[key]


def _look(m, P):
    P = np.asarray(P, float)
    ix = np.clip((P[..., 0] * S).astype(int), 0, W * S - 1)
    iy = np.clip((P[..., 1] * S).astype(int), 0, H * S - 1)
    return m[iy, ix]


def inside(i, P, er=2):
    """Visible points of object i's own silhouette (eroded by er raster px)."""
    return _look(_mask(("in", i, er)), P)


def unhidden(i, P, er=2):
    """Points not covered by anything in front of object i (for outlines and sprays)."""
    return _look(_mask(("le", i, er)), P)


# ================================================================ scene geometry
XS = np.arange(-4, W + 5, 2.0)

far_y = curve([(300, 263), (360, 250), (420, 238), (468, 226), (510, 214), (548, 205), (584, 196),
               (612, 186), (632, 176), (648, 170), (660, 176), (672, 172), (690, 180), (716, 190),
               (744, 196), (776, 191), (810, 180), (842, 170), (870, 163), (896, 168), (930, 176),
               (964, 178)], XS, 2.0, N1(5, 0.12), 2.5)
FAR_X0 = 318
farl_y = curve([(-4, 152), (30, 143), (62, 136), (96, 146), (130, 157), (170, 167), (214, 181),
                (260, 199), (310, 222), (360, 244), (410, 262), (430, 266)], XS, 2.0, N1(5, 0.12), 2.5)

midl_y = curve([(-4, 190), (24, 178), (60, 170), (92, 176), (124, 186), (162, 194), (204, 190),
                (240, 198), (280, 210), (330, 224), (380, 238), (430, 250), (480, 258), (530, 264)],
               XS, 1.6, N1(5, 0.07), 4)
midr_y = curve([(616, 264), (656, 252), (696, 240), (736, 226), (772, 216), (806, 211), (840, 204),
                (874, 194), (904, 186), (934, 181), (964, 184)], XS, 1.6, N1(5, 0.07), 4)

land_x = np.arange(-4, 418, 2.0)
land_y = curve([(-4, 224), (30, 230), (70, 238), (108, 247), (136, 255), (150, 258), (345, 258),
                (362, 257), (384, 258), (400, 261), (416, 266)], land_x, 0.7, N1(5, 0.09), 3)
land_y[(land_x > 146) & (land_x < 348)] = 258.0          # the temple's levelled terrace
_wl = N1(5, 0.08)
_lwx = np.arange(-4, 418, 4.0)
LAND_WATER = np.stack([_lwx, 305 - 0.016 * (_lwx + 4) + 1.6 * _wl(_lwx)], 1)
LAND_END = [(416, 266), (421, 276), (423, 288), (416, 298)]

head_x = np.arange(650, 966, 2.0)
head_y = curve([(650, 268), (662, 256), (684, 248), (716, 243), (760, 239), (806, 237),
                (852, 235), (904, 231), (964, 226)], head_x, 1.0, N1(5, 0.09), 3)
_wr = N1(5, 0.08)
_hwx = np.arange(654, 968, 4.0)
HEAD_WATER = np.stack([_hwx, 294 + 0.025 * (_hwx - 654) + 1.6 * _wr(_hwx)], 1)
HEAD_END = [(646, 282), (650, 268)]


def water_l(x):
    return np.interp(x, LAND_WATER[:, 0], LAND_WATER[:, 1])


def water_r(x):
    return np.interp(x, HEAD_WATER[:, 0], HEAD_WATER[:, 1])


def shore(x):
    return 352 + 3 * np.sin(np.asarray(x) * 0.021 + 1.0) + 2 * np.sin(np.asarray(x) * 0.057)


# ---------------------------------------------------------------- ids, far → near
ID_SKY = new_id()
ID_SUN = new_id()
ID_FAR = new_id()
ID_FARL = new_id()
ID_MIDL = new_id()
ID_MIDR = new_id()
ID_SEA = new_id()
ID_BOAT = new_id()
ID_HEAD = new_id()
ID_LAND = new_id()
ID_CYP_BACK = [new_id(), new_id()]
ID_TEMPLE = new_id()
ID_DRUM = new_id()
ID_CYP_FRONT = new_id()
ID_CYP_HEAD = [new_id(), new_id()]
ID_OAK_TRUNK = new_id()
ID_PINE_TRUNK = new_id()

region(ID_SKY, [(0, 0), (W, 0), (W, H), (0, H)])
region(ID_SUN, ellipse=(SX, SY, SR + 4.5, SR + 4.5))
m = XS >= FAR_X0
region(ID_FAR, list(zip(XS[m], far_y[m])) + [(W + 4, HORIZON + 1), (FAR_X0, HORIZON + 1)])
m = XS <= 430
region(ID_FARL, list(zip(XS[m], farl_y[m])) + [(430, HORIZON + 1), (-4, HORIZON + 1)])
m = XS <= 540
region(ID_MIDL, list(zip(XS[m], midl_y[m])) + [(540, HORIZON + 1), (-4, HORIZON + 1)])
m = XS >= 612
region(ID_MIDR, list(zip(XS[m], midr_y[m])) + [(W + 4, HORIZON + 1), (612, HORIZON + 1)])
region(ID_SEA, [(-4, HORIZON), (W + 4, HORIZON), (W + 4, H + 4), (-4, H + 4)])
region(ID_LAND, list(zip(land_x, land_y)) + LAND_END + [tuple(p) for p in LAND_WATER[::-1]])
region(ID_HEAD, list(zip(head_x, head_y)) + [(W + 4, 226)] + [tuple(p) for p in HEAD_WATER[::-1]] + HEAD_END)

BOAT = (468.0, 284.0)
region(ID_BOAT, [(BOAT[0] - 7, BOAT[1] + 0.5), (BOAT[0] + 7, BOAT[1] + 0.5), (BOAT[0] + 5, BOAT[1] + 3),
                 (BOAT[0] - 5, BOAT[1] + 3)])
region(ID_BOAT, [(BOAT[0] - 1, BOAT[1] + 0.5), (BOAT[0] - 1, BOAT[1] - 15), (BOAT[0] + 8, BOAT[1] - 1)])

# macchia bushes along the crests (part of the land's silhouette)
BUSHES = []
for x in rng.uniform(-4, 146, 9).tolist() + rng.uniform(384, 412, 2).tolist():
    r = rng.uniform(3.2, 6.0)
    BUSHES.append((ID_LAND, x, float(np.interp(x, land_x, land_y)) - r * 0.35, r * 1.35, r))
for x in rng.uniform(664, 940, 14).tolist():
    if 755 < x < 808:
        continue
    r = rng.uniform(2.8, 5.0)
    BUSHES.append((ID_HEAD, x, float(np.interp(x, head_x, head_y)) - r * 0.35, r * 1.35, r))
for i, x, y, rx, ry in BUSHES:
    region(i, ellipse=(x, y, rx, ry))

# ---------------------------------------------------------------- temple geometry
G = 258.0                 # terrace level
STY = 246.0               # top of the stylobate
COLS = [165 + 30 * i for i in range(6)]
SHAFT_TOP = 184.0
ENT_X0, ENT_X1 = 147.0, 289.0
BROKEN_COL_TOP = 207.0
CELLA_TOP = 215.0
PED_APEX = (240.0, 128.0)
PED_BREAK = np.array([(231, 130.5), (228, 136), (231, 140), (225, 146), (229, 150), (222, 154)])
BROKEN_JAG = np.array([(-6.4, 213), (-3, 207.6), (-0.6, 210.2), (2.4, 205.8), (6.2, 209)])


def col_r(y):
    t = (np.asarray(y, float) - SHAFT_TOP) / (STY - SHAFT_TOP)
    return 5.7 + 1.3 * t + 0.35 * np.sin(np.pi * t)


def entab_break(y):
    return ENT_X1 - 3.5 * np.sin(np.asarray(y) * 0.9) - 0.24 * (np.asarray(y) - 154)


def ped_top(x):
    return 154.0 - (154.0 - PED_APEX[1]) * (1 - np.abs(np.asarray(x) - 240.0) / 94.0)


region(ID_TEMPLE, [(140, G), (140, G - 4), (145, G - 4), (145, G - 8), (150, G - 8), (150, STY),
                   (330, STY), (330, G - 8), (335, G - 8), (335, G - 4), (340, G - 4), (340, G)])
region(ID_TEMPLE, [(150, 177), (262, 177), (262, STY), (150, STY)])
region(ID_TEMPLE, [(256, CELLA_TOP + 1.5), (276, CELLA_TOP - 1), (300, CELLA_TOP + 2.5),
                   (322, CELLA_TOP + 0.5), (330, CELLA_TOP + 3), (330, STY), (256, STY)])
for i, cx in enumerate(COLS):
    if i == 5:
        region(ID_TEMPLE, [(cx + x, y) for x, y in BROKEN_JAG] + [(cx + 7.4, STY), (cx - 7.4, STY)])
        continue
    ys = np.linspace(177, STY, 20)
    r = col_r(np.maximum(ys, SHAFT_TOP)) + 0.6
    region(ID_TEMPLE, list(zip(cx - r, ys)) + list(zip((cx + r)[::-1], ys[::-1])))
    region(ID_TEMPLE, [(cx - 10, 176.5), (cx + 10, 176.5), (cx + 10, 180.5), (cx + 7, 184.5),
                       (cx - 7, 184.5), (cx - 10, 180.5)])
_ey = np.linspace(154, 177, 12)
region(ID_TEMPLE, [(ENT_X0 - 3.5, 154), (ENT_X0 - 3.5, 160.5), (ENT_X0, 160.5), (ENT_X0, 177)] +
       list(zip(entab_break(_ey[::-1]), _ey[::-1])))
region(ID_TEMPLE, [(ENT_X0 - 4.5, 154.6), PED_APEX] + [tuple(p) for p in PED_BREAK])

DRUM = (348.0, 253.0, 10.0, 5.0)
region(ID_DRUM, [(DRUM[0] - DRUM[2] - 1.5, DRUM[1]), (DRUM[0] - DRUM[2], DRUM[1] - DRUM[3]),
                 (DRUM[0] + DRUM[2], DRUM[1] - DRUM[3]), (DRUM[0] + DRUM[2] + 1.8, DRUM[1]),
                 (DRUM[0] + DRUM[2], DRUM[1] + DRUM[3]), (DRUM[0] - DRUM[2], DRUM[1] + DRUM[3])])


# ---------------------------------------------------------------- cypresses
class Cypress:
    def __init__(self, bx, by, ty, w, lean=0.0):
        self.bx, self.by, self.ty, self.w, self.lean = bx, by, ty, w, lean
        self.nz = N1(4, 0.22)
        self.nz2 = N1(4, 0.22)

    def center(self, y):
        t = (self.by - np.asarray(y)) / (self.by - self.ty)
        return self.bx + self.lean * np.clip(t, 0, 1) ** 1.5

    def hw(self, y):
        t = np.clip((self.by - np.asarray(y)) / (self.by - self.ty), 0, 1)
        prof = (1 - t) ** 0.85 * (0.70 + 0.30 * smooth(0.0, 0.2, t))
        return self.w / 2 * prof

    def outline(self):
        ys = np.linspace(self.ty, self.by, 80)
        c, h = self.center(ys), self.hw(ys)
        L = c - h * (1 + 0.18 * self.nz(ys)) - 0.6
        R = c + h * (1 + 0.18 * self.nz2(ys)) + 0.6
        return list(zip(L, ys)) + list(zip(R[::-1], ys[::-1]))


CYP_BACK = [Cypress(110, 256, 90, 25, 2.0), Cypress(133, 257, 122, 20, -1.5)]
CYP_FRONT = Cypress(374, 259, 104, 24, 1.5)
CYP_HEAD = [Cypress(772, 241, 146, 21, 1.0), Cypress(794, 240, 170, 17, -1.0)]
for c, i in zip(CYP_BACK, ID_CYP_BACK):
    region(i, c.outline())
region(ID_CYP_FRONT, CYP_FRONT.outline())
for c, i in zip(CYP_HEAD, ID_CYP_HEAD):
    region(i, c.outline())


# ---------------------------------------------------------------- framing trees
def trunk_geom(C, w0, w1):
    P = lerp_path(C, 70, 2.0)
    t = np.gradient(P, axis=0)
    t /= np.hypot(*t.T)[:, None]
    nor = np.stack([-t[:, 1], t[:, 0]], 1)
    hw = np.linspace(w0, w1, len(P)) / 2
    hw = hw * (1 + 0.12 * smooth(0.12, 0, np.linspace(0, 1, len(P))))     # root flare
    return P, nor, hw, np.concatenate([P + nor * hw[:, None], (P - nor * hw[:, None])[::-1]])


PINE_TRUNK = ([(36, 404), (40, 350), (46, 290), (53, 230), (61, 170), (70, 118), (80, 82), (92, 58)], 16, 6)
PINE_LIMBS = [([(84, 72), (110, 54), (146, 40), (190, 32)], 6, 2),
              ([(78, 84), (56, 66), (30, 54), (2, 48)], 5.5, 2),
              ([(92, 60), (98, 42), (104, 26)], 4.5, 1.8),
              ([(118, 49), (138, 52), (166, 50)], 2.6, 1.2)]
OAK_TRUNK = ([(944, 404), (941, 350), (932, 296), (920, 246), (914, 196), (918, 146), (928, 96), (936, 50)], 15, 5)
OAK_LIMBS = [([(915, 186), (896, 164), (874, 146), (852, 132)], 5, 1.6),
             ([(918, 140), (898, 116), (870, 96), (836, 82)], 4.6, 1.4),
             ([(921, 238), (906, 218), (890, 206)], 3.6, 1.2),
             ([(926, 100), (912, 74), (888, 56)], 3.6, 1.3)]
for C, a, b in [PINE_TRUNK] + PINE_LIMBS:
    region(ID_PINE_TRUNK, trunk_geom(C, a, b)[3])
for C, a, b in [OAK_TRUNK] + OAK_LIMBS:
    region(ID_OAK_TRUNK, trunk_geom(C, a, b)[3])


class Rock:
    def __init__(self, cx, cy, rx, ry, hatch, rough=0.12, bottom=None):
        self.c = np.array([cx, cy], float)
        self.rx, self.ry, self.hatch = rx, ry, hatch
        nz = N1(4, 1.0)
        a = np.linspace(0, 2 * np.pi, 56, endpoint=False)
        r = 1 + rough * nz(a * 1.3) + 0.5 * rough * np.sin(3 * a + rng.uniform(0, 6))
        # rocks are flatter on top and heavier below
        x = cx + rx * r * np.cos(a)
        y = cy + ry * r * np.sin(a) * np.where(np.sin(a) < 0, 0.9, 1.1)
        if bottom is not None:
            y = np.minimum(y, bottom)
        self.pts = np.stack([x, y], 1)


ROCKS = [
    Rock(14, 330, 34, 26, 1.05, 0.12), Rock(104, 344, 40, 19, 1.15, 0.14),
    Rock(66, 366, 58, 28, 0.95, 0.10), Rock(164, 376, 52, 24, 0.85, 0.12, 404),
    Rock(240, 390, 40, 17, 0.75, 0.12, 404),
    Rock(944, 326, 34, 30, 2.0, 0.10), Rock(828, 340, 36, 17, 2.25, 0.15),
    Rock(880, 364, 64, 30, 2.05, 0.10), Rock(780, 380, 52, 23, 2.2, 0.12, 404),
    Rock(706, 392, 32, 14, 2.4, 0.14, 404),
]
ROCKS.sort(key=lambda r: r.c[1] + r.ry)
for r in ROCKS:
    r.id = new_id()
    region(r.id, r.pts)


class Clump:
    def __init__(self, cx, cy, rx, ry, kind):
        self.cx, self.cy, self.rx, self.ry, self.kind = cx, cy, rx, ry, kind
        nz = N1(5, 1.0)
        a = np.linspace(0, 2 * np.pi, 72, endpoint=False)
        rr = 1 + 0.08 * nz(a * 2.0) + 0.07 * np.abs(np.sin(a * (9 if kind == "oak" else 13)))
        if kind == "pine":       # flat-bottomed pads
            sy = np.where(np.sin(a) > 0, 0.75, 1.0)
        else:
            sy = 1.0
        self.a = a
        self.pts = np.stack([cx + rx * rr * np.cos(a), cy + ry * rr * np.sin(a) * sy], 1)


PINE = [Clump(cx, cy, rx, ry, "pine") for cx, cy, rx, ry in [
    (-14, 40, 30, 12), (24, 30, 34, 13), (66, 22, 38, 13), (112, 19, 38, 13), (158, 23, 34, 12),
    (200, 31, 30, 11), (234, 40, 18, 8),
    (6, 54, 30, 11), (48, 46, 36, 12), (94, 40, 36, 12), (140, 43, 34, 11), (184, 47, 28, 10),
    (220, 53, 18, 7.5), (28, 66, 24, 8.5), (76, 60, 28, 9), (124, 60, 28, 9), (166, 63, 22, 8),
    (204, 64, 12, 5.5)]]
PINE.sort(key=lambda c: c.cy)
OAK = [Clump(cx, cy, rx, ry, "oak") for cx, cy, rx, ry in [
    (950, 24, 34, 18), (906, 28, 34, 16), (864, 40, 30, 13), (828, 56, 22, 10), (800, 66, 13, 7),
    (944, 58, 30, 16), (900, 64, 30, 14), (862, 76, 26, 11), (830, 88, 18, 8),
    (950, 96, 24, 15), (912, 104, 28, 13), (874, 114, 22, 10), (846, 120, 14, 7),
    (952, 138, 22, 14), (914, 146, 20, 10), (886, 150, 12, 7),
    (954, 178, 18, 12), (920, 184, 14, 8), (956, 212, 13, 9)]]
OAK.sort(key=lambda c: c.cy)
for c in OAK + PINE:
    c.id = new_id()
    region(c.id, c.pts)

paint_all()


# ================================================================ drawing
def hfamily(ys, x0, x1, step, wobble, nz, tone_fn, wmax, oid, er=2):
    xs = np.arange(x0, x1 + step, step)
    for j, y0 in enumerate(ys):
        y = y0 + wobble * nz(xs + j * 41.3)
        P = np.stack([xs, y], 1)
        plate.stroke(P, wmax * np.clip(tone_fn(xs, y), 0, 1), inside(oid, P, er))


# ---------------------------------------------------------------- sky
CLOUDS = [  # cx, cy, half-length, half-thickness, darkness
    (232, 112, 170, 10, 0.75), (318, 130, 120, 6, 0.55), (790, 92, 170, 11, 0.7),
    (716, 122, 120, 7, 0.55), (168, 158, 120, 7, 0.5), (850, 160, 110, 8, 0.5),
    (404, 64, 140, 8, 0.5), (660, 50, 130, 7, 0.45), (380, 196, 80, 4, 0.4),
    (760, 192, 80, 5, 0.4), (520, 36, 120, 6, 0.35),
]
nsky = N1(4, 0.03)
nsky2 = N2(6, 0.02)


def sky_tone(x, y):
    t = 0.18 + 0.36 * smooth(HORIZON - 6, 40, y)
    d = np.hypot(x - SX, (y - SY) * 1.1)
    t = t * (0.30 + 0.70 * smooth(SR + 2, SR + 170, d))
    for cx, cy, hl, ht, k in CLOUDS:
        u = (x - cx) / hl
        v = (y - cy) / ht
        body = np.clip(1 - u * u - v * v, 0, 1) ** 0.55
        lit = np.clip(1 - u * u * 1.2 - ((v + 1.7) / 1.0) ** 2, 0, 1) ** 0.5
        t = t + k * body * (0.55 + 0.45 * smooth(-1.0, 0.8, v)) - 0.95 * lit * t
    t = t * (1 + 0.16 * nsky2(x, y))
    return t * vignette(x, y)


def draw_sky():
    hfamily(np.arange(14, HORIZON - 0.5, 3.6), -2, W + 2, 4.5, 0.35, nsky, sky_tone, 2.0, ID_SKY)
    # streaks of cloud crossing the lower sun
    for (y0, xa, xb, wm) in [(SY + 34, SX - 96, SX + 56, 1.3), (SY + 45, SX - 40, SX + 112, 1.7),
                             (SY + 55, SX - 114, SX + 18, 1.15), (SY + 62, SX - 26, SX + 74, 0.9)]:
        xs = np.arange(xa, xb, 3.0)
        y = y0 + 0.5 * nsky(xs * 2 + y0)
        u = (xs - xa) / (xb - xa)
        w = wm * np.sin(np.pi * u) ** 0.6 * (0.8 + 0.2 * nsky(xs * 4))
        P = np.stack([xs, y], 1)
        plate.stroke(P, w, unhidden(ID_SUN, P, 0))


def draw_sun():
    a = np.linspace(0, 2 * np.pi, 160, endpoint=False)
    r = SR + 0.45 * N1(3, 1.0)(a * 4)
    plate.poly(np.stack([SX + r * np.cos(a), SY + r * np.sin(a)], 1), "sun")


# ---------------------------------------------------------------- mountains
def draw_range(ridge, oid, x0, x1, sp, base, wmax, light_gain, gully_amp, n, sun_side=1):
    m = (XS >= x0) & (XS <= x1)
    xs, r0 = XS[m], ridge[m]
    slope = np.gradient(gsmooth(r0, 6), xs)
    gnz, tnz = N1(5, 0.16), N1(3, 0.05)
    for k in range(n):
        depth = 1.4 + k * sp
        yk = gsmooth(r0, 1.0 + 2.0 * k) + depth + 0.3 * np.sin(xs * 0.09 + k * 1.7)
        t = base - sun_side * light_gain * np.tanh(slope * 2.5)
        gl = gnz(xs - np.sign(slope) * depth * 0.55)
        t = t + gully_amp * np.clip(gl, 0, 1) * smooth(0, 10, depth) - 0.5 * gully_amp * np.clip(-gl, 0, 1)
        t = t * (0.45 + 0.55 * smooth(0, 4.5, depth))          # rim of light along the crest
        t = t * smooth(HORIZON + 1, HORIZON - 16, yk)          # haze at the waterline
        t = t * (0.85 + 0.15 * tnz(xs + 13 * k)) * vignette(xs, yk)
        P = np.stack([xs, yk], 1)
        plate.stroke(P, wmax * np.clip(t, 0, 1), inside(oid, P, 2))
    P = np.stack([xs, r0], 1)
    w = (0.45 + 0.55 * base) * vignette(xs, r0) * (0.7 + 0.3 * N1(3, 0.08)(xs))
    plate.stroke(P, w, unhidden(oid, P, 2))


def draw_mountains():
    draw_range(far_y, ID_FAR, FAR_X0, W + 4, 2.5, 0.34, 1.5, 0.12, 0.30, 34, -1)
    draw_range(farl_y, ID_FARL, -4, 430, 2.5, 0.34, 1.5, 0.12, 0.30, 38, 1)
    draw_range(midl_y, ID_MIDL, -4, 540, 2.4, 0.95, 2.1, 0.32, 0.45, 38, 1)
    draw_range(midr_y, ID_MIDR, 612, W + 4, 2.4, 0.95, 2.1, 0.32, 0.45, 38, -1)
    # a hill town glimpsed on the right range
    for x, h in [(842, 6), (847, 4.5), (852, 8.5), (858, 4), (863, 5)]:
        y = float(np.interp(x, XS, midr_y))
        P = np.array([(x, y + 1.5), (x, y - h)])
        plate.stroke(P, 1.5, unhidden(ID_MIDR, P, 1), taper=0.3)


# ---------------------------------------------------------------- sea
nsea = N1(5, 0.09)
nsea2 = N2(6, 0.05)


def glitter_half(y):
    return SR * 0.6 + (y - HORIZON) * 0.6


def draw_sea():
    y = HORIZON + 1.3
    k = 0
    while y < 362:
        xs = np.arange(-2, W + 3, 3.0)
        yy = y + 0.3 * np.sin(xs * 0.05 + k)
        depth = (y - HORIZON) / 85
        t = 0.30 + 0.34 * smooth(0, 1, depth)
        # cliffs mirrored in the water under each headland
        refl_l = smooth(436, 404, xs) * smooth(water_l(xs) + 30, water_l(xs) + 2, y)
        refl_r = smooth(640, 668, xs) * smooth(water_r(xs) + 30, water_r(xs) + 2, y)
        t = t + 0.55 * (refl_l + refl_r) * (0.7 + 0.3 * nsea(xs * 0.6))
        hw = glitter_half(y)
        col = np.exp(-((xs - SX) / hw) ** 4)
        t = t * (1 - 0.95 * col)
        wav = nsea(xs * (1.0 + 0.6 * depth) + k * 57.0) + 0.6 * nsea2(xs, y * 3)
        t = t * smooth(-0.55, 0.15, wav) * (0.75 + 0.35 * smooth(-0.2, 0.7, wav))
        t = t * vignette(xs, yy, 1.05) * smooth(shore(xs) + 1, shore(xs) - 6, yy)
        P = np.stack([xs, yy], 1)
        plate.stroke(P, 1.9 * np.clip(t, 0, 1), inside(ID_SEA, P, 2), taper=5)
        if y < 338:   # vermilion glitter: broken dashes beneath the sun
            fall = smooth(340, HORIZON, y)
            for _ in range(2 if y < 290 else 3):
                c = SX + rng.normal(0, hw * 0.28)
                half = hw * rng.uniform(0.12, 0.55) * (1.25 - 0.5 * abs(c - SX) / hw)
                xs2 = np.arange(c - half, c + half, 2.0)
                if len(xs2) < 3:
                    continue
                yy2 = y + rng.uniform(-0.4, 0.4) + 0.2 * np.sin(xs2 * 0.2)
                u = (xs2 - xs2[0]) / (xs2[-1] - xs2[0])
                w = (0.9 + 1.4 * fall) * np.sin(np.pi * u) ** 0.5
                P2 = np.stack([xs2, yy2], 1)
                plate.stroke(P2, w, inside(ID_SEA, P2, 2), layer="red", taper=3)
        y += 2.0 + 0.075 * (y - HORIZON)
        k += 1
    # the headlands mirrored in the bay: dark broken dashes under each shore
    for water, x0, x1, cliff in [(water_l, -4, 424, (372, 424)), (water_r, 644, W + 4, (644, 690))]:
        xs = np.arange(x0, x1, 2.0)
        for j, dy in enumerate(np.arange(1.6, 26, 1.7 + 0.0)):
            yy = water(xs) + dy + 0.6 * np.sin(xs * 0.07 + j)
            on_cliff = smooth(cliff[0] - 4, cliff[0] + 4, xs) * smooth(cliff[1] + 4, cliff[1] - 4, xs)
            t = (0.35 + 0.55 * on_cliff) * smooth(26, 4, dy) * (1 - 0.6 * smooth(4, 1.6, dy))
            wav = nsea(xs * 1.7 + j * 23.0)
            t = t * smooth(-0.45, 0.0, wav) * land_fade(xs, yy)
            P = np.stack([xs, yy], 1)
            plate.stroke(P, 1.9 * np.clip(t, 0, 1), inside(ID_SEA, P, 2), taper=2)
    # small waves lapping the beach
    for (xa, xb, dy, wm) in [(230, 740, 0, 1.3), (280, 690, 5, 1.0), (360, 610, 10, 0.8)]:
        xs = np.arange(xa, xb, 2.5)
        yy = shore(xs) + dy + 1.2 * np.sin(xs * 0.11 + dy)
        u = (xs - xa) / (xb - xa)
        w = wm * np.sin(np.pi * u) ** 0.7 * vignette(xs, yy, 1.1) * smooth(-0.5, 0.2, nsea(xs * 2.5 + dy * 9))
        P = np.stack([xs, yy], 1)
        plate.stroke(P, w, inside(ID_SEA, P, 2))


def draw_boat():
    x, y = BOAT
    hull = np.array([(x - 7, y + 0.8), (x - 3, y + 2.6), (x + 4, y + 2.6), (x + 7.5, y + 0.6)])
    plate.stroke(lerp_path(hull, 12, 0.8), 1.5, taper=1)
    plate.stroke(np.array([(x - 1, y + 1), (x - 1, y - 15)]), 0.6, taper=0.3)
    # a lateen sail, hatched with fine horizontals
    for i, f in enumerate(np.linspace(0.08, 0.92, 7)):
        yy = y - 15 + 14 * f
        plate.stroke(np.array([(x - 1, yy), (x - 1 + 9 * f, yy)]), 0.5 + 0.5 * (i > 3), taper=0.6)
    plate.stroke(np.array([(x - 1, y - 15), (x + 8, y - 1)]), 0.8, taper=0.5)
    # its reflection
    for j in range(3):
        plate.stroke(np.array([(x - 4 + j, y + 5 + 2.2 * j), (x + 3 - j, y + 5 + 2.2 * j)]), 0.8, taper=1)


# ---------------------------------------------------------------- headlands
def land_fade(X, Y):
    return np.minimum(edge(X, Y, 40), vignette(X, Y, 1.12))


def draw_headland(xs, top, water, oid, cliff, seaward):
    """Hillside in contour hatching that swells into shadow downslope; a cliff at the point."""
    nz = N1(4, 0.05)
    brk = N2(6, 0.09)
    tex = N2(6, 0.03)
    cl0, cl1 = cliff
    wb = water(xs)
    for k in range(34):
        f = k / 33.0
        yk = gsmooth(top, 1 + 2.5 * k) * (1 - f) + wb * f + 1.8 * (1 - f) + 0.5 * nz(xs * 1.5 + 17 * k)
        y_rel = f
        t = 0.26 + 0.36 * smooth(0.05, 0.9, y_rel) + 0.22 * tex(xs, yk)
        t = t * (1 - 0.55 * smooth(0.86, 1.0, y_rel))          # a lit strand at the waterline
        t = t * (0.55 + 0.45 * smooth(0, 0.08, y_rel))        # lit lip of the crest
        b = brk(xs * 1.0, yk * 2.2 + k * 7)
        t = t * smooth(-0.75, -0.35, b + 0.5 * y_rel)          # broken into flicks in the light
        side = smooth(cl0 - 6, cl0 + 6, xs) * smooth(cl1 + 6, cl1 - 6, xs)
        t = t * (1 - side)
        P = np.stack([xs, yk], 1)
        plate.stroke(P, 1.85 * np.clip(t, 0, 1) * land_fade(xs, yk), inside(oid, P, 2), taper=2.5)
    # the cliff at the seaward point: vertical cuts, ledged, darkest in the lee of the sun
    for x in np.arange(cl0, cl1, 1.9):
        yt = float(np.interp(x, xs, top)) + 2.5
        yb = float(water(x)) + 1.5
        ys = np.arange(yt, yb, 1.3)
        if len(ys) < 3:
            continue
        lean = 0.12 * seaward * smooth(cl0, cl1, x) if seaward > 0 else -0.12 * smooth(cl1, cl0, x)
        X = x + lean * (ys - yt) + 0.5 * np.sin(ys * 0.3 + x * 0.7)
        u = (x - cl0) / (cl1 - cl0)
        lee = u if seaward < 0 else 1 - u
        t = 0.38 + 0.38 * lee + 0.22 * smooth(yt, yb, ys) + 0.18 * tex(x * 2, ys * 0.5)
        lp = (ys - yt) / 9.0 + 0.6 * nz(x * 0.3 + 2)
        frac = lp - np.floor(lp)
        t = np.where(frac < 0.10, 0.12, t)
        P = np.stack([X, ys], 1)
        plate.stroke(P, 1.9 * np.clip(t, 0, 1) * land_fade(X, ys), inside(oid, P, 2), taper=1.5)
    P = np.stack([xs, top], 1)
    plate.stroke(P, 1.0 * land_fade(xs, top), unhidden(oid, P, 2))
    # grass flicks and shrubs studding the slope
    for _ in range(int((xs[-1] - xs[0]) / 3)):
        x = rng.uniform(xs[0], xs[-1])
        y0, y1 = float(np.interp(x, xs, top)), float(water(x))
        y = rng.uniform(y0 + 5, y1 - 4)
        if cl0 - 4 < x < cl1 + 4 or not inside(oid, np.array([[x, y]]), 5)[0]:
            continue
        f = float(land_fade(x, y))
        if rng.uniform() < 0.3:
            draw_bush(x, y, rng.uniform(2.6, 4.5), rng.uniform(1.8, 2.8), oid, f)
        else:
            for j in range(3):
                a = -np.pi / 2 + rng.normal(0, 0.35)
                L = rng.uniform(2.5, 4.5)
                p = np.array([x + j * 1.2, y])
                plate.spindle(p, p + L * np.array([np.cos(a), np.sin(a)]), 0.9 * f, 0.4 * rng.normal())


def draw_bush(x, y, rx, ry, oid, f=None):
    if f is None:
        f = float(land_fade(x, y))
    if f < 0.1:
        return
    vis = lambda P: unhidden(oid, P, 0)
    for yy in np.arange(y - ry, y + ry + 0.1, 1.5):
        span = rx * np.sqrt(max(0, 1 - ((yy - y) / ry) ** 2))
        for xx in np.arange(x - span, x + span + 0.1, 1.7):
            s = (xx - x) / rx
            t = 1.0 - 0.5 * smooth(0.1, 1.0, s) - 0.25 * smooth(0.2, -1, (yy - y) / ry) + 0.08 * rng.normal()
            a = -np.pi / 2 + 0.7 * s + rng.normal(0, 0.2)
            L = rng.uniform(2.4, 3.6)
            p = np.array([xx, yy + 1])
            plate.spindle(p, p + L * np.array([np.cos(a), np.sin(a)]), 1.7 * float(np.clip(t, 0, 1)) * f,
                          0.5 * np.sign(s), vis)
    plate.stroke(np.array([(x - rx - 1, y + ry + 0.6), (x + rx * 0.6, y + ry + 0.8)]), 1.1 * f, taper=1.5)


def draw_land():
    draw_headland(land_x, land_y, water_l, ID_LAND, (372, 424), 1)
    draw_headland(head_x, head_y, water_r, ID_HEAD, (644, 690), -1)
    for i, x, y, rx, ry in BUSHES:
        draw_bush(x, y, rx, ry, i)


# ---------------------------------------------------------------- temple
def draw_temple():
    ins = lambda P, er=1: inside(ID_TEMPLE, P, er)
    colsx = np.array(COLS, float)

    def clear_of_cols(xs, y, cols=colsx, pad=1.2):
        return np.min(np.abs(np.atleast_1d(xs)[None, :] - cols[:, None]) - col_r(y) - pad, axis=0) > 0

    for k in range(3):     # stylobate: lit treads, shadowed risers
        y_top = G - 4 * (k + 1)
        x0, x1 = 150 - 5 * (2 - k), 330 + 5 * (2 - k)
        xs = np.arange(x0, x1 + 1, 2.0)
        for dy, wm in [(1.6, 0.9), (2.6, 1.3), (3.5, 1.7)]:
            P = np.stack([xs, np.full_like(xs, y_top + dy)], 1)
            plate.stroke(P, wm * (0.6 + 0.3 * N1(3, 0.2)(xs + k * 50 + dy)), ins(P, 0))
        P = np.stack([xs, np.full_like(xs, y_top + 0.3)], 1)
        plate.stroke(P, 0.5, ins(P, 0))
        for xj in np.arange(x0 + 6 + 4 * k, x1 - 3, 13):
            plate.stroke(np.array([(xj, y_top + 0.8), (xj, y_top + 3.6)]), 0.6, taper=0.5)
    # shadowed interior behind the roofed bays
    for x in np.arange(151, 262, 1.9):
        ys = np.arange(177.5, STY, 2.0)
        P = np.stack([np.full_like(ys, x), ys], 1)
        ok = np.array([clear_of_cols(x, y)[0] for y in ys])
        t = 0.95 - 0.35 * smooth(185, STY, ys)
        if x > 250:
            t = t * smooth(262, 252, x)
        plate.stroke(P, 1.8 * t, ins(P, 1) & ok, taper=1)
    for y in np.arange(200, STY, 3.0):
        xs = np.arange(151, 262, 2.0)
        P = np.stack([xs, np.full_like(xs, y)], 1)
        plate.stroke(P, 0.8 * smooth(200, STY, y), ins(P, 1) & clear_of_cols(xs, y), taper=1)
    # the ruined cella wall in the open bays
    for j, y in enumerate(np.arange(CELLA_TOP + 4, STY, 6.0)):
        xs = np.arange(256, 331, 1.5)
        P = np.stack([xs, np.full_like(xs, y)], 1)
        plate.stroke(P, 1.2, ins(P, 1) & clear_of_cols(xs, y, colsx[4:]), taper=0.8)
        for xj in np.arange(258 + (j % 2) * 7, 330, 14):
            if np.min(np.abs(xj - colsx[4:])) < 9:
                continue
            plate.stroke(np.array([(xj, y), (xj, y + 6)]), 0.7, taper=0.4)
        for yy in np.arange(y + 1.6, min(y + 6, STY), 1.6):
            P = np.stack([xs, np.full_like(xs, yy)], 1)
            t = 0.25 + 0.3 * smooth(300, 262, xs)
            plate.stroke(P, 1.3 * t, ins(P, 1) & clear_of_cols(xs, yy, colsx[4:]), wmin=0.25, taper=0.8)
    # columns: fluting shaded from the left, lit by the sun on the right
    for i, cx in enumerate(COLS):
        top = BROKEN_COL_TOP + 3 if i == 5 else SHAFT_TOP
        ys = np.arange(top, STY + 0.1, 1.5)
        r = col_r(ys)
        for u in np.linspace(-0.92, 0.92, 7):
            t = 0.12 + 0.78 * smooth(0.35, -1.0, u) + 0.22 * smooth(0.6, 1.0, u)
            t = t * (0.9 + 0.1 * np.sin(ys * 0.7 + i + u * 5))
            plate.stroke(np.stack([cx + u * r, ys], 1), 1.55 * t, None, taper=1.2)
        plate.stroke(np.stack([cx - r - 0.2, ys], 1), 0.9, None, taper=1)
        plate.stroke(np.stack([cx + r + 0.2, ys], 1), 0.45, None, taper=1)
        for yj in np.arange(top + 11 + 3 * (i % 2), STY - 4, 13):
            rr = col_r(yj)
            xs = np.linspace(cx - rr, cx + rr, 8)
            plate.stroke(np.stack([xs, yj + 0.9 * np.sqrt(np.clip(1 - ((xs - cx) / rr) ** 2, 0, 1))], 1),
                         0.55, None, taper=1)
        if i == 5:
            jag = BROKEN_JAG + [cx, 0]
            plate.stroke(jag, 0.9, None, taper=0.8)
            for u in np.linspace(-0.9, 0.9, 7):
                yt = np.interp(cx + u * 6, jag[:, 0], jag[:, 1])
                ys2 = np.arange(yt + 0.6, top, 1.2)
                if len(ys2) > 1:
                    plate.stroke(np.stack([cx + u * col_r(ys2), ys2], 1),
                                 1.5 * (0.12 + 0.78 * smooth(0.35, -1, u)), None, taper=0.5)
        else:     # capital: echinus and abacus
            ech = np.linspace(-1, 1, 9)
            for yy in np.arange(180.5, 184.3, 1.2):
                rr = 5.8 + 2.6 * (184.2 - yy) / 3.7
                P = np.stack([cx + ech * rr, yy + 0.6 * (1 - ech ** 2)], 1)
                plate.stroke(P, 1.1 * (0.3 + 0.7 * smooth(0.4, -1, ech)), None, taper=1)
            for yy in [177.2, 178.6, 180.0]:
                plate.stroke(np.array([(cx - 9.6, yy), (cx + 9.6, yy)]), 0.5 if yy < 180 else 1.2, None, taper=0.8)
            plate.stroke(np.array([(cx - 9.8, 176.6), (cx - 9.8, 180.2)]), 0.7, None, taper=0.3)

    def ent_line(y, w, x0=ENT_X0):
        xs = np.arange(x0, ENT_X1 + 3, 1.5)
        xs = xs[xs < entab_break(y) - 0.6]
        if len(xs) < 2:
            return
        P = np.stack([xs, np.full_like(xs, y)], 1)
        plate.stroke(P, w * (0.85 + 0.15 * N1(3, 0.3)(xs + y * 9)), None, taper=0.8)

    ent_line(176.5, 1.6)
    ent_line(170.6, 0.9)
    for y in np.arange(171.8, 176, 1.4):
        ent_line(y, 0.35)
    ent_line(160.8, 1.8)
    ent_line(169.8, 0.6)
    for y in np.arange(155.0, 160, 1.3):
        ent_line(y, 0.45, ENT_X0 - 3)
    ent_line(154.3, 0.8, ENT_X0 - 3.5)
    trig = sorted([c for c in COLS[:4]] + [c + 15 for c in COLS[:4]])
    for tx in trig:
        if tx + 3 > entab_break(165) - 1:
            continue
        for gx in [tx - 2.2, tx, tx + 2.2]:
            plate.stroke(np.array([(gx, 161.8), (gx, 169.4)]), 0.95 if gx != tx + 2.2 else 0.5, taper=0.4)
        plate.stroke(np.array([(tx - 3.3, 161.8), (tx - 3.3, 169.4)]), 0.5, taper=0.3)
    for tx in trig[:-1]:
        mx = tx + 7.5
        if mx + 4 > entab_break(165) - 1:
            continue
        for yy in np.arange(162.6, 169.2, 1.5):
            plate.stroke(np.array([(mx - 3.4, yy), (mx + 3.4, yy)]), 0.4, taper=0.8)
    plate.stroke(np.array([(ENT_X0 - 3.4, 154.2), (ENT_X0 - 3.4, 160.6)]), 0.8, taper=0.3)
    plate.stroke(np.array([(ENT_X0 - 0.2, 160.6), (ENT_X0 - 0.2, 177.0)]), 0.9, taper=0.3)
    ys = np.linspace(154, 177, 14)
    plate.stroke(np.stack([entab_break(ys) + 0.2, ys], 1), 0.9, taper=0.5)
    ax, ay = PED_APEX
    rake = np.stack([np.linspace(ENT_X0 - 4.5, ax - 7, 30), np.zeros(30)], 1)
    rake[:, 1] = ped_top(rake[:, 0])
    for off, w in [(0.2, 0.8), (1.5, 0.45), (2.7, 0.45), (3.9, 1.6)]:
        P = rake + [0, off]
        plate.stroke(P, w, None, taper=1)
    for y in np.arange(140, 153.6, 1.6):
        xs = np.arange(ENT_X0 + 4, ax, 1.5)
        P = np.stack([xs, np.full_like(xs, y)], 1)
        ok = (y > ped_top(xs) + 5) & (xs < np.interp(y, PED_BREAK[::-1, 1], PED_BREAK[::-1, 0]) - 1.0)
        plate.stroke(P, 0.9 + 0.4 * smooth(140, 153, y), ok, taper=0.8)
    plate.stroke(PED_BREAK, 0.9, taper=0.5)
    for x, y, s in [(140, 257, 3), (344, 258.5, 2), (134, 258, 2), (126, 257.5, 2.6), (362, 258, 2)]:
        a = np.linspace(np.pi, 2 * np.pi, 6)
        plate.stroke(np.stack([x + s * np.cos(a), y + s * 0.6 * np.sin(a)], 1), 0.9, taper=0.8)
        plate.stroke(np.array([(x - s, y + 0.3), (x + s, y + 0.3)]), 1.0, taper=0.8)


def draw_drum():
    cx, cy, hl, r = DRUM
    for v in np.linspace(-0.9, 0.9, 7):
        xs = np.arange(cx - hl, cx + hl, 1.5)
        t = 0.15 + 0.75 * smooth(-0.2, 1.0, v)
        P = np.stack([xs, np.full_like(xs, cy + v * r)], 1)
        plate.stroke(P, 1.5 * t, inside(ID_DRUM, P, 0), taper=1)
    a = np.linspace(-np.pi / 2, np.pi / 2, 12)
    plate.stroke(np.stack([cx + hl + 1.6 * np.cos(a), cy + r * np.sin(a)], 1), 0.8, taper=0.6)
    plate.stroke(np.stack([cx - hl - 1.6 * np.cos(a), cy + r * np.sin(a)], 1), 0.9, taper=0.6)
    plate.stroke(np.array([(cx - hl, cy - r), (cx + hl, cy - r)]), 0.6, taper=1)
    plate.stroke(np.array([(cx - hl - 3, cy + r + 0.4), (cx + hl + 3, cy + r + 0.4)]), 1.4, taper=2)


# ---------------------------------------------------------------- cypresses
def draw_cypress(c, oid, base_dark=0.95):
    for y in np.arange(c.ty, c.by + 0.1, 1.8):
        hw = max(float(c.hw(y)), 0.7)
        xc = float(c.center(y))
        n = max(1, int(2 * hw / 2.2))
        for s in np.linspace(-1, 1, n) + rng.uniform(-0.25, 0.25, n) / n:
            x = xc + s * hw + rng.uniform(-0.6, 0.6)
            yy = y + rng.uniform(-0.6, 0.6)
            t = base_dark - 0.5 * smooth(0.2, 1.05, s) + 0.06 * rng.normal()
            ang = -np.pi / 2 + 0.55 * s + rng.normal(0, 0.12)
            L = rng.uniform(4.0, 6.5)
            p = np.array([x, yy])
            plate.spindle(p, p + L * np.array([np.cos(ang), np.sin(ang)]), 2.3 * float(np.clip(t, 0, 1)),
                          -0.7 * np.sign(s + 1e-3), lambda P: unhidden(oid, P, 1))
    for y in np.arange(c.ty + 6, c.by - 6, 7.0):     # lit sprays on the sunward edge
        xc = float(c.center(y) + c.hw(y) * 0.85)
        a = np.linspace(-0.4, 0.6, 5)
        P = np.stack([xc + 2.2 * np.cos(a), y - 3 + 3 * np.sin(a)], 1)
        plate.stroke(P, 0.7, unhidden(oid, P, 1), taper=1)
    plate.stroke(np.array([(c.bx, c.by - 2), (c.bx + 0.3, c.by + 1.5)]), 1.6, taper=0.3)


# ---------------------------------------------------------------- rocks
LIGHT = np.array([0.75, -0.66])


def draw_rock(rk):
    c = rk.c
    fade = lambda X, Y: np.minimum(edge(X, Y, 44), vignette(X, Y, 1.32))
    split = c[0] + rk.rx * 0.18
    span = max(rk.rx, rk.ry) * 1.4
    s = np.arange(-span, span, 1.8)
    for ang, side, sp in [(rk.hatch, -1, 2.4), (rk.hatch + 0.95, 1, 2.7)]:
        d = np.array([np.cos(ang), np.sin(ang)])
        nrm = np.array([-d[1], d[0]])
        for off in np.arange(-span, span, sp):
            Q = c + nrm * off + np.outer(s, d)
            Q[:, 1] += 0.6 * np.sin(s * 0.3 + off)
            rel = (Q - c) / np.array([rk.rx, rk.ry])
            facet = np.sign(Q[:, 0] - split - 0.3 * (Q[:, 1] - c[1]))
            shade = 0.52 - 0.45 * (rel @ LIGHT) + (0.25 if side < 0 else -0.1)
            t = np.clip(shade, 0, 1) * fade(Q[:, 0], Q[:, 1])
            plate.stroke(Q, 1.9 * t, inside(rk.id, Q, 2) & (facet == side), taper=2.2)
        if side < 0:     # crosshatch the deepest shadow
            d2 = np.array([np.cos(ang + 1.35), np.sin(ang + 1.35)])
            n2 = np.array([-d2[1], d2[0]])
            for off in np.arange(-span, span, 3.0):
                Q = c + n2 * off + np.outer(s, d2)
                rel = (Q - c) / np.array([rk.rx, rk.ry])
                facet = np.sign(Q[:, 0] - split - 0.3 * (Q[:, 1] - c[1]))
                t = np.clip(-0.2 - 0.7 * (rel @ LIGHT), 0, 1) * fade(Q[:, 0], Q[:, 1])
                plate.stroke(Q, 1.4 * t, inside(rk.id, Q, 2) & (facet < 0), taper=2)
    P = rk.pts
    Pc = np.concatenate([P, P[:2]])
    nrm = (Pc - c) / [rk.rx, rk.ry]
    nrm /= np.hypot(*nrm.T)[:, None]
    w = (0.6 + 1.7 * np.clip(-(nrm @ LIGHT) + 0.1, 0, 1)) * fade(Pc[:, 0], Pc[:, 1])
    plate.stroke(Pc, w, unhidden(rk.id, Pc, 1), taper=2)
    ts = np.linspace(0, 1, 12)
    top = c + np.array([rk.rx * 0.1, -rk.ry * 0.85])
    bot = c + np.array([rk.rx * 0.35, rk.ry * 0.6])
    Q = top + np.outer(ts, bot - top) + np.stack([1.5 * np.sin(ts * 9), 0 * ts], 1)
    plate.stroke(Q, 1.0 * fade(Q[:, 0], Q[:, 1]), inside(rk.id, Q, 2), taper=2)
    for _ in range(int(rk.rx / 11)):
        a = rng.uniform(-2.6, -0.5)
        x = c[0] + rk.rx * 0.92 * np.cos(a)
        y = c[1] + rk.ry * 0.85 * np.sin(a)
        tuft(x, y + 1.5, rng.uniform(4, 8), float(fade(x, y)))


def tuft(x, y, h, f):
    if f < 0.1:
        return
    for i in range(rng.integers(5, 9)):
        lean = rng.uniform(-0.7, 0.7)
        hh = h * rng.uniform(0.55, 1.1)
        k = np.linspace(0, 1, 6)
        P = np.stack([x + i * 0.8 - 3 + lean * hh * k ** 2 * 1.2, y - hh * k], 1)
        plate.stroke(P, (1.2 * (1 - k) ** 0.7 + 0.05) * f, taper=0.5, wmin=0.15)


# ---------------------------------------------------------------- trees
def draw_trunk(C, w0, w1, oid, dark=-1):
    P, nor, hw, _ = trunk_geom(C, w0, w1)
    fade = edge(P[:, 0], P[:, 1], 40)
    tang = np.stack([nor[:, 1], -nor[:, 0]], 1)
    seg = np.hypot(*np.diff(P, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    bnz = N2(5, 0.12)
    # bark: plates of short curved cuts across the trunk, crowding into the shadow side
    for sv in np.arange(0.8, s[-1], 1.45):
        i = min(np.searchsorted(s, sv), len(P) - 1)
        u = np.linspace(-1, 1, 11)
        Q = P[i] + np.outer(u * hw[i] * 0.98, nor[i]) + np.outer(1.1 * (1 - u ** 2), tang[i])
        t = 0.10 + 0.95 * smooth(-0.35, 0.9, u * dark) + 0.3 * bnz(Q[:, 0] * 2, Q[:, 1] * 2)
        brk = np.sin(sv * 0.9 + u * 3 + 2 * bnz(Q[:, 0], Q[:, 1])) > -0.75
        plate.stroke(Q, 1.75 * np.clip(t, 0, 1) * fade[i], unhidden(oid, Q, 0) & brk, taper=0.7, wmin=0.25)
    # long fissures following the grain on the shadowed half
    for u in np.linspace(0.25, 0.85, 3):
        Q = P + nor * (hw[:, None] * u * dark)
        Q = Q + nor * 0.5 * np.sin(s[:, None] * 0.35 + u * 7)
        plate.stroke(Q, 0.9 * fade, unhidden(oid, Q, 0), taper=3)
    for side in (1, -1):
        Q = P + nor * (hw[:, None] * side)
        ww = (0.6 + 0.9 * (side == dark)) * fade
        plate.stroke(Q, ww, unhidden(oid, Q, 1), taper=4)


def draw_clump(c):
    cx, cy, rx, ry = c.cx, c.cy, c.rx, c.ry
    sp = 2.0
    gx, gy = np.meshgrid(np.arange(cx - rx * 1.2, cx + rx * 1.2, sp), np.arange(cy - ry * 1.25, cy + ry * 1.2, sp * 0.85))
    gx = gx.ravel() + rng.uniform(-0.7, 0.7, gx.size)
    gy = gy.ravel() + rng.uniform(-0.5, 0.5, gy.size)
    u, v = (gx - cx) / rx, (gy - cy) / ry
    if c.kind == "pine":
        tone = 0.16 + 0.86 * smooth(-0.5, 0.55, v) + 0.12 * smooth(0.3, -1.0, u)
    else:
        tone = 0.14 + 0.82 * smooth(-0.65, 0.75, v - 0.35 * u)
    tone = tone + 0.09 * rng.normal(size=gx.size)
    fade = edge(gx, gy, 34)
    keep = inside(c.id, np.stack([gx, gy], 1), 1) & (rng.uniform(size=gx.size) < 0.25 + 0.85 * tone)
    for x, y, t, f, uu in zip(gx[keep], gy[keep], tone[keep], fade[keep], u[keep]):
        t = float(np.clip(t, 0, 1)) * f
        if t < 0.1:
            continue
        vis = lambda P: unhidden(c.id, P, 0)
        p = np.array([x, y])
        if c.kind == "pine":       # needle tufts: small fans splayed outward
            for a in rng.uniform(-0.45, 0.45, 2) + (-np.pi / 2 + 1.1 * uu + rng.choice([0, np.pi]) * (t > 0.6)):
                L = rng.uniform(2.6, 4.0)
                plate.spindle(p, p + L * np.array([np.cos(a), np.sin(a)]), 1.5 * t, 0.2, vis)
        else:                       # leaves: small curved crescents
            a = rng.uniform(0, np.pi)
            L = rng.uniform(2.4, 3.4)
            d = 0.5 * L * np.array([np.cos(a), np.sin(a)])
            plate.spindle(p - d, p + d, 1.7 * t, 0.8, vis)
    # heavy shadow along the underside; broken, leafy scallops along the lit top
    a = c.a
    edge_pts = np.concatenate([c.pts, c.pts[:1]])
    aa = np.concatenate([a, a[:1]])
    under = smooth(0.1, 0.8, np.sin(aa))
    w = (0.2 + 1.9 * under) * edge(edge_pts[:, 0], edge_pts[:, 1], 34)
    plate.stroke(edge_pts, w, unhidden(c.id, edge_pts, 1), taper=2, wmin=0.3)
    for i in range(0, len(c.pts), 2):
        if np.sin(a[i]) > -0.05 or rng.uniform() < (0.25 if c.kind == "pine" else 0.75):
            continue
        p = c.pts[i]
        nn = (p - [cx, cy]) / [rx, ry]
        ang = np.arctan2(nn[1], nn[0])
        k = np.linspace(ang - 1.3, ang + 1.3, 6)
        rr = rng.uniform(1.4, 2.4)
        Q = np.stack([p[0] - rr * np.cos(ang) * 0.6 + rr * np.cos(k), p[1] - rr * np.sin(ang) * 0.6 + rr * np.sin(k)], 1)
        plate.stroke(Q, 0.75 * float(edge(p[0], p[1], 34)), unhidden(c.id, Q, 1), taper=1)


# ---------------------------------------------------------------- birds & beach
BIRDS = [(420, 92, 7.0, 0.1), (443, 80, 5.2, -0.15), (461, 98, 4.2, 0.2), (392, 108, 3.4, 0.0),
         (528, 120, 7.5, -0.1), (566, 147, 5.0, 0.15), (650, 70, 4.4, 0.05), (668, 84, 3.4, -0.2),
         (478, 66, 3.0, 0.1)]


def draw_bird(x, y, s, rot):
    k = np.linspace(-1, 1, 15)
    bx = k * s
    by = -0.42 * s * np.abs(k) ** 0.6 * (1 - 0.35 * np.abs(k) ** 3) + 0.15 * s * np.abs(k) ** 4
    c, sn = np.cos(rot), np.sin(rot)
    P = np.stack([x + bx * c - by * sn, y + bx * sn + by * c], 1)
    w = (0.3 + 1.15 * (1 - np.abs(k)) ** 0.8) * min(1.0, s / 5 + 0.35)
    plate.ribbon(P, w)


def draw_beach():
    n = 0
    tries = 0
    while n < 700 and tries < 20000:
        tries += 1
        x, y = rng.uniform(140, 830), rng.uniform(345, 404)
        if y < shore(x) + 3 + rng.uniform(0, 5) or not inside(ID_SEA, np.array([[x, y]]), 2)[0]:
            continue
        f = float(vignette(x, y, 1.02))
        dens = f * (0.25 + 0.75 * smooth(shore(x) + 30, shore(x) + 4, y))
        if rng.uniform() > dens:
            continue
        plate.dot(x, y, rng.uniform(0.35, 0.7) * (0.6 + 0.4 * f))
        n += 1


# ================================================================ compose
def main():
    draw_sun()
    draw_sky()
    draw_mountains()
    draw_sea()
    draw_boat()
    draw_land()
    for c, i in zip(CYP_BACK, ID_CYP_BACK):
        draw_cypress(c, i)
    draw_temple()
    draw_drum()
    draw_cypress(CYP_FRONT, ID_CYP_FRONT)
    for c, i in zip(CYP_HEAD, ID_CYP_HEAD):
        draw_cypress(c, i, 0.88)
    draw_beach()
    draw_trunk(*OAK_TRUNK, ID_OAK_TRUNK, dark=-1)
    for C, a, b in OAK_LIMBS:
        draw_trunk(C, a, b, ID_OAK_TRUNK, dark=1)
    draw_trunk(*PINE_TRUNK, ID_PINE_TRUNK, dark=-1)
    for C, a, b in PINE_LIMBS:
        draw_trunk(C, a, b, ID_PINE_TRUNK, dark=1)
    for rk in ROCKS:
        draw_rock(rk)
    for c in OAK + PINE:
        draw_clump(c)
    for b in BIRDS:
        draw_bird(*b)

    m = XS >= FAR_X0
    q = np.round(np.stack([XS[m], far_y[m]], 1) * 10).astype(int)
    clip_d = (f"M0 0H{FAR_X0}V{HORIZON:.0f}H0z" + f"M{_num(q[0, 0])} 0H960V{_num(q[-1, 1])}" +
              "L" + _join(q[::-1].ravel()) + "z")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 400" width="960" height="400" '
        'role="img" aria-label="Engraved bookplate: a ruined temple and cypresses on an Italian '
        'coast beneath a vermilion sun">',
        f'<defs><clipPath id="s"><path d="{clip_d}"/></clipPath></defs>',
        f'<path fill="{RED}" clip-path="url(#s)" d="{"".join(plate.paths["sun"])}"/>',
        f'<path fill="{RED}" d="{"".join(plate.paths["red"])}"/>',
        f'<path fill="{INK}" d="{"".join(plate.paths["ink"])}"/>',
        "</svg>",
    ]
    out = Path(__file__).resolve().parent.parent / "public" / "exlibris.svg"
    out.write_text("\n".join(svg) + "\n")
    print(f"{out}: {out.stat().st_size / 1024:.0f} KiB, {len(plate.paths['ink'])} ink marks")


if __name__ == "__main__":
    main()
