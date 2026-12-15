#!/usr/bin/env python3
"""Six engraved chart islands for the shared reading world.

Each island is a small hand-plotted engraving in the manner of an antique French sea
chart: near-black ink on transparent paper, a touch of vermilion, a rocky islet with
ripples beneath. Shapes are plotted by hand as point lists; tone comes from clipped
hatching. Objects occlude what lies behind them through SVG masks that cut a hair of
paper around every later silhouette, so nothing needs a white fill.

    python3 scripts/islands.py          # writes public/islands/*.svg
"""
import math
import random
from pathlib import Path

INK, RED = "#28251f", "#ce4829"
W, H = 370, 190
OUT = Path(__file__).resolve().parent.parent / "public" / "islands"


def f(v):
    s = f"{v:.1f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return "0" if s == "-0" else s


def pd(pts, close=True):
    out = "M" + f(pts[0][0]) + " " + f(pts[0][1])
    for x, y in pts[1:]:
        out += "L" + f(x) + " " + f(y)
    return out + ("Z" if close else "")


# ---------------------------------------------------------------- geometry
def arc(cx, cy, rx, ry, a0, a1, n=24):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def bez(p0, p1, p2, p3, n=16):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def densify(pts, step=3.0):
    out = [pts[0]]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step))
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(1, n + 1)]
    return out


def inside(pt, poly):
    x, y = pt
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi:
            c = not c
        j = i
    return c


class Art:
    def __init__(self, seed):
        self.objs, self.defs, self.n = [], [], 0
        self.r = random.Random(seed)

    def uid(self, p="c"):
        self.n += 1
        return f"{p}{self.n}"

    # every object is a painter's layer; later silhouettes mask earlier layers
    def obj(self, sil=None, gap=1.4):
        o = {"sil": sil, "body": [], "gap": gap, "id": None}
        self.objs.append(o)
        return o["body"]

    def clip(self, d):
        i = self.uid()
        self.defs.append(f'<clipPath id="{i}"><path d="{d}"/></clipPath>')
        return i

    def wob(self, pts, amp=0.35, step=3.0):
        r = self.r
        ph = [r.uniform(0, 6.3) for _ in range(3)]
        d = densify(pts, step)
        out = []
        s = 0.0
        for i, (x, y) in enumerate(d):
            if i:
                s += math.hypot(x - d[i - 1][0], y - d[i - 1][1])
            a = d[max(0, i - 1)]
            b = d[min(len(d) - 1, i + 1)]
            nx, ny = -(b[1] - a[1]), b[0] - a[0]
            l = math.hypot(nx, ny) or 1
            k = amp * (math.sin(s * .21 + ph[0]) * .5 + math.sin(s * .53 + ph[1]) * .3 + math.sin(s * 1.3 + ph[2]) * .2)
            out.append((x + nx / l * k, y + ny / l * k))
        return out

    def ribbon(self, pts, w, taper=0.25, col=INK, wmin=0.25, amp=0.3):
        """A graver's line: a filled polygon that swells mid-stroke and thins at the ends."""
        P = self.wob(pts, amp)
        L = [0.0]
        for a, b in zip(P, P[1:]):
            L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        tot = L[-1] or 1
        lt, rt = [], []
        for i, (x, y) in enumerate(P):
            a = P[max(0, i - 1)]
            b = P[min(len(P) - 1, i + 1)]
            nx, ny = -(b[1] - a[1]), b[0] - a[0]
            l = math.hypot(nx, ny) or 1
            t = L[i] / tot
            k = min(1.0, t / taper, (1 - t) / taper) if taper else 1.0
            h = max(wmin, w * max(k, 0) ** 0.6) / 2
            lt.append((x + nx / l * h, y + ny / l * h))
            rt.append((x - nx / l * h, y - ny / l * h))
        return f'<path fill="{col}" d="{pd(lt + rt[::-1])}"/>'

    def outline(self, pts, w, col=INK):
        """Closed contour drawn as one swelling ribbon (no taper)."""
        return self.ribbon(list(pts) + [pts[0]], w, taper=0, col=col)

    def fill(self, pts, col=INK):
        return f'<path fill="{col}" d="{pd(pts)}"/>'

    def strokes(self, lines, w, col=INK):
        d = "".join(pd(self.wob(l, 0.2, 5), False) for l in lines if len(l) > 1)
        return f'<path fill="none" stroke="{col}" stroke-width="{f(w)}" stroke-linecap="round" stroke-linejoin="round" d="{d}"/>'

    def hatch(self, region, ang, sp, w, tone=None, thr=0.0, col=INK, box=None, jit=0.25):
        """Parallel engraved lines at `ang` degrees, clipped to `region` (point list).
        Where tone(x, y) falls under a per-line threshold the line breaks off."""
        r = self.r
        cid = self.clip(pd(region))
        xs = [p[0] for p in region]
        ys = [p[1] for p in region]
        x0, y0, x1, y1 = box or (min(xs), min(ys), max(xs), max(ys))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        D = math.hypot(x1 - x0, y1 - y0) / 2 + 2
        dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        nx, ny = -dy, dx
        lines = []
        k = -D
        while k < D:
            off = k + r.uniform(-jit, jit) * sp
            lt = thr + r.uniform(0, 0.35) if tone else -1
            run = []
            t = -D
            while t <= D:
                x, y = cx + nx * off + dx * t, cy + ny * off + dy * t
                ok = x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2 and (tone is None or tone(x, y) > lt)
                if ok:
                    run.append((x, y))
                elif run:
                    lines.append(run)
                    run = []
                t += 2
            if run:
                lines.append(run)
            k += sp
        lines = [[l[0], l[-1]] for l in lines if len(l) > 1]  # each run is straight
        d = "".join(pd(l, False) for l in lines if len(l) > 1)
        return (f'<path clip-path="url(#{cid})" fill="none" stroke="{col}" stroke-width="{f(w)}" '
                f'stroke-linecap="round" d="{d}"/>')

    def svg(self, label):
        for o in self.objs:
            if o["sil"]:
                o["id"] = self.uid("s")
                self.defs.append(f'<path id="{o["id"]}" d="{pd(o["sil"])}" stroke-width="{f(o["gap"] * 2)}"/>')
        body = []
        for i, o in enumerate(self.objs):
            later = [p for p in self.objs[i + 1:] if p["sil"]]
            inner = "".join(o["body"])
            if not inner:
                continue
            if later:
                mid = self.uid("m")
                uses = "".join(f'<use href="#{p["id"]}"/>' for p in later)
                self.defs.append(
                    f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
                    f'<rect width="{W}" height="{H}" fill="#fff"/><g fill="#000" stroke="#000" '
                    f'stroke-linejoin="round">{uses}</g></mask>')
                body.append(f'<g mask="url(#{mid})">{inner}</g>')
            else:
                body.append(inner)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
                f'role="img" aria-label="{label}">\n<defs>{"".join(self.defs)}</defs>\n'
                + "\n".join(body) + "\n</svg>\n")


