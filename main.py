#!/usr/bin/env python3
"""Deny Everything: an editorial cartoon drawn in pure-stdlib Python.

A golden retriever sits proudly in the middle of a sofa cushion that has
well and truly exploded, raises one paw in a "talk to the paw" gesture,
and asks, with unshakeable calm: WHAT CUSHION?

Everything is rasterised by hand (scanline polygons, stamped thick
strokes, a small stroke font) at 2x and box-downsampled to 1024x1024,
then written as a PNG with zlib/struct. No third-party imports.
"""

import math
import os
import struct
import sys
import zlib

SIZE = 1024          # final image is SIZE x SIZE (cap: 1024)
SS = 2               # supersampling factor for antialiased edges
W = SIZE * SS

# ---------------------------------------------------------------- palette
INK = (43, 34, 28)            # warm near-black for line work
WALL = (248, 233, 199)        # cream wall
WALL_SHADE = (241, 216, 168)
FLOOR = (176, 104, 60)        # warm floorboards
FLOOR_DARK = (150, 84, 46)
RUG = (166, 52, 52)           # deep red rug
RUG_TRIM = (246, 220, 170)
SOFA = (22, 124, 120)         # teal sofa (pops against a golden dog)
SOFA_DARK = (14, 90, 90)
SOFA_LIGHT = (46, 158, 150)
CUSHION = (54, 166, 156)
CUSHION_INNER = (250, 238, 205)   # torn lining
GOLD = (233, 164, 62)         # golden retriever coat
GOLD_DARK = (198, 118, 33)
EAR = (192, 114, 38)
CREAM = (255, 241, 216)       # muzzle, chest, paws
FLUFF = (255, 252, 244)       # cushion stuffing
FLUFF_SHADE = (205, 220, 231)
FLUFF_LINE = (96, 116, 128)
COLLAR = (198, 44, 44)
TAG = (246, 196, 64)
BURST = (252, 220, 130)       # pale explosion rays
WHITE = (255, 255, 255)


