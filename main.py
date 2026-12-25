#!/usr/bin/env python3
"""Moon & Crumb Bakery - a 600x800 shopfront drawn with only the stdlib.

The building is a loaf of bread: a scored golden crust dome, a croissant
crescent arching over the roof, glowing windows full of loaves, and the
shop name on the sign with its number at the door. Rendered at 2x and
box-downsampled for smooth edges, then written as a PNG by hand.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W, H = 600 * S, 800 * S    # internal canvas; output is 600x800


def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# palette
INK      = C('2b1a12')
SKY_TOP  = C('12283f')
SKY_BOT  = C('2e5a6b')
CREAM    = C('fff3d6')
PAPER    = C('ffe9bd')
CRUST    = C('d98a3d')
CRUST_D  = C('b96a26')
CRUST_L  = C('f0aa54')
DOUGH    = C('f7d9a0')
CORAL    = C('e4572e')
CORAL_D  = C('c2431f')
TEAL     = C('14635d')
TEAL_D   = C('0d4741')
GOLD     = C('f6c453')
GLOW     = C('ffca6a')
GLOW_L   = C('ffe3a1')
BROWN    = C('7a4a21')
PAVE     = C('8d7d74')
PAVE_D   = C('6f6058')
LEAF     = C('3e8e5a')
LEAF_D   = C('2c6b42')
PINK     = C('f2a0a7')
WHITE    = C('ffffff')


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0); x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        x0, y0 = int(x * S), int(y * S)
        x1, y1 = int((x + w) * S) - 1, int((y + h) * S) - 1
        for yy in range(max(0, y0), min(H, y1 + 1)):
            self._span(yy, x0, x1, col)

    def vgrad(self, x, y, w, h, top, bot):
        steps = int(h * S)
        for i in range(steps):
            t = i / max(1, steps - 1)
            col = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            self._span(int(y * S) + i, int(x * S), int((x + w) * S) - 1, col)

    def ellipse(self, cx, cy, rx, ry, col):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def poly(self, pts, col):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(p)
            for i in range(n):
                x0, y0 = p[i]; x1, y1 = p[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i]), int(xs[i + 1]), col)

    def rrect(self, x, y, w, h, r, col):
        self.rect(x + r, y, w - 2 * r, h, col)
        self.rect(x, y + r, w, h - 2 * r, col)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col)

    def line(self, x0, y0, x1, y1, wdt, col):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / max(1.0, wdt * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, wdt / 2, col)

    def path(self, pts, wdt, col):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], wdt, col)

    def bezier(self, p0, p1, p2, p3, wdt, col):
        pts = []
        for i in range(41):
            t = i / 40; u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.path(pts, wdt, col)

    def arc(self, cx, cy, rx, ry, a0, a1, wdt, col):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.path(pts, wdt, col)


# ---- stroke font: each glyph is polylines in a 0..0.66 x 0..1 box ----
GLYPHS = {
    'A': [[(0, 1), (.33, 0), (.66, 1)], [(.14, .62), (.52, .62)]],
    'B': [[(0, 1), (0, 0), (.4, 0), (.56, .14), (.56, .34), (.4, .48), (0, .48)],
          [(.4, .48), (.58, .6), (.58, .86), (.42, 1), (0, 1)]],
    'C': [[(.62, .18), (.42, .02), (.18, .06), (.02, .3), (.02, .7),
           (.18, .94), (.42, .98), (.62, .82)]],
    'D': [[(0, 1), (0, 0), (.34, 0), (.6, .22), (.6, .78), (.34, 1), (0, 1)]],
    'E': [[(.6, 0), (0, 0), (0, 1), (.6, 1)], [(0, .5), (.48, .5)]],
    'F': [[(.6, 0), (0, 0), (0, 1)], [(0, .5), (.46, .5)]],
    'H': [[(0, 0), (0, 1)], [(.66, 0), (.66, 1)], [(0, .5), (.66, .5)]],
    'I': [[(.33, 0), (.33, 1)], [(.08, 0), (.58, 0)], [(.08, 1), (.58, 1)]],
    'K': [[(0, 0), (0, 1)], [(.6, 0), (.05, .52)], [(.18, .4), (.62, 1)]],
    'L': [[(0, 0), (0, 1), (.6, 1)]],
    'M': [[(0, 1), (0, 0), (.33, .55), (.66, 0), (.66, 1)]],
    'N': [[(0, 1), (0, 0), (.66, 1), (.66, 0)]],
    'O': [[(.33, 0), (.58, .08), (.66, .35), (.66, .65), (.58, .92),
           (.33, 1), (.08, .92), (0, .65), (0, .35), (.08, .08), (.33, 0)]],
    'P': [[(0, 1), (0, 0), (.44, 0), (.62, .16), (.62, .36), (.44, .52), (0, .52)]],
    'R': [[(0, 1), (0, 0), (.44, 0), (.62, .16), (.62, .36), (.44, .52), (0, .52)],
          [(.36, .52), (.64, 1)]],
    'S': [[(.6, .16), (.4, .02), (.14, .08), (.04, .28), (.16, .46),
           (.5, .56), (.62, .72), (.5, .94), (.2, .98), (.04, .84)]],
    'T': [[(0, 0), (.66, 0)], [(.33, 0), (.33, 1)]],
    'U': [[(0, 0), (0, .72), (.14, .95), (.52, .95), (.66, .72), (.66, 0)]],
    'Y': [[(0, 0), (.33, .45), (.66, 0)], [(.33, .45), (.33, 1)]],
    '&': [[(.55, .85), (.18, .45), (.3, .18), (.48, .1), (.5, .3),
           (.12, .72), (.14, .95), (.4, .95), (.62, .72)]],
    '4': [[(.45, 1), (.45, 0), (.02, .68), (.64, .68)]],
    '2': [[(.06, .2), (.24, .04), (.48, .06), (.6, .24), (.5, .48),
           (.06, .96), (.62, .96)]],
    '7': [[(.02, 0), (.62, 0), (.3, 1)]],
    '.': [[(.3, .95), (.36, .95)]],
    "'": [[(.33, 0), (.28, .22)]],
    '-': [[(.08, .5), (.56, .5)]],
}


def text(cv, cx, y, size, s, col, weight=None, spacing=0.22):
    """Draw centred stroke text; y is the top, size the cap height."""
    weight = weight or max(2.0, size * 0.13)
    adv = size * (0.66 + spacing)
    total = adv * len(s) - size * spacing
    x = cx - total / 2
    for ch in s.upper():
        if ch != ' ' and ch in GLYPHS:
            for stroke in GLYPHS[ch]:
                pts = [(x + gx * size, y + gy * size) for gx, gy in stroke]
                cv.path(pts, weight, col)
        x += adv
    return total


def loaf(cv, cx, cy, w, h, col=CRUST_L, score=CREAM):
    """A little loaf / bun with scored slashes."""
    cv.ellipse(cx, cy, w / 2, h / 2, col)
    cv.rect(cx - w / 2, cy, w, h / 2, col)
    for dx in (-0.24, 0.0, 0.24):
        cv.line(cx + dx * w - w * 0.07, cy - h * 0.28,
                cx + dx * w + w * 0.07, cy - h * 0.05, max(2, h * 0.09), score)


def croissant(cv, cx, cy, r, col=CRUST):
    """Crescent croissant: overlapping segments along a shallow arc,
    fat in the middle, tapering to pointed horns that curl down."""
    shades = [CRUST_D, col, CRUST_L, col, CRUST_L, col, CRUST_D]
    if col == GOLD:
        shades = [CRUST, GOLD, GLOW, GOLD, GLOW, GOLD, CRUST]
    segs = []
    for i in range(7):
        t = (i - 3) / 3.0                            # -1 .. 1
        x = cx + t * r * 1.62
        y = cy + (t * t) * r * 0.80                  # horns curl down
        rx = r * (0.74 - 0.30 * abs(t))
        ry = r * (0.80 - 0.32 * abs(t))
        segs.append((x, y, rx, ry))
    for (x, y, rx, ry), shade in zip(segs, shades):
        cv.ellipse(x, y + r * 0.06, rx + r * 0.07, ry + r * 0.07, CRUST_D)
        cv.ellipse(x, y, rx, ry, shade)
    for (x, y, rx, ry) in segs[1:-1]:                # segment grooves
        cv.arc(x, y, rx * 0.92, ry * 0.92,
               math.radians(-115), math.radians(-65),
               max(1.8, r * 0.09), CRUST_D)
    # pointed horn tips
    for sgn in (-1, 1):
        x, y, rx, ry = segs[0] if sgn < 0 else segs[-1]
        cv.poly([(x + sgn * rx * 0.4, y - ry * 0.55),
                 (x + sgn * (rx + r * 0.55), y + ry * 0.75),
                 (x + sgn * rx * 0.55, y + ry * 0.8)], CRUST_D)
    # glossy highlight on the fat middle
    cv.ellipse(cx - r * 0.28, cy - r * 0.34, r * 0.42, r * 0.20, DOUGH)


def draw():
    cv = Canvas()

    # ---------- sky ----------
    cv.vgrad(0, 0, 600, 800, SKY_TOP, SKY_BOT)
    stars = [(40, 60), (95, 130), (150, 45), (205, 95), (70, 210), (520, 55),
             (560, 140), (475, 100), (35, 320), (565, 300), (120, 300),
             (440, 40), (255, 35), (350, 60), (540, 220), (60, 430)]
    for i, (x, y) in enumerate(stars):
        r = 2.2 if i % 3 else 3.4
        cv.circle(x, y, r, GLOW_L)
        if i % 3 == 0:
            cv.line(x - 7, y, x + 7, y, 1.6, GLOW_L)
            cv.line(x, y - 7, x, y + 7, 1.6, GLOW_L)
    # crescent moon, top right
    cv.circle(512, 92, 40, GOLD)
    cv.circle(532, 78, 36, SKY_TOP)
    cv.circle(478, 128, 4, GLOW_L)

    # ---------- pavement ----------
    cv.rect(0, 668, 600, 132, PAVE)
    cv.rect(0, 668, 600, 10, PAVE_D)
    for i in range(-2, 9):                            # perspective joints
        cv.line(300 + (i - 3) * 62, 678, 300 + (i - 3) * 118, 800, 3, PAVE_D)
    for yy in (706, 742, 782):
        cv.line(0, yy, 600, yy, 3, PAVE_D)
    cv.ellipse(300, 716, 238, 42, C('a68d76'))        # warm light pool
    cv.ellipse(300, 712, 190, 32, C('bfa07f'))

    # ---------- the loaf building ----------
    # crust dome (the top of the loaf)
    cv.ellipse(300, 300, 212, 168, CRUST)
    cv.rect(88, 300, 424, 60, CRUST)
    cv.ellipse(300, 292, 212, 168, CRUST_L)
    cv.rect(88, 292, 424, 52, CRUST_L)
    # wheat sprigs flanking the croissant on the crust
    for sgn in (-1, 1):
        wx = 300 + sgn * 168
        cv.bezier((wx, 248), (wx - sgn * 4, 222),
                  (wx + sgn * 6, 204), (wx + sgn * 16, 190), 4, CRUST_D)
        for k in range(4):
            gy = 238 - k * 13
            cv.ellipse(wx + sgn * (6 + k * 3), gy, 6, 10, GOLD)
            cv.ellipse(wx - sgn * 4, gy - 5, 5, 9, DOUGH)
    # facade
    cv.rect(96, 330, 408, 340, PAPER)
    cv.rect(96, 330, 408, 14, DOUGH)
    # brick hints at the edges
    for side in (108, 492):
        for yy in range(360, 650, 34):
            cv.line(side - 8, yy, side + 8, yy, 3, C('e8cf9e'))
    cv.rect(88, 656, 424, 16, BROWN)                  # plinth

    # croissant crescent crowning the roof
    croissant(cv, 300, 158, 48)

    # chimney with steam, left of the dome
    cv.rrect(118, 168, 34, 74, 6, CORAL_D)
    cv.rrect(112, 158, 46, 16, 6, BROWN)
    for i, (sx, sy, sr) in enumerate(((132, 138, 13), (122, 112, 17),
                                      (138, 82, 22))):
        cv.circle(sx, sy, sr, C('cfe4e2'))
        cv.circle(sx - sr * 0.35, sy - sr * 0.3, sr * 0.55, WHITE)

    # ---------- sign ----------
    cv.rrect(116, 238, 368, 92, 18, TEAL_D)
    cv.rrect(124, 246, 352, 76, 13, TEAL)
    for sx in (146, 454):                            # hanging chains
        cv.line(sx, 238, sx, 216, 4, INK)
        cv.circle(sx, 214, 5, GOLD)
    text(cv, 300, 256, 37, 'MOON & CRUMB', CREAM, weight=6.2, spacing=0.13)
    text(cv, 300, 303, 16, 'BAKERY', GOLD, weight=3.0, spacing=0.55)
    cv.circle(176, 311, 4, GOLD); cv.circle(424, 311, 4, GOLD)

    # ---------- awning: 12 stripes fanning out, scalloped edge ----------
    awn_y, awn_h = 348, 46
    top_l, top_r, bot_l, bot_r = 112, 488, 88, 512
    n_stripes = 12
    for i in range(n_stripes):
        col = CORAL if i % 2 == 0 else CREAM
        tx0 = top_l + (top_r - top_l) * i / n_stripes
        tx1 = top_l + (top_r - top_l) * (i + 1) / n_stripes
        bx0 = bot_l + (bot_r - bot_l) * i / n_stripes
        bx1 = bot_l + (bot_r - bot_l) * (i + 1) / n_stripes
        cv.poly([(tx0, awn_y), (tx1, awn_y), (bx1, awn_y + awn_h),
                 (bx0, awn_y + awn_h)], col)
        cv.circle((bx0 + bx1) / 2, awn_y + awn_h,
                  (bx1 - bx0) / 2, col)               # scallop
    cv.rect(bot_l, awn_y + awn_h - 4, bot_r - bot_l, 5, CORAL_D)

    # ---------- windows full of bread ----------
    def window(x, flip):
        cv.rrect(x, 428, 128, 196, 14, BROWN)
        cv.vgrad(x + 8, 436, 112, 180, GLOW, C('f0a04b'))
        # shelves
        for sy in (492, 552, 612):
            cv.rect(x + 12, sy, 104, 7, BROWN)
        # top shelf: round loaves
        for i, dx in enumerate((34, 72, 104)):
            loaf(cv, x + dx, 478, 34, 26, CRUST if i != 1 else CRUST_D)
        # middle shelf: croissants + cake
        croissant(cv, x + 38, 538, 16)
        cv.rrect(x + 70, 522, 44, 30, 5, PINK)
        cv.rrect(x + 70, 522, 44, 10, 5, WHITE)
        cv.circle(x + 92, 518, 7, CORAL)
        # bottom shelf: baguettes in a row
        for i in range(4):
            bx = x + 30 + i * 24
            cv.line(bx, 606, bx + 8, 562, 15, CRUST_D)
            cv.line(bx, 606, bx + 8, 562, 11, CRUST)
            cv.line(bx + 2, 588, bx + 9, 580, 3, CREAM)
            cv.line(bx + 4, 574, bx + 11, 566, 3, CREAM)
        # glass shine: two slim diagonal streaks
        cv.poly([(x + 22, 616), (x + 58, 436), (x + 68, 436), (x + 32, 616)],
                C('ffdf9e'))
        cv.poly([(x + 44, 616), (x + 80, 436), (x + 86, 436), (x + 50, 616)],
                C('ffdf9e'))

    window(118, False)
    window(354, True)

    # ---------- door with the number ----------
    cv.rrect(258, 428, 84, 228, 40, TEAL_D)
    cv.rrect(266, 436, 68, 220, 34, TEAL)
    cv.rrect(278, 452, 44, 74, 20, GLOW)              # door window
    loaf(cv, 300, 496, 34, 24, CRUST)
    for yy in (548, 596):                             # door panels
        cv.rrect(278, yy, 44, 40, 8, TEAL_D)
        cv.rrect(282, yy + 4, 36, 32, 6, TEAL)
    cv.circle(326, 552, 6, GOLD)                      # knob
    # number plaque on the wall right beside the door
    cv.circle(252, 470, 22, GOLD)
    cv.circle(252, 470, 18, CORAL)
    text(cv, 252, 458, 24, '42', CREAM, weight=4.2, spacing=0.12)

    # hanging OPEN sign in the right window corner
    cv.rrect(438, 446, 58, 30, 8, TEAL_D)
    text(cv, 467, 454, 15, 'OPEN', GLOW_L, weight=2.8, spacing=0.14)

    # ---------- string lights ----------
    for (x0, y0, x1, y1, sag) in ((70, 330, 300, 318, 46),
                                  (300, 318, 530, 330, 46)):
        pts = []
        for i in range(31):
            t = i / 30
            pts.append((x0 + (x1 - x0) * t,
                        y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)))
        cv.path(pts, 2.5, INK)
        for i in range(1, 10):
            t = i / 10
            bx = x0 + (x1 - x0) * t
            by = y0 + (y1 - y0) * t + sag * 4 * t * (1 - t)
            cv.line(bx, by, bx, by + 7, 2.5, INK)
            cv.circle(bx, by + 13, 6.5, GOLD if i % 2 else CORAL)
            cv.circle(bx - 2, by + 11, 2.2, WHITE)

    # ---------- street dressing ----------
    # lamp posts
    for lx in (52, 548):
        cv.rect(lx - 4, 470, 8, 210, TEAL_D)
        cv.rrect(lx - 16, 668, 32, 14, 5, TEAL_D)
        cv.circle(lx, 448, 30, C('3d6b74'))
        cv.circle(lx, 448, 21, GLOW)
        cv.circle(lx, 448, 12, GLOW_L)
        cv.poly([(lx - 18, 430), (lx + 18, 430), (lx + 8, 414),
                 (lx - 8, 414)], TEAL_D)
        cv.circle(lx, 410, 5, GOLD)
    # planters with wheat + flowers
    for px in (138, 462):
        cv.poly([(px - 30, 644), (px + 30, 644), (px + 23, 678),
                 (px - 23, 678)], CORAL_D)
        cv.rrect(px - 34, 634, 68, 15, 6, CORAL)
        for dx in (-19, -7, 5, 17):
            cv.bezier((px + dx, 636), (px + dx - 5, 616),
                      (px + dx + 7, 606), (px + dx * 1.5, 594), 3.6, LEAF)
            cv.ellipse(px + dx * 1.5, 588, 5.5, 10, GOLD)
        for dx, col in ((-14, PINK), (2, CORAL), (16, PINK)):
            cv.circle(px + dx, 626, 7.5, LEAF)
            cv.circle(px + dx, 620, 5.5, col)
            cv.circle(px + dx, 620, 2.2, GOLD)
    # crate of baguettes by the door
    cv.poly([(196, 636), (244, 636), (238, 676), (202, 676)], BROWN)
    for yy in (648, 662):
        cv.line(199, yy, 241, yy, 3, C('5d3717'))
    for i in range(3):
        bx = 208 + i * 13
        cv.line(bx, 640, bx - 4 + i * 5, 592, 14, CRUST_D)
        cv.line(bx, 640, bx - 4 + i * 5, 592, 10, CRUST_L)
        cv.line(bx - 2 + i * 3, 618, bx + 4 + i * 3, 610, 3, CREAM)
    # chalkboard menu
    cv.poly([(368, 676), (424, 676), (416, 606), (376, 606)], TEAL_D)
    cv.poly([(376, 668), (416, 668), (410, 614), (382, 614)], C('24423c'))
    text(cv, 396, 620, 10.5, 'FRESH', CREAM, weight=2.2, spacing=0.1)
    croissant(cv, 396, 650, 10, GOLD)
    cv.line(360, 676, 376, 612, 5, BROWN)
    cv.line(432, 676, 416, 612, 5, BROWN)

    # cat asleep on the warm pavement
    cv.ellipse(300, 700, 34, 13, C('4a3428'))
    cv.circle(332, 692, 13, C('4a3428'))
    cv.poly([(324, 684), (326, 672), (334, 680)], C('4a3428'))
    cv.poly([(336, 682), (342, 672), (346, 684)], C('4a3428'))
    cv.arc(272, 696, 16, 10, math.radians(150), math.radians(330), 6,
           C('4a3428'))
    cv.line(328, 692, 336, 692, 2.4, CREAM)           # closed eye
    text(cv, 356, 652, 15, 'Z', C('cfe4e2'), weight=2.6)
    text(cv, 372, 634, 20, 'Z', C('cfe4e2'), weight=3.2)

    return cv


def write_png(cv, path):
    """Box-downsample 2x and encode a 600x800 RGB PNG with zlib."""
    ow, oh = W // S, H // S
    raw = bytearray()
    px = cv.px
    for y in range(oh):
        raw.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(ow):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for k in range(3):
                raw.append((px[i0 + k] + px[i0 + 3 + k] +
                            px[i1 + k] + px[i1 + 3 + k] + 2) // 4)

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', ow, oh, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', zlib.compress(bytes(raw), 9)) +
           chunk(b'IEND', b''))
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'wb') as f:
        f.write(png)
    return len(png)


def main():
    out = os.environ.get('ENTRY_OUT', '/output/entry.png')
    n = write_png(draw(), out)
    print(f'wrote {out} ({n} bytes, 600x800)')


if __name__ == '__main__':
    main()