# ---------------------------------------------------------------- shared ground
def water(A, cx=185, top=150, rx=178, ry=34, dens=1.0):
    r = A.r
    thin, thick = [], []
    y = top
    while y < 188:
        e = (y - top + 4) / ry
        hw = rx * math.sqrt(max(0, 1 - e * e))
        x = cx - hw + r.uniform(0, 8)
        while x < cx + hw:
            near = 1 - abs(x - cx) / (hw + 1)
            ln = r.uniform(4, 15) * (0.6 + near)
            if r.random() < (0.35 + 0.6 * near) * dens:
                (thick if near > 0.55 and r.random() < .6 else thin).append([(x, y), (x + ln, y + r.uniform(-.3, .3))])
            x += ln + r.uniform(3, 10) / (0.5 + near)
        y += 3.1 + (y - top) * 0.06
    A.obj().extend([A.strokes(thin, 0.75), A.strokes(thick, 1.15)])


def rock(A, x, y, w, h):
    r = A.r
    pts = [(x - w / 2, y)] + [(x - w / 2 + w * t + r.uniform(-1, 1), y - h * math.sin(math.pi * t) ** .7 + r.uniform(-.8, .8))
                              for t in (0.15, 0.35, 0.55, 0.75, 0.9)] + [(x + w / 2, y)]
    b = A.obj(pts, 1.0)
    b.append(A.hatch(pts, 75, 1.8, 0.8, tone=lambda px, py: (px - x) / w + 0.3))
    b.append(A.ribbon(pts, 1.4, taper=0.1))
    b.append(A.ribbon([(x - w / 2 - 3, y + .6), (x + w / 2 + 4, y + .6)], 1.3))


def island(A, x0, x1, top, base=160, bumps=()):
    """Rocky islet whose flat top runs x0..x1 at `top`, cliffs dropping to `base`."""
    r = A.r
    water(A, cx=(x0 + x1) / 2, top=base - 8, rx=(x1 - x0) / 2 + 70)
    topl = [(x, top + r.uniform(-.6, .6) + sum(a * math.exp(-((x - bx) / bw) ** 2) for bx, bw, a in bumps))
            for x in range(int(x0), int(x1) + 1, 5)]
    right = [(x1 + 4, top + 3), (x1 + 7, top + 9), (x1 + 6, top + 13), (x1 + 12, base - 6), (x1 + 15, base - 1), (x1 + 20, base)]
    bottom = []
    x = x1 + 20
    while x > x0 - 20:
        bottom.append((x, base + r.uniform(-1.2, 1.2)))
        x -= r.uniform(5, 9)
    left = [(x0 - 20, base), (x0 - 14, base - 2), (x0 - 11, base - 7), (x0 - 6, top + 12), (x0 - 6, top + 7), (x0 - 3, top + 3)]
    sil = topl + right + bottom + left
    b = A.obj(sil, 1.6)
    mid = (x0 + x1) / 2
    hw = (x1 - x0) / 2 + 20

    def tone(x, y):
        return (y - top - 4) / (base - top) * 0.9 + 0.55 * (x - mid) / hw + 0.1

    b.append(A.hatch(sil, 84, 2.1, 0.85, tone=tone, thr=0.0))
    b.append(A.hatch(sil, 8, 2.6, 0.8, tone=tone, thr=0.55))
    # strata cracks and boulders
    for _ in range(int((x1 - x0) / 12)):
        cx = r.uniform(x0 - 8, x1 + 8)
        cy = r.uniform(top + 7, base - 4)
        if inside((cx, cy), sil):
            b.append(A.ribbon([(cx - 5, cy), (cx, cy - r.uniform(-1, 1.5)), (cx + r.uniform(4, 9), cy + .5)], 1.0))
    b.append(A.ribbon(right + bottom + left, 2.0, taper=0.05))
    b.append(A.ribbon(topl, 1.3, taper=0.08))
    # grass ticks along the top
    ticks = []
    for x, y in topl[1:-1]:
        for _ in range(2):
            gx = x + r.uniform(-2.5, 2.5)
            ticks.append([(gx, y + 2.2), (gx + r.uniform(-.8, .8), y + 3.8)])
    b.append(A.strokes(ticks, 0.7))
    b.append(A.ribbon([(x0 - 24, base + 1), (x1 + 24, base + 1)], 1.6, taper=0.2))
    return topl