# ---------------------------------------------------------------- canvas
class Canvas:
    """An RGB raster with scanline fills, in final-image coordinates."""

    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(W)]

    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        row = self.rows[y]
        r, g, b = color
        if alpha >= 1.0:
            row[x0 * 3:(x1 + 1) * 3] = bytes((r, g, b)) * (x1 - x0 + 1)
        else:
            ia = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = x * 3
                row[i] = int(row[i] * ia + r * alpha)
                row[i + 1] = int(row[i + 1] * ia + g * alpha)
                row[i + 2] = int(row[i + 2] * ia + b * alpha)

    def fill_all(self, color):
        r, g, b = color
        row = bytes((r, g, b)) * W
        for y in range(W):
            self.rows[y][:] = row

    def poly(self, pts, color, alpha=1.0):
        """Scanline-fill a polygon given in final-image coordinates."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(W - 1, int(math.ceil(max(ys))))
        n = len(p)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, math.ceil(nodes[i]), math.floor(nodes[i + 1]),
                          color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        if rot:
            pts = []
            cr, sr = math.cos(rot), math.sin(rot)
            for i in range(56):
                t = 2 * math.pi * i / 56
                ex, ey = rx * math.cos(t), ry * math.sin(t)
                pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
            self.poly(pts, color, alpha)
            return
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def line(self, p, q, width, color, alpha=1.0):
        """Thick round-capped segment, stamped with circles."""
        dist = math.hypot(q[0] - p[0], q[1] - p[1])
        steps = max(1, int(dist / max(1.5, width * 0.32)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p[0] + (q[0] - p[0]) * t,
                        p[1] + (q[1] - p[1]) * t, width / 2.0, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a, b, width, color, alpha)

    def ellipse_outline(self, cx, cy, rx, ry, width, color, alpha=1.0,
                        rot=0.0, a0=0.0, a1=2 * math.pi):
        pts = []
        steps = max(8, int(64 * abs(a1 - a0) / (2 * math.pi)))
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.polyline(pts, width, color, alpha)

    def rrect_pts(self, x, y, w, h, r):
        pts = []
        for cx, cy, start in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                              (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(9):
                t = math.radians(start + 90 * i / 8)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        return pts

    def rrect(self, x, y, w, h, r, color, alpha=1.0):
        self.poly(self.rrect_pts(x, y, w, h, r), color, alpha)

    def rrect_outline(self, x, y, w, h, r, width, color, alpha=1.0):
        self.polyline(self.rrect_pts(x, y, w, h, r), width, color, alpha,
                      closed=True)


def bezier(p0, p1, p2, p3, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                    + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                    + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def cloud(cv, cx, cy, puffs, outline=5.0):
    """A stuffing cloud: union of circles, outlined as one blob.

    puffs is a list of (dx, dy, r) relative to (cx, cy). Drawing every
    puff first in the outline colour, slightly larger, then in white,
    leaves a single clean outline around the merged shape.
    """
    for dx, dy, r in puffs:
        cv.circle(cx + dx, cy + dy, r + outline, FLUFF_LINE)
    for dx, dy, r in puffs:
        cv.circle(cx + dx, cy + dy, r, FLUFF)
    # soft blue-grey shading low in each big puff, plus a curl line
    for dx, dy, r in puffs:
        if r >= 34:
            cv.ellipse(cx + dx, cy + dy + r * 0.58, r * 0.5, r * 0.22,
                       FLUFF_SHADE, alpha=0.4)
            cv.ellipse_outline(cx + dx - r * 0.18, cy + dy - r * 0.10,
                               r * 0.34, r * 0.22, 4, FLUFF_SHADE,
                               a0=math.radians(150), a1=math.radians(330))


# ---------------------------------------------------------------- text
# A chunky hand-lettered stroke font. Glyphs live in a 0.7 x 1.0 box,
# y pointing down; each glyph is a list of polylines.
def _arc(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


GLYPHS = {
    "A": [[(0, 1), (0.35, 0), (0.7, 1)], [(0.16, 0.64), (0.54, 0.64)]],
    "C": [_arc(0.37, 0.5, 0.33, 0.48, -52, -308)],
    "D": [[(0.02, 0), (0.02, 1)],
          [(0.02, 0), (0.38, 0)] + _arc(0.38, 0.5, 0.3, 0.5, -90, 90)
          + [(0.02, 1)]],
    "E": [[(0.66, 0), (0.02, 0), (0.02, 1), (0.66, 1)],
          [(0.02, 0.5), (0.52, 0.5)]],
    "H": [[(0.02, 0), (0.02, 1)], [(0.68, 0), (0.68, 1)],
          [(0.02, 0.5), (0.68, 0.5)]],
    "I": [[(0.35, 0), (0.35, 1)], [(0.1, 0), (0.6, 0)],
          [(0.1, 1), (0.6, 1)]],
    "L": [[(0.02, 0), (0.02, 1), (0.66, 1)]],
    "M": [[(0, 1), (0, 0), (0.35, 0.55), (0.7, 0), (0.7, 1)]],
    "N": [[(0.02, 1), (0.02, 0), (0.68, 1), (0.68, 0)]],
    "O": [_arc(0.35, 0.5, 0.33, 0.48, 0, 360, 24)],
    "P": [[(0.02, 1), (0.02, 0), (0.4, 0)]
          + _arc(0.4, 0.26, 0.28, 0.26, -90, 90) + [(0.02, 0.52)]],
    "R": [[(0.02, 1), (0.02, 0), (0.4, 0)]
          + _arc(0.4, 0.26, 0.28, 0.26, -90, 90) + [(0.02, 0.52)],
          [(0.36, 0.52), (0.7, 1)]],
    "S": [[(0.62, 0.14), (0.48, 0.02), (0.24, 0.02), (0.08, 0.14),
           (0.08, 0.32), (0.22, 0.44), (0.48, 0.54), (0.62, 0.66),
           (0.62, 0.86), (0.46, 0.98), (0.2, 0.98), (0.06, 0.86)]],
    "T": [[(0, 0), (0.7, 0)], [(0.35, 0), (0.35, 1)]],
    "U": [[(0.02, 0), (0.02, 0.62)] + _arc(0.35, 0.62, 0.33, 0.38, 180, 0)
          + [(0.68, 0)]],
    "W": [[(0, 0), (0.16, 1), (0.35, 0.35), (0.54, 1), (0.7, 0)]],
    "?": [_arc(0.35, 0.28, 0.3, 0.26, 180, 470) + [(0.35, 0.68)],
          [(0.35, 0.94), (0.35, 1.0)]],
    ".": [[(0.33, 0.95), (0.37, 0.95)]],
    "'": [[(0.35, 0), (0.3, 0.22)]],
    " ": [],
}


def draw_text(cv, text, cx, cy, size, color, width=None):
    """Centre `text` at (cx, cy); size is the cap height in pixels."""
    width = width or size * 0.16
    advance = size * 0.84
    total = advance * len(text) - size * 0.14
    x = cx - total / 2.0
    for ch in text:
        for stroke in GLYPHS.get(ch, []):
            pts = [(x + gx * size, cy - size / 2.0 + gy * size)
                   for gx, gy in stroke]
            if len(pts) == 1:
                cv.circle(pts[0][0], pts[0][1], width / 2.0, color)
            else:
                cv.polyline(pts, width, color)
        x += advance


# ---------------------------------------------------------------- scene
def draw_room(cv):
    cv.fill_all(WALL)
    # faint vertical wallpaper stripes
    for x in range(40, SIZE, 92):
        cv.poly([(x, 0), (x + 34, 0), (x + 34, 838), (x, 838)],
                WALL_SHADE, alpha=0.45)
    # floor + skirting board
    cv.poly([(0, 838), (SIZE, 838), (SIZE, SIZE), (0, SIZE)], FLOOR)
    for y in (884, 932, 980):
        cv.line((0, y), (SIZE, y), 4, FLOOR_DARK, alpha=0.7)
    for x in (150, 470, 800):
        cv.line((x, 838), (x - 60, SIZE), 4, FLOOR_DARK, alpha=0.45)
    cv.poly([(0, 820), (SIZE, 820), (SIZE, 842), (0, 842)], WHITE)
    cv.line((0, 842), (SIZE, 842), 5, INK)
    # rug under the sofa
    cv.ellipse(512, 946, 452, 74, RUG)
    cv.ellipse_outline(512, 946, 452, 74, 7, INK)
    cv.ellipse_outline(512, 946, 404, 56, 5, RUG_TRIM, alpha=0.85)
    for x in range(180, 880, 84):
        cv.circle(x, 946 + (18 if (x // 84) % 2 else -18), 7, RUG_TRIM,
                   alpha=0.8)


def crooked_picture(cv, cx, cy, w, h, tilt, kind):
    """A framed picture knocked crooked by the explosion."""
    cr, sr = math.cos(tilt), math.sin(tilt)

    def rot(pts):
        return [(cx + x * cr - y * sr, cy + x * sr + y * cr) for x, y in pts]

    frame = rot([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2),
                 (-w / 2, h / 2)])
    cv.poly(frame, (122, 78, 40))
    cv.polyline(frame, 7, INK, closed=True)
    inner = rot([(-w / 2 + 16, -h / 2 + 16), (w / 2 - 16, -h / 2 + 16),
                 (w / 2 - 16, h / 2 - 16), (-w / 2 + 16, h / 2 - 16)])
    cv.poly(inner, (196, 228, 238))
    if kind == "bone":
        # a calm little landscape, from before the incident
        sun = rot([(38, -26)])[0]
        cv.circle(sun[0], sun[1], 17, TAG)
        cv.ellipse_outline(sun[0], sun[1], 17, 17, 4, INK)
        hills = rot([(-72, 52), (-72, 18), (-34, -6), (2, 16), (34, -2),
                     (72, 22), (72, 52)])
        cv.poly(hills, (96, 168, 92))
        cv.polyline(hills, 4, INK, closed=True)
    else:  # a tiny, once-intact cushion with a halo: the deceased
        body = rot([(-50, -2), (50, -2), (56, 34), (-56, 34)])
        cv.poly(body, CUSHION)
        cv.polyline(body, 5, INK, closed=True)
        btn = rot([(0, 16)])[0]
        cv.circle(btn[0], btn[1], 6, SOFA_DARK)
        halo = rot([(x, y - 34) for x, y in
                    [(40 * math.cos(t), 11 * math.sin(t))
                     for t in [i * math.pi / 12 for i in range(25)]]])
        cv.polyline(halo, 6, TAG)


def draw_sofa(cv):
    # soft shadow on the rug
    cv.ellipse(512, 902, 448, 42, (90, 40, 30), alpha=0.35)
    # explosion rays behind the middle cushion
    for i in range(14):
        a = math.radians(-168 + i * 13)
        if -95 < math.degrees(a) < -80:
            continue  # keep the dog's halo of rays off the speech bubble
        tip = (512 + 470 * math.cos(a), 650 + 470 * math.sin(a))
        left = (512 + 120 * math.cos(a - 0.055), 650 + 120 * math.sin(a - 0.055))
        right = (512 + 120 * math.cos(a + 0.055), 650 + 120 * math.sin(a + 0.055))
        cv.poly([left, tip, right], BURST, alpha=0.8)
    # backrest
    cv.rrect(118, 404, 788, 300, 54, SOFA)
    cv.rrect_outline(118, 404, 788, 300, 54, 10, INK)
    # three back cushions; the middle one is torn open
    for x in (150, 392, 634):
        cv.rrect(x, 428, 240, 216, 36, CUSHION)
        cv.rrect_outline(x, 428, 240, 216, 36, 7, SOFA_DARK)
    cv.circle(270, 536, 11, SOFA_DARK)
    cv.circle(754, 536, 11, SOFA_DARK)
    # jagged tear in the middle back cushion, stuffing poking out
    tear = [(452, 470), (500, 512), (472, 548), (528, 580), (500, 626),
            (556, 600), (548, 540), (588, 506), (540, 478), (512, 440)]
    cv.poly(tear, (10, 62, 62))
    cv.polyline(tear, 6, INK, closed=True)
    cloud(cv, 518, 532, [(-34, 6, 30), (4, -16, 38), (40, 8, 28),
                         (2, 24, 30)], outline=4)
    # seat base
    cv.rrect(118, 668, 788, 168, 30, SOFA)
    cv.rrect_outline(118, 668, 788, 168, 30, 10, INK)
    # intact seat cushions left and right of the crime scene
    for x in (150, 634):
        cv.rrect(x, 636, 240, 104, 30, SOFA_LIGHT)
        cv.rrect_outline(x, 636, 240, 104, 30, 7, SOFA_DARK)
        cv.line((x + 26, 712), (x + 214, 712), 5, SOFA_DARK, alpha=0.6)
    # the exploded middle seat cushion: dark cavity + torn fabric flaps
    cavity = [(398, 648), (626, 648), (644, 736), (380, 736)]
    cv.poly(cavity, (10, 62, 62))
    flap_l = [(398, 648), (470, 676), (428, 700), (486, 724), (404, 742),
              (382, 690)]
    flap_r = [(626, 648), (560, 680), (604, 702), (544, 726), (622, 742),
              (644, 692)]
    for flap in (flap_l, flap_r):
        cv.poly(flap, CUSHION_INNER)
        cv.polyline(flap, 6, INK, closed=True)
        inner = [(x + (512 - x) * 0.22, y + 6) for x, y in flap]
        cv.poly(inner, CUSHION)
    # arms, drawn over the seat ends
    for x in (74, 822):
        cv.rrect(x, 512, 128, 324, 52, SOFA)
        cv.rrect_outline(x, 512, 128, 324, 52, 10, INK)
        cv.ellipse(x + 64, 548, 52, 30, SOFA_LIGHT)
        cv.ellipse_outline(x + 64, 548, 52, 30, 6, SOFA_DARK)
    # stubby wooden legs
    for x in (168, 820):
        cv.poly([(x, 830), (x + 36, 830), (x + 30, 884), (x + 6, 884)],
                (110, 68, 36))
        cv.polyline([(x, 830), (x + 36, 830), (x + 30, 884), (x + 6, 884)],
                    6, INK, closed=True)


def draw_fluff_behind_dog(cv):
    """The eruption: big stuffing clouds either side of the dog."""
    cloud(cv, 330, 646, [(-70, 26, 52), (-16, -22, 66), (44, 18, 54),
                         (-6, 44, 56), (70, 52, 40)])
    cloud(cv, 694, 646, [(70, 26, 52), (16, -22, 66), (-44, 18, 54),
                         (6, 44, 56), (-70, 52, 40)])
    cloud(cv, 512, 706, [(-120, 10, 48), (-44, -14, 56), (44, -14, 56),
                         (120, 10, 48), (0, 26, 58)])
    # puffs still airborne, with little motion ticks
    for cx, cy, r in ((196, 452, 34), (836, 430, 38), (150, 590, 26),
                      (884, 576, 28), (262, 330, 24), (772, 312, 26)):
        cloud(cv, cx, cy, [(0, 0, r), (r * 0.7, r * 0.3, r * 0.62),
                           (-r * 0.7, r * 0.3, r * 0.58)], outline=4)
    for x, y, dx, dy in ((150, 420, -26, -18), (884, 396, 26, -18),
                         (112, 640, -30, 6), (918, 626, 30, 6)):
        cv.line((x, y), (x + dx, y + dy), 7, INK, alpha=0.75)


def draw_dog(cv):
    # tail wagging out to the left, stuffing caught in the feathering
    tail = bezier((392, 742), (286, 756), (222, 700), (238, 612), 26)
    cv.polyline(tail, 58, GOLD_DARK)
    cv.polyline(tail, 58, GOLD)
    cv.polyline(bezier((392, 742), (300, 748), (244, 704), (252, 626), 22),
                7, GOLD_DARK, alpha=0.8)
    for dx, dy in ((-34, -26), (-44, 2), (-36, 30)):  # wag ticks
        cv.line((232 + dx * 0.4, 620 + dy), (232 + dx, 620 + dy * 1.25), 7,
                INK, alpha=0.65)
    # haunches and body: sitting proudly, chest out
    cv.ellipse(404, 742, 104, 96, GOLD, rot=0.35)
    cv.ellipse(620, 742, 104, 96, GOLD, rot=-0.35)
    cv.ellipse_outline(404, 742, 104, 96, 9, INK, rot=0.35,
                       a0=math.radians(40), a1=math.radians(300))
    cv.ellipse_outline(620, 742, 104, 96, 9, INK, rot=-0.35,
                       a0=math.radians(-120), a1=math.radians(140))
    body = (bezier((404, 560), (388, 680), (404, 780), (452, 818), 20)
            + bezier((452, 818), (512, 838), (572, 818), (572, 818), 8)
            + bezier((572, 818), (620, 780), (636, 680), (620, 560), 20)
            + bezier((620, 560), (560, 516), (464, 516), (404, 560), 16))
    cv.poly(body, GOLD)
    cv.polyline(body, 9, INK, closed=True)
    # cream chest bib
    chest = (bezier((452, 566), (446, 668), (470, 764), (512, 792), 18)
             + bezier((512, 792), (554, 764), (578, 668), (572, 566), 18)
             + bezier((572, 566), (536, 540), (488, 540), (452, 566), 12))
    cv.poly(chest, CREAM)
    # chest feathering where the cream bib meets the gold
    for i, y in enumerate((640, 696, 748)):
        wdt = 52 - i * 10
        cv.polyline([(512 - wdt, y), (512 - wdt // 2, y + 20), (512, y),
                     (512 + wdt // 2, y + 20), (512 + wdt, y)], 5,
                    (226, 196, 150), alpha=0.9)
    # hind paws planted in the fluff, toes splayed
    for cx, flip in ((392, -1), (632, 1)):
        cv.ellipse(cx, 818, 66, 34, GOLD)
        cv.ellipse_outline(cx, 818, 66, 34, 8, INK)
        for i in (-1, 0, 1):
            cv.line((cx + flip * 44, 806 + i * 12),
                    (cx + flip * 60, 806 + i * 12), 5, GOLD_DARK)
    # left foreleg: straight down, paw pressed into the stuffing
    leg = [(440, 606), (488, 606), (480, 784), (446, 784)]
    cv.poly(leg, GOLD)
    cv.polyline([(440, 606), (446, 784)], 8, INK)
    cv.polyline([(488, 606), (480, 784)], 8, INK)
    cv.ellipse(463, 792, 42, 27, CREAM)
    cv.ellipse_outline(463, 792, 42, 27, 8, INK)
    for dx in (-18, 0, 18):
        cv.line((463 + dx, 780), (463 + dx, 800), 5, GOLD_DARK)
    # right foreleg raised: TALK TO THE PAW
    arm = bezier((592, 606), (668, 612), (700, 580), (706, 522), 20)
    cv.polyline(arm, 64, INK)
    cv.polyline(arm, 48, GOLD)
    # the paw itself, palm out, toe beans on show
    cv.ellipse(712, 486, 58, 66, GOLD, rot=-0.18)
    cv.ellipse_outline(712, 486, 58, 66, 9, INK, rot=-0.18)
    cv.ellipse(712, 506, 34, 28, (244, 178, 168))          # main pad
    cv.ellipse_outline(712, 506, 34, 28, 5, INK)
    for dx, dy in ((-36, -34), (-12, -46), (13, -46), (37, -32)):
        cv.ellipse(712 + dx, 486 + dy, 13, 16, (244, 178, 168), rot=dx / 90)
        cv.ellipse_outline(712 + dx, 486 + dy, 13, 16, 4, INK, rot=dx / 90)
    # a guilty wisp of stuffing stuck to the raised paw
    cloud(cv, 664, 428, [(0, 0, 20), (18, 8, 14), (-16, 9, 13)], outline=4)

    # ---- head: chin up, eyes sliding sideways, smug as anything
    # long, wavy golden ears first, behind the skull
    for side in (-1, 1):
        cx = 512 + side * 142
        ear = (bezier((512 + side * 88, 276), (cx + side * 58, 322),
                      (cx + side * 52, 452), (cx + side * 22, 534), 20)
               + [(cx + side * 2, 512), (cx - side * 12, 552),
                  (cx - side * 30, 516), (cx - side * 48, 544)]
               + bezier((cx - side * 48, 544), (cx - side * 58, 430),
                        (cx - side * 52, 340), (512 + side * 54, 318), 20))
        cv.poly(ear, EAR)
        cv.polyline(ear, 9, INK, closed=True)
        for i in range(3):  # wavy feathering lines
            pts = bezier((cx + side * (22 - i * 20), 356 + i * 10),
                         (cx + side * (38 - i * 20), 438),
                         (cx + side * (20 - i * 18), 498),
                         (cx + side * (4 - i * 14), 530), 16)
            cv.polyline(pts, 5, (128, 64, 20), alpha=0.75)
    # skull
    cv.ellipse(512, 392, 158, 142, GOLD)
    cv.ellipse_outline(512, 392, 158, 142, 10, INK)
    # cheek feathering: little golden zigzags at the jaw
    for side in (-1, 1):
        for i in range(3):
            y = 462 + i * 30
            cv.polyline([(512 + side * 128, y), (512 + side * 104, y + 16),
                         (512 + side * 126, y + 30)], 6, GOLD_DARK,
                        alpha=0.8)
    # evidence: a tuft of stuffing worn like a tiny wig
    cloud(cv, 452, 262, [(0, 0, 30), (30, 8, 22), (-28, 10, 20),
                         (4, -18, 20)], outline=4)
    # muzzle
    cv.ellipse(512, 462, 98, 64, CREAM)
    cv.ellipse_outline(512, 462, 98, 64, 8, INK,
                       a0=math.radians(-15), a1=math.radians(195))
    # nose, held high
    cv.ellipse(512, 428, 40, 27, INK)
    cv.ellipse(496, 418, 13, 8, WHITE, alpha=0.85, rot=-0.5)
    cv.line((512, 452), (512, 472), 7, INK)
    # the smug, closed-mouth smile, slid a little to one side
    smile = bezier((452, 478), (492, 506), (548, 504), (578, 468), 22)
    cv.polyline(smile, 9, INK)
    cv.line((578, 468), (590, 452), 8, INK)      # smirk tick
    # whisker dots
    for dx, dy in ((-52, -6), (-40, 8), (52, -6), (40, 8)):
        cv.circle(512 + dx, 462 + dy, 3.5, GOLD_DARK)
    # eyes: half-lidded, pupils slid hard to the left. Who, me?
    for cx in (446, 578):
        cv.ellipse(cx, 378, 34, 30, WHITE)
        cv.ellipse_outline(cx, 378, 34, 30, 7, INK)
        cv.circle(cx - 15, 382, 14, INK)                       # pupil
        cv.circle(cx - 20, 376, 5, WHITE)                     # glint
        lid = bezier((cx - 36, 366), (cx - 8, 344), (cx + 24, 346),
                     (cx + 36, 364), 16)
        cv.polyline(lid, 10, GOLD_DARK)                       # heavy lid
    # innocent raised brows, angled the wrong way for innocence
    cv.polyline(bezier((404, 330), (434, 312), (466, 314), (486, 330), 14),
                10, EAR)
    cv.polyline(bezier((538, 330), (558, 314), (590, 312), (620, 330), 14),
                10, EAR)
    # blush of pure innocence
    cv.ellipse(402, 448, 30, 17, (244, 150, 130), alpha=0.55)
    cv.ellipse(622, 448, 30, 17, (244, 150, 130), alpha=0.55)
    # collar and tag
    band = (bezier((428, 518), (480, 552), (544, 552), (596, 518), 18)
            + bezier((596, 518), (596, 548), (428, 548), (428, 518), 4))
    cv.poly([(428, 512), (596, 512), (592, 552), (432, 552)], COLLAR)
    cv.polyline(bezier((428, 512), (480, 544), (544, 544), (596, 512), 18),
                8, INK)
    cv.polyline(bezier((432, 552), (484, 582), (540, 582), (592, 552), 18),
                8, INK)
    cv.circle(512, 576, 24, TAG)
    cv.ellipse_outline(512, 576, 24, 24, 6, INK)
    draw_text(cv, "?", 512, 578, 34, INK, width=6)


def draw_torn_flaps(cv):
    """The burst cushion's fabric, peeled back either side of the dog."""
    left = [(282, 752), (318, 688), (356, 724), (398, 682), (438, 730),
            (420, 776), (336, 788), (288, 778)]
    right = [(742, 752), (706, 688), (668, 724), (626, 682), (586, 730),
             (604, 776), (688, 788), (736, 778)]
    for flap, flip in ((left, 1), (right, -1)):
        cv.poly(flap, CUSHION)
        cv.polyline(flap, 8, INK, closed=True)
        inner = [(x + flip * 20, y + 12) for x, y in flap[1:5]]
        cv.poly(inner, CUSHION_INNER)
        cv.polyline(inner, 5, INK, closed=True)
        # burst stitching along the torn edge
        for x, y in flap[1:5]:
            cv.line((x - flip * 12, y - 10), (x + flip * 12, y + 10), 5,
                    CREAM)
    # the cushion's care tag, now a headstone: RIP
    tag = [(668, 748), (758, 736), (766, 792), (676, 804)]
    cv.poly(tag, WHITE)
    cv.polyline(tag, 6, INK, closed=True)
    draw_text(cv, "RIP", 717, 770, 34, INK, width=6)