def column(A, x, y0, y1, w, fl=3):
    """A Doric column, shaded on its right flank."""
    sh = [(x - w / 2, y1), (x - w / 2 + .8, y0 + 2.5), (x + w / 2 - .8, y0 + 2.5), (x + w / 2, y1)]
    cap = [(x - w / 2 - 2, y0), (x + w / 2 + 2, y0), (x + w / 2 + 1, y0 + 2.5), (x - w / 2 - 1, y0 + 2.5)]
    sil = [(x - w / 2 - 2, y0), (x + w / 2 + 2, y0), (x + w / 2, y1), (x - w / 2, y1)]
    b = A.obj(sil, 1.0)
    b.append(A.hatch(sh, 90, 1.5, 0.8, tone=lambda px, py: (px - x) / w + 0.25))
    for i in range(1, fl + 1):
        fx = x - w / 2 + w * i / (fl + 1) - .6
        b.append(A.ribbon([(fx, y0 + 3.5), (fx + .1, y1 - 1)], 0.6, taper=.15))
    b.append(A.ribbon([sh[0], sh[1]], 1.1, taper=.05))
    b.append(A.ribbon([sh[2], sh[3]], 1.4, taper=.05))
    b.append(A.fill(cap))


def cypress(A, x, base, h, w):
    r = A.r
    left, right = [], []
    for i in range(13):
        t = i / 12
        hw = w / 2 * (math.sin(math.pi * min(1, t * 1.25 + .05)) ** .8) * (1 - t * .25)
        y = base - h * t
        left.append((x - hw + r.uniform(-.6, .4), y))
        right.append((x + hw + r.uniform(-.4, .6), y))
    sil = left + [(x + .3, base - h - 2)] + right[::-1]
    b = A.obj(sil, 1.2)
    b.append(A.hatch(sil, 62, 1.9, 1.05))
    b.append(A.hatch(sil, -55, 2.1, 0.9, tone=lambda px, py: (px - x) / w + .45))
    flecks = []
    for _ in range(int(h / 4)):
        fy = r.uniform(base - h * .9, base - 4)
        fx = x - w * .25 + r.uniform(-1.5, 1.5)
        flecks.append([(fx, fy), (fx - 1.5, fy + 2)])
    b.append(A.outline(sil, 1.3))
    b.append(A.ribbon([(x, base), (x, base + 3)], 1.6))


# ---------------------------------------------------------------- the islands
def meditations():
    A = Art(161)
    sun = A.obj()
    SX, SY, SR = 252, 50, 30
    circ = arc(SX, SY, SR, SR, 0, 360, 48)
    sun.append(A.fill(circ, RED))
    sun.append(A.hatch(circ, 0, 3.4, 0.7, col="#28251f", tone=lambda x, y: (y - SY) / SR - .15))
    island(A, 70, 300, 138, 162, bumps=((95, 18, -3), (285, 14, -2)))
    cypress(A, 104, 138, 66, 13)
    cypress(A, 86, 138, 44, 10)
    # temple, back to front
    cella = [(158, 92), (272, 92), (272, 129), (158, 129)]
    b = A.obj(cella)
    b.append(A.hatch(cella, 0, 1.6, 1.0))
    b.append(A.hatch(cella, 90, 2.4, 0.8))
    for k in range(6):
        column(A, 162 + k * 21.2, 92, 129, 10)
    # entablature and pediment
    ent = [(152, 92), (278, 92), (278, 82), (152, 82)]
    b = A.obj(ent)
    b.append(A.outline(ent, 1.2))
    b.append(A.ribbon([(153, 87), (277, 87)], 0.9, taper=.02))
    tri = []
    for k in range(14):
        tx = 158 + k * 8.8
        tri.append([(tx, 82.8), (tx, 86.4)])
        tri.append([(tx + 1.4, 82.8), (tx + 1.4, 86.4)])
    b.append(A.strokes(tri, 0.9))
    b.append(A.hatch(ent, 0, 1.7, 0.7, box=(152, 88, 278, 92)))
    ped = [(147, 81), (215, 56), (283, 81)]
    b = A.obj(ped + [(283, 83), (147, 83)])
    tym = [(158, 79), (215, 60.5), (272, 79)]
    b.append(A.hatch(tym, 0, 1.6, 0.75, tone=lambda x, y: .6 + (x - 215) / 120))
    b.append(A.outline(ped + [(283, 83), (147, 83)], 1.5))
    b.append(A.ribbon(tym + [tym[0]], 0.9, taper=0))
    acro = [(213, 56), (215, 51), (217, 56)]
    b.append(A.fill(acro))
    # steps
    for i, (a, c, y) in enumerate(((150, 280, 129), (146, 284, 133), (142, 288, 137))):
        st = [(a, y), (c, y), (c, y + 4), (a, y + 4)]
        b = A.obj(st, 0.8)
        b.append(A.hatch(st, 0, 1.4, 0.7, box=(a, y + 2.3, c, y + 4)))
        b.append(A.outline(st, 1.0))
    # a fallen drum in the grass
    drum = arc(300, 135, 5, 3.4, 0, 360, 14)
    b = A.obj(drum, 1.0)
    b.append(A.hatch(drum, 90, 1.5, .8, tone=lambda x, y: (x - 300) / 6 + .3))
    b.append(A.outline(drum, 1.1))
    return A.svg("Engraved island: a Greek temple between cypresses beneath a vermilion sun")


def mushroom(A, cx, top, rim, span, stem_w, ground, lean=0, spots=()):
    r = A.r
    hw = span / 2
    cap = bez((cx - hw, rim), (cx - hw * .95, top - (rim - top) * .3), (cx + hw * .95, top - (rim - top) * .3), (cx + hw, rim), 30)
    under = bez((cx + hw, rim), (cx + hw * .5, rim + (rim - top) * .22), (cx - hw * .5, rim + (rim - top) * .22), (cx - hw, rim), 16)
    sx = cx + lean
    stem = bez((sx - stem_w * .45, rim + 2), (sx - stem_w * .38, (rim + ground) / 2), (sx - stem_w * .72, ground - 6), (sx - stem_w * .62, ground), 10) + \
        bez((sx + stem_w * .62, ground), (sx + stem_w * .72, ground - 6), (sx + stem_w * .38, (rim + ground) / 2), (sx + stem_w * .45, rim + 2), 10)
    b = A.obj(stem, 1.1)
    b.append(A.hatch(stem, 90, 1.7, 0.85, tone=lambda x, y: (x - sx) / stem_w + .25))
    b.append(A.hatch(stem, 20, 2.6, 0.7, tone=lambda x, y: (x - sx) / stem_w + (y - rim) / (ground - rim) * .3 - .05))
    b.append(A.outline(stem, 1.4))
    if stem_w > 18:
        ry = rim + (ground - rim) * .22
        skirt = bez((sx - stem_w * .62, ry), (sx - stem_w * .3, ry + 6), (sx + stem_w * .3, ry + 6), (sx + stem_w * .62, ry), 10)
        b.append(A.ribbon(skirt, 1.4, taper=.1))
        b.append(A.ribbon([(sx - stem_w * .55, ry - 1.5)] + skirt[2:-2] + [(sx + stem_w * .55, ry - 1.5)], .8, taper=.1))
    capsil = cap + under[1:]
    b = A.obj(capsil, 1.3)
    holes = [arc(cx + dx * hw, top + dy * (rim - top), rr, rr * .8, 0, 360, 12) for dx, dy, rr in spots]
    d = pd(cap + under[1:]) + "".join(pd(h[::-1]) for h in holes)
    b.append(f'<path fill="{RED}" fill-rule="evenodd" d="{d}"/>')
    gills = [(x, y) for x, y in under] + [(cx + hw, rim)]
    b.append(A.hatch(cap, 35, 2.2, 0.9, tone=lambda x, y: (x - cx) / hw * .8 + (y - top) / (rim - top) * .5 - .25))
    # radiating gills under the brim
    gl = []
    for i in range(1, 16):
        t = i / 16
        gx, gy = under[int(t * (len(under) - 1))]
        gl.append([(sx + (gx - sx) * .25, rim + (gy - rim) * .2 + 2), (gx, gy - .5)])
    gs = A.uid()
    b.append(A.fill(under + [under[0]], INK))
    b.append(A.strokes(gl, 0.6, col=RED))
    for h in holes:
        b.append(A.outline(h, 0.9))
    b.append(A.ribbon(cap, 2.0, taper=.04))
    b.append(A.ribbon(under, 1.4, taper=.04))


def alice():
    A = Art(1865)
    topl = island(A, 70, 300, 140, 163, bumps=((150, 30, -2),))
    mushroom(A, 300, 96, 112, 50, 11, 140, lean=-2, spots=((-.45, .45, 3.2), (.05, .2, 3.6), (.5, .5, 2.6), (-.1, .7, 2.2)))
    mushroom(A, 196, 30, 84, 148, 26, 140, lean=4,
             spots=((-.62, .55, 7), (-.3, .2, 8.5), (.1, .08, 7.5), (.45, .3, 8), (.75, .7, 5), (-.05, .6, 6), (.3, .75, 5.5), (-.85, .85, 3.5)))
    mushroom(A, 118, 112, 124, 28, 7, 140, lean=1, spots=((-.4, .5, 2.2), (.25, .3, 2.5)))
    # a tiny rabbit with a pocket watch
    body = arc(84, 132, 5.5, 7.2, 0, 360, 18)
    b = A.obj(body, 1)
    b.append(A.hatch(body, 70, 1.6, .7, tone=lambda x, y: (x - 84) / 6 + .1))
    b.append(A.outline(body, 1.1))
    head = arc(87, 120.5, 4, 3.6, 0, 360, 14)
    b = A.obj(head, 1)
    b.append(A.outline(head, 1.0))
    b.append(A.fill(arc(89, 119.8, .7, .7, 0, 360, 6)))
    for ex, tx, ty in ((85.2, 82.5, 105), (88, 89.5, 106)):
        ear = [(ex - 1.3, 118), (tx - 1.4, ty + 4), (tx, ty), (tx + 1.4, ty + 4), (ex + 1.3, 118)]
        b = A.obj(ear, .8)
        b.append(A.outline(ear, .9))
    b = A.obj()
    b.append(A.ribbon([(80, 139.3), (90, 139.3)], 1.3, taper=.2))
    watch = arc(93, 128, 2.6, 2.6, 0, 360, 12)
    b = A.obj(watch, .8)
    b.append(A.fill(watch, RED))
    b.append(A.outline(watch, .8))
    b.append(A.strokes([[(93, 128), (93, 126.3)], [(93, 128), (94.3, 128)], [(93, 125.4), (90, 123.5)]], .6))
    # grass and toadstool tufts
    tuf = []
    for x in (60, 140, 160, 245, 262, 330):
        for k in range(5):
            tuf.append([(x + k * 1.6, 139), (x + k * 1.6 + A.r.uniform(-2, 2), 139 - A.r.uniform(3, 6))])
    A.obj().append(A.strokes(tuf, .8))
    return A.svg("Engraved island: outsized spotted vermilion mushrooms and a tiny rabbit with a pocket watch")


def tree(A, cx, cy, R, trunk_base, lobes=7):
    r = A.r
    tk = [(cx - 3.5, trunk_base), (cx - 2.5, cy + R * .4), (cx - 6, cy + R * .2), (cx + 6, cy + R * .2), (cx + 2.5, cy + R * .4), (cx + 3.5, trunk_base)]
    b = A.obj(tk, 1)
    b.append(A.fill(tk))
    pts = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        bump = abs(math.sin(lobes * a / 2 + 0.4)) ** .5
        rr = R * (0.86 + 0.14 * bump) + r.uniform(-.5, .5)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a) * .88))
    b = A.obj(pts, 1.4)
    tone = lambda x, y: ((x - cx) * .6 + (y - cy) * .8) / R + .25
    b.append(A.hatch(pts, 45, 1.9, .9, tone=tone, thr=-.2))
    b.append(A.hatch(pts, -40, 2.2, .8, tone=tone, thr=.35))
    # leaf-cluster scallops
    sc = []
    for _ in range(int(R * 1.4)):
        a = r.uniform(0, 2 * math.pi)
        d = R * math.sqrt(r.uniform(0.05, .8))
        x, y = cx + d * math.cos(a), cy + d * math.sin(a) * .88
        s = r.uniform(2.5, 4.2)
        sc.append(arc(x, y, s, s * .7, 20, 160, 6))
    b.append(A.strokes(sc, .9))
    b.append(A.outline(pts, 1.4))