def draw_fluff_front(cv):
    """Stuffing spilling over the seat front and across the floor."""
    cloud(cv, 512, 812, [(-238, 18, 44), (-168, -22, 58), (-84, 8, 48),
                         (-6, -30, 64), (78, 4, 50), (152, -20, 58),
                         (232, 16, 46), (-296, 40, 34), (296, 42, 34)])
    cloud(cv, 300, 892, [(-84, 8, 36), (-20, -12, 46), (48, 4, 40),
                         (104, 16, 30)])
    cloud(cv, 724, 892, [(84, 8, 36), (20, -12, 46), (-48, 4, 40),
                         (-104, 16, 30)])
    cloud(cv, 512, 934, [(-60, 6, 30), (0, -8, 38), (62, 6, 30)])
    # paw prints pressed into the drifts: the getaway that never happened
    for cx, cy, rot in ((252, 880, 0.4), (352, 918, -0.3), (676, 916, 0.3),
                        (782, 878, -0.4), (470, 856, 0.2)):
        cv.ellipse(cx, cy, 15, 19, FLUFF_SHADE, alpha=0.8, rot=rot)
        for dx, dy in ((-17, -16), (-6, -22), (6, -22), (17, -16)):
            cv.ellipse(cx + dx, cy + dy, 6, 8, FLUFF_SHADE, alpha=0.8)
    # loose puffs scattered to the edges of the room
    for cx, cy, r in ((128, 920, 24), (902, 916, 26), (196, 968, 20),
                      (838, 966, 21), (96, 806, 20), (934, 800, 22)):
        cloud(cv, cx, cy, [(0, 0, r), (r * 0.72, r * 0.34, r * 0.6),
                           (-r * 0.72, r * 0.34, r * 0.56)], outline=4)