def pride():
    A = Art(1813)
    island(A, 60, 312, 138, 162)
    tree(A, 300, 100, 24, 138)
    tree(A, 84, 94, 29, 138, lobes=9)
    tree(A, 112, 112, 15, 138, lobes=5)
    # wings
    for x0, x1 in ((118, 152), (248, 282)):
        wing = [(x0, 106), (x1, 106), (x1, 138), (x0, 138)]
        b = A.obj(wing)
        b.append(A.hatch(wing, 0, 3.2, .6))
        b.append(A.hatch(wing, 90, 1.5, .8, box=(x1 - 4, 106, x1, 138)))
        b.append(A.outline(wing, 1.2))
        b.append(A.fill([(x0 - 1.5, 104), (x1 + 1.5, 104), (x1 + 1.5, 107), (x0 - 1.5, 107)]))
        bal = [[(x0 + 2 + k * 3, 101), (x0 + 2 + k * 3, 104)] for k in range(int((x1 - x0) / 3))]
        b.append(A.strokes(bal + [[(x0, 100.6), (x1, 100.6)]], .8))
        for wx in range(x0 + 6, x1 - 4, 9):
            for wy in (111, 124):
                b.append(A.fill([(wx, wy), (wx + 4.5, wy), (wx + 4.5, wy + 4), (wx, wy + 4)]))
                b.append(A.fill([(wx, wy + 5), (wx + 4.5, wy + 5), (wx + 4.5, wy + 9), (wx, wy + 9)]))
    # chimneys and hipped roof
    for cx in (166, 234):
        ch = [(cx - 3.5, 84), (cx - 3.5, 66), (cx + 3.5, 66), (cx + 3.5, 84)]
        b = A.obj(ch, 1)
        b.append(A.hatch(ch, 90, 1.4, .8, tone=lambda x, y, cx=cx: (x - cx) / 7 + .4))
        b.append(A.outline(ch, 1.1))
        b.append(A.fill([(cx - 5, 64), (cx + 5, 64), (cx + 5, 67), (cx - 5, 67)]))
    roof = [(146, 92), (160, 78), (240, 78), (254, 92)]
    b = A.obj(roof + [(254, 93), (146, 93)])
    b.append(A.hatch(roof, 0, 1.75, 1.0))
    b.append(A.hatch(roof, 90, 4.5, .8, tone=lambda x, y: .5))
    b.append(A.outline(roof, 1.3))
    # main block
    blk = [(150, 92), (250, 92), (250, 138), (150, 138)]
    b = A.obj(blk)
    b.append(A.hatch(blk, 0, 2.6, .55, box=(150, 120, 250, 138)))
    b.append(A.hatch(blk, 90, 1.5, .8, box=(245, 92, 250, 138)))
    b.append(A.hatch(blk, 0, 1.3, .8, box=(150, 92, 250, 95)))
    b.append(A.outline(blk, 1.4))
    for wx in (156, 168, 180, 216, 228, 240):
        for wy, wh in ((99, 10), (114, 12)):
            b.append(A.fill([(wx, wy), (wx + 5, wy), (wx + 5, wy + wh * .45), (wx, wy + wh * .45)]))
            b.append(A.fill([(wx, wy + wh * .55), (wx + 5, wy + wh * .55), (wx + 5, wy + wh), (wx, wy + wh)]))
            b.append(A.ribbon([(wx - 1, wy - 1.2), (wx + 6, wy - 1.2)], 1.1, taper=0))
        b.append(A.fill([(wx, 127), (wx + 5, 127), (wx + 5, 134), (wx, 134)]))
    # portico with red door
    por = [(184, 98), (216, 98), (216, 138), (184, 138)]
    b = A.obj(por + [(216, 98), (200, 86), (184, 98)][:0])
    b.append(A.hatch(por, 0, 1.4, .9, box=(186, 102, 214, 138)))
    door = [(196, 122), (204, 122), (204, 138), (196, 138)]
    b.append(A.fill(arc(200, 122, 4, 3.5, 180, 360, 8) + [(204, 138), (196, 138)], RED))
    for k in range(4):
        column(A, 186 + k * 9.3, 101, 138, 3.6, fl=1)
    pd_ = [(182, 101), (200, 88), (218, 101)]
    b = A.obj(pd_)
    b.append(A.hatch(pd_, 0, 1.6, .7, tone=lambda x, y: .4))
    b.append(A.outline(pd_, 1.3))
    # flag above the pediment
    b = A.obj()
    b.append(A.ribbon([(200, 88), (200, 62)], 1.1, taper=.05))
    b.append(A.fill(A.wob([(200.5, 62.5), (214, 64), (210, 66.5), (215, 69.5), (200.5, 69)], .3), RED))
    # steps
    for i in range(3):
        st = [(180 - i * 3, 138 - i * 0), (220 + i * 3, 138)]
    b.append(A.ribbon([(176, 139.5), (224, 139.5)], 1.5, taper=.1))
    return A.svg("Engraved island: an English country manor with a portico between great oaks")