def draw_bubble(cv):
    # short tail first, pointing down at the smug head
    tail = [(640, 158), (716, 152), (648, 300)]
    cv.poly(tail, WHITE)
    cv.line((640, 158), (648, 300), 8, INK)
    cv.line((716, 152), (648, 300), 8, INK)
    # the bubble itself, wide enough for the whole denial
    cv.rrect(142, 38, 740, 128, 60, WHITE)
    cv.rrect_outline(142, 38, 740, 128, 60, 10, INK)
    draw_text(cv, "WHAT CUSHION?", 512, 104, 64, INK)


def render():
    cv = Canvas()
    draw_room(cv)
    crooked_picture(cv, 152, 292, 176, 140, math.radians(-9), "bone")
    crooked_picture(cv, 872, 292, 176, 140, math.radians(8), "cushion")
    draw_sofa(cv)
    draw_fluff_behind_dog(cv)
    draw_dog(cv)
    draw_fluff_front(cv)
    draw_torn_flaps(cv)
    draw_bubble(cv)
    # editorial panel border
    cv.rrect_outline(16, 16, SIZE - 32, SIZE - 32, 26, 12, INK)
    return cv


# ---------------------------------------------------------------- output
def to_png(cv):
    """Box-downsample the supersampled canvas and encode a PNG."""
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter: none
        top, bot = cv.rows[2 * y], cv.rows[2 * y + 1]
        for x in range(SIZE):
            i = x * 6
            raw.append((top[i] + top[i + 3] + bot[i] + bot[i + 3] + 2) // 4)
            raw.append((top[i + 1] + top[i + 4] + bot[i + 1]
                        + bot[i + 4] + 2) // 4)
            raw.append((top[i + 2] + top[i + 5] + bot[i + 2]
                        + bot[i + 5] + 2) // 4)

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main(argv):
    if len(argv) > 1:
        out = argv[1]
    elif os.path.isdir("/output"):
        out = "/output/entry.png"
    else:
        out = "entry.png"
    png = to_png(render())
    with open(out, "wb") as fh:
        fh.write(png)
    print("wrote %s (%d bytes, %dx%d)" % (out, len(png), SIZE, SIZE))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