def house(A, x0, x1, eave, apex, lit=(), chim=(), flat=False, tone_shift=0):
    r = A.r
    if flat:
        sil = [(x0, 140), (x0, eave), (x1, eave), (x1, 140)]
    else:
        m = (x0 + x1) / 2
        sil = [(x0, 140), (x0, eave), (x0 - 2, eave), (m, apex), (x1 + 2, eave), (x1, eave), (x1, 140)]
    for cx, ct in chim:
        ch = [(cx - 3, eave), (cx - 3, ct), (cx + 3, ct), (cx + 3, eave)]
        b = A.obj(ch, .9)
        b.append(A.fill(ch))
        b.append(A.fill([(cx - 4, ct - 1.6), (cx + 4, ct - 1.6), (cx + 4, ct + .6), (cx - 4, ct + .6)]))
    b = A.obj(sil, 1.2)
    b.append(A.hatch(sil, 90, 1.7, .95, tone=lambda x, y: .8 + tone_shift))
    b.append(A.hatch(sil, 0, 2.0, .7, tone=lambda x, y: (x - x0) / (x1 - x0) + tone_shift))
    b.append(A.outline(sil, 1.4))
    for wx, wy, ww, wh, on in lit:
        win = [(wx, wy + wh), (wx, wy + 2), (wx + ww / 2, wy - 1), (wx + ww, wy + 2), (wx + ww, wy + wh)]
        b.append(A.fill(win, RED if on else INK))
        if on:
            b.append(A.ribbon([(wx + ww / 2, wy), (wx + ww / 2, wy + wh)], .6, taper=0))
        b.append(A.ribbon([(wx - .8, wy + wh + 1), (wx + ww + .8, wy + wh + 1)], 1.0, taper=0))


def smoke(A, x, y, h, drift):
    r = A.r
    strands = []
    for k in range(4):
        ph = r.uniform(0, 6)
        pts = []
        for i in range(26):
            t = i / 25
            spread = (k - 1.5) * (1 + 4 * t)
            pts.append((x + drift * t ** 1.5 + spread + 2.5 * t * math.sin(t * 9 + ph), y - h * t + spread * .4))
        strands.append(pts)
    b = A.obj()
    for i, s in enumerate(strands):
        b.append(A.ribbon(s, 1.1 if i in (0, 3) else .7, taper=.35))


def jekyll():
    A = Art(1886)
    island(A, 66, 306, 140, 163)
    # moon
    moon = arc(78, 40, 11, 11, 0, 360, 30)
    b = A.obj()
    b.append(A.ribbon(arc(78, 40, 11, 11, 70, 290, 26), 1.6, taper=.3))
    b.append(A.hatch(moon, 0, 2.4, .7, tone=lambda x, y: (x - 82) / 10 - .2))
    smoke(A, 118, 70, 44, 60)
    smoke(A, 236, 64, 40, 54)
    smoke(A, 270, 92, 30, 40)
    # church tower with spire, behind the row
    tower = [(144, 140), (144, 60), (166, 60), (166, 140)]
    b = A.obj(tower)
    b.append(A.hatch(tower, 90, 1.6, .9))
    b.append(A.hatch(tower, 0, 2.4, .6, tone=lambda x, y: (x - 144) / 22))
    b.append(A.outline(tower, 1.3))
    b.append(A.fill([(149, 74), (149, 66), (152, 63), (155, 66), (155, 74)], RED))
    b.append(A.fill([(155.5, 74), (155.5, 66), (158.5, 63), (161.5, 66), (161.5, 74)], RED))
    b.append(A.ribbon(arc(155, 86, 5, 5, 0, 360, 16), 1.2, taper=0))
    b.append(A.strokes([[(155, 86), (155, 82.5)], [(155, 86), (157.5, 86)]], .8))
    sp = [(142, 60), (155, 10), (168, 60)]
    b = A.obj(sp)
    b.append(A.hatch(sp, 90, 1.4, .8, tone=lambda x, y: (x - 151) / 6))
    b.append(A.outline(sp, 1.3))
    b.append(A.ribbon([(155, 10), (155, 3)], .9, taper=0))
    for px in (141, 169):
        pin = [(px - 2, 61), (px, 48), (px + 2, 61)]
        b = A.obj(pin, .8)
        b.append(A.fill(pin))
    house(A, 74, 106, 98, 74, lit=((80, 106, 5, 9, 1), (93, 106, 5, 9, 0), (80, 122, 5, 9, 0), (93, 122, 5, 9, 1)), chim=((80, 80),))
    house(A, 104, 136, 86, 86, flat=True, lit=((109, 94, 5, 9, 0), (121, 94, 5, 9, 1), (109, 110, 5, 9, 1), (121, 110, 5, 9, 0), (115, 126, 5, 10, 1)),
          chim=((112, 74), (118, 70), (128, 76)))
    house(A, 170, 208, 94, 62, lit=((176, 100, 6, 11, 1), (191, 100, 6, 11, 1), (183, 78, 5, 9, 1), (176, 120, 6, 11, 0), (191, 120, 6, 11, 1)), tone_shift=.05)
    house(A, 206, 234, 102, 80, lit=((212, 110, 5, 9, 0), (223, 110, 5, 9, 1), (217, 124, 5, 10, 1)))
    house(A, 232, 268, 96, 66, lit=((239, 104, 5, 10, 1), (254, 104, 5, 10, 0), (246, 80, 5, 8, 1), (239, 122, 5, 10, 1)), chim=((236, 64), (262, 74)))
    house(A, 266, 296, 110, 92, lit=((272, 116, 5, 9, 1), (284, 116, 5, 9, 0)))
    # gas lamp
    b = A.obj()
    b.append(A.ribbon([(312, 140), (312, 110)], 1.6, taper=.05))
    glow = arc(312, 106, 7, 7, 0, 360, 20)
    b.append(A.fill([(309, 110), (308, 104), (312, 100.5), (316, 104), (315, 110)], RED))
    b.append(A.outline([(309, 110), (308, 104), (312, 100.5), (316, 104), (315, 110)], 1))
    rays = [[(312 + 7 * math.cos(a), 105 + 7 * math.sin(a)), (312 + 10.5 * math.cos(a), 105 + 10.5 * math.sin(a))]
            for a in [i * math.pi / 5 for i in range(10)] if math.sin(a) < .6]
    b.append(A.strokes(rays, .7, col=RED))
    b.append(A.ribbon([(307, 140), (317, 140)], 1.6, taper=.1))
    return A.svg("Engraved island: gothic Victorian London rooftops with lamplit windows, a spire and chimney smoke")


def frankenstein():
    A = Art(1818)
    island(A, 56, 314, 141, 164)
    r = A.r
    # storm cloud: scalloped crown, dense ruled body
    crown = []
    for cx, cy, rr in ((236, 40, 10), (252, 30, 13), (272, 22, 15), (294, 24, 14), (314, 32, 12), (328, 42, 9)):
        crown += arc(cx, cy, rr, rr * .9, 180, 360, 10)
    cloud = crown + [(338, 46), (330, 52), (226, 52), (224, 46)]
    b = A.obj(cloud, 1.2)
    b.append(A.hatch(cloud, 0, 1.6, .85, tone=lambda x, y: (y - 18) / 30 + .1))
    b.append(A.hatch(cloud, -20, 2.4, .7, tone=lambda x, y: (y - 30) / 22))
    b.append(A.ribbon(crown, 1.4, taper=.05))
    # spires: (apex x, apex y, base half-width); drawn back to front so near ones occlude
    peaks = [(214, 52, 34), (130, 44, 30), (102, 86, 22), (250, 84, 30), (282, 108, 26),
             (176, 10, 38), (150, 62, 22), (226, 92, 20), (76, 112, 22), (300, 124, 18)]
    for ax, ay, hw in peaks:
        lean = r.uniform(-4, 4)
        L = [(ax - hw, 141), (ax - hw * .62 + lean, 141 - (141 - ay) * .4), (ax - hw * .3 + lean, 141 - (141 - ay) * .72),
             (ax - 2, ay + 6), (ax, ay)]
        R = [(ax, ay), (ax + 3, ay + 7), (ax + hw * .28 + lean, 141 - (141 - ay) * .68), (ax + hw * .5, 141 - (141 - ay) * .45),
             (ax + hw * .7 + lean, 141 - (141 - ay) * .2), (ax + hw, 141)]
        sil = L + R[1:]
        b = A.obj(sil, 1.3)
        spine = [(ax, ay), (ax + 1.5, ay + (141 - ay) * .35), (ax + hw * .12 - lean * .5, 141 - (141 - ay) * .3), (ax + hw * .2, 141)]
        shadow = spine + R[::-1][:-1]
        lit = L + spine[::-1][1:]
        b.append(A.hatch(shadow, 72, 1.5, 1.0))
        b.append(A.hatch(shadow, -25, 2.0, .8, tone=lambda x, y, ay=ay: (y - ay) / (141 - ay) + .25))
        # lit face: sparse strokes that leave snow bare near the summit
        b.append(A.hatch(lit, 105, 2.8, .7, tone=lambda x, y, ay=ay: (y - ay) / (141 - ay) - .2))
        crev = []
        for k in range(3):
            t = r.uniform(.3, .8)
            sy = ay + (141 - ay) * t
            sx = ax - hw * t * .6
            crev.append([(sx, sy), (sx + hw * .2, sy - 3 - r.uniform(0, 4)), (ax + hw * .1 * t, sy - 2)])
        b.append(A.strokes(crev, .8))
        b.append(A.ribbon(spine, 1.0, taper=.15))
        b.append(A.ribbon(sil, 1.7, taper=.03))
    # watchtower on a near shoulder
    tw = [(70, 112), (70, 98), (79, 98), (79, 112)]
    b = A.obj(tw + [(79, 98), (74.5, 86), (70, 98)], 1)
    b.append(A.hatch(tw, 90, 1.4, .8, tone=lambda x, y: (x - 70) / 9 + .2))
    b.append(A.outline(tw, 1.0))
    b.append(A.fill([(68.5, 98.5), (74.5, 85), (80.5, 98.5)]))
    b.append(A.fill([(73.2, 107), (73.2, 103), (74.5, 101.6), (75.8, 103), (75.8, 107)], RED))
    # lightning from the cloud to the great spire
    b = A.obj()
    bolt = [(258, 52), (238, 66), (246, 67), (222, 84), (230, 85), (198, 104)]
    b.append(A.ribbon(bolt, 3.2, taper=.12, col=RED, amp=.1))
    b.append(A.ribbon([(238, 66), (226, 70), (220, 78)], 1.3, taper=.2, col=RED, amp=.1))
    b.append(A.ribbon([(222, 84), (214, 86), (208, 94)], 1.0, taper=.2, col=RED, amp=.1))
    b.append(A.ribbon([(306, 52), (298, 62), (303, 63), (294, 76)], 1.8, taper=.15, col=RED, amp=.1))
    return A.svg("Engraved island: looming alpine spires and a watchtower struck by vermilion lightning")


def moby():
    A = Art(1851)
    water(A, cx=190, top=146, rx=190, ry=40, dens=1.2)
    for x, w, h in ((24, 20, 8), (338, 30, 12), (356, 14, 6)):
        rock(A, x, 160, w, h)
    r = A.r
    # a sperm whale breaching at a slant: blunt box head up and to the right
    back = bez((178, 152), (184, 112), (206, 70), (244, 36), 16)
    head = bez((244, 36), (262, 20), (290, 12), (306, 16), 10) + bez((306, 16), (316, 19), (318, 30), (314, 44), 8)[1:] \
        + bez((314, 44), (311, 54), (306, 60), (298, 62), 6)[1:]
    jaw = bez((298, 62), (288, 66), (276, 70), (266, 76), 8)
    belly = bez((266, 76), (252, 92), (244, 120), (248, 152), 14)
    body = back + head[1:] + jaw[1:] + belly[1:]
    b = A.obj(body, 1.6)

    def wt(x, y):  # dark along the back, pale on the belly and brow
        u = ((x - 178) * .75 - (152 - y) * .4)
        return 1.05 - u / 60 - .25 * math.exp(-((x - 290) ** 2 + (y - 26) ** 2) / 300)

    b.append(A.hatch(body, -52, 1.8, 1.0, tone=wt, thr=0.0))
    b.append(A.hatch(body, 32, 2.3, .8, tone=wt, thr=.5))
    # wrinkled hide on the head, eye, mouth line, scars
    wr = []
    for k in range(6):
        y = 22 + k * 5.5
        wr.append([(260 + k * 2, y + 6), (280 + k, y), (300 + k * .5, y - 1)])
    b.append(A.strokes(wr, .7))
    b.append(A.ribbon(bez((312, 50), (298, 58), (282, 64), (262, 72), 10), 1.6, taper=.2))
    teeth = [[(300 - k * 5, 60 + k * 1.6), (299 - k * 5, 63 + k * 1.6)] for k in range(5)]
    b.append(A.strokes(teeth, .8))
    b.append(A.fill(arc(262, 60, 1.8, 1.5, 0, 360, 8)))
    b.append(A.ribbon(arc(262, 60, 3.6, 3, 170, 390, 10), .9, taper=.3))
    for _ in range(14):
        sx, sy = r.uniform(196, 250), r.uniform(70, 140)
        if inside((sx, sy), body):
            b.append(A.ribbon([(sx, sy), (sx + 3, sy - 2), (sx + 7, sy - 1.5)], .9, taper=.3))
    b.append(A.ribbon(back + head[1:], 2.6, taper=.04))
    b.append(A.ribbon(jaw + belly[1:], 1.6, taper=.04))
    fl = [(244, 104), (268, 112), (274, 122), (262, 119), (243, 116)]
    b = A.obj(fl, 1.2)
    b.append(A.hatch(fl, -20, 1.5, .8))
    b.append(A.outline(fl, 1.2))
    # spray: fanned droplet streaks and a crest of foam
    sp = A.obj()
    sl = []
    for k in range(18):
        side = -1 if k % 2 else 1
        x0 = 214 + side * r.uniform(30, 50)
        hgt = r.uniform(14, 34) * (1.2 - abs(x0 - 214) / 70)
        reach = side * r.uniform(10, 22)
        sl.append(bez((x0, 151), (x0 + reach * .2, 151 - hgt), (x0 + reach * .8, 151 - hgt * 1.05), (x0 + reach, 151 - hgt * .45), 10))
    sp.append("".join(A.ribbon(l, 1.1, taper=.3) for l in sl))
    drops = "".join(A.fill(arc(214 + r.uniform(-64, 64), 146 - r.uniform(2, 30) * r.random(), .9, .9, 0, 360, 5)) for _ in range(36))
    sp.append(drops)
    foam = [(152, 154), (162, 148), (172, 151), (184, 144), (196, 149), (210, 143), (224, 150), (240, 144), (256, 150), (270, 146), (282, 154)]
    sp.append(A.ribbon(foam, 1.6, taper=.15))
    # tall ship
    hull = [(40, 136), (46, 149), (118, 149), (134, 134), (122, 137), (56, 138), (54, 133)]
    b = A.obj(hull, 1.2)
    b.append(A.hatch(hull, 0, 1.4, 1.0))
    b.append(A.strokes([[(52, 141.5), (122, 141.5)]], 1.0))
    b.append(A.outline(hull, 1.2))
    for gx in range(60, 118, 7):
        b.append(A.fill([(gx, 143), (gx + 2.4, 143), (gx + 2.4, 145), (gx, 145)], RED))
    masts = ((68, 54), (90, 46), (112, 60))
    rig = [[(mx, 137), (mx, mt)] for mx, mt in masts]
    rig += [[(134, 134), (156, 122)], [(156, 122), (112, 60)], [(146, 128), (112, 76)],
            [(68, 54), (90, 46)], [(90, 46), (112, 60)], [(44, 134), (68, 54)]]
    A.obj().append(A.strokes(rig, .7))
    for mx, mt in masts:
        h = 137 - mt
        for yt, yb, sw in ((mt + h * .08, mt + h * .3, 9), (mt + h * .32, mt + h * .56, 12), (mt + h * .58, mt + h * .84, 14)):
            sail = [(mx - sw, yt), (mx + sw, yt)] + bez((mx + sw, yt), (mx + sw + 2, yb), (mx + 4, yb + 4), (mx - sw, yb + 1), 8)[1:] + [(mx - sw - 1, yt + 2)]
            s = A.obj(sail, .8)
            s.append(A.hatch(sail, 90, 1.8, .7, tone=lambda x, y, mx=mx, sw=sw: (x - mx) / sw * .7 + .1))
            s.append(A.outline(sail, 1.0))
            s.append(A.ribbon([(mx - sw - 1, yt), (mx + sw + 1, yt)], 1.1, taper=0))
        A.obj().append(A.fill(A.wob([(mx, mt - .5), (mx + 12, mt + 1.5), (mx + 7, mt + 2.5), (mx + 10, mt + 5), (mx, mt + 4)], .3), RED))
    jib = [(114, 74), (148, 126), (126, 128)]
    s = A.obj(jib, .8)
    s.append(A.hatch(jib, 90, 2.2, .6, tone=lambda x, y: .5))
    s.append(A.outline(jib, 1.0))
    return A.svg("Engraved island: a great sperm whale breaching beside a tall ship under full sail")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in (meditations, alice, pride, jekyll, frankenstein, moby):
        svg = fn()
        p = OUT / f"{fn.__name__}.svg"
        p.write_text(svg)
        print(f"{p.name}: {len(svg) / 1024:.1f} KB")
