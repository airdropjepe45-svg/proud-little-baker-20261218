#!/usr/bin/env python3
"""Proud Little Baker: a deterministic vector illustration.

A tiny flour-dusted kitchen robot proudly holds a hilariously lopsided
sourdough loaf overhead. The heavy end bends one arm like a spring,
tips the whole body the other way and lifts one foot off the floor --
while the robot grins as if everything went exactly to plan.

Pure standard library: shapes are scanline-filled polygons rendered at
2x and box-downsampled, then written as a PNG with zlib. Two runs are
byte-identical; no network, no fonts, no randomness.
"""
import math
import os
import struct
import zlib

S = 2                 # supersample factor
W = H = 1024
SW = SH = W * S


def hx(c):
    return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    def set_row_span(self, y, x0, x1, rgb, alpha=255):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        base = (y * SW + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(rgb) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = rgb
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(r * a + self.px[i] * ia)
                self.px[i + 1] = int(g * a + self.px[i + 1] * ia)
                self.px[i + 2] = int(b * a + self.px[i + 2] * ia)

    def fill_poly(self, pts, color, alpha=255, grad=None):
        """Scanline fill. color is rgb, or grad=(top_rgb, bottom_rgb, y0, y1)."""
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(SH - 1, int(math.ceil(max(ys))))
        edges = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if y1 == y2:
                continue
            if y1 > y2:
                x1, y1, x2, y2 = x2, y2, x1, y1
            edges.append((y1, y2, x1, (x2 - x1) / (y2 - y1)))
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            xs = []
            for y1, y2, x1, dxdy in edges:
                if y1 <= yc < y2:
                    xs.append(x1 + (yc - y1) * dxdy)
            if len(xs) < 2:
                continue
            xs.sort()
            if grad is not None:
                top, bot, gy0, gy1 = grad
                t = (yc / S - gy0) / max(1.0, gy1 - gy0)
                rgb = mix(top, bot, min(1.0, max(0.0, t)))
            else:
                rgb = color
            for i in range(0, len(xs) - 1, 2):
                self.set_row_span(y, int(math.ceil(xs[i] - 0.5)),
                                  int(math.floor(xs[i + 1] - 0.5)), rgb, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, grad=None, rot=0.0):
        pts = []
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(72):
            t = 2 * math.pi * i / 72
            x, y = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
        self.fill_poly(pts, color, alpha, grad)

    def thick_line(self, pts, width, color, alpha=255):
        """Polyline with round joints/caps, drawn as segment quads + discs."""
        r = width / 2.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln * r, dx / ln * r
            self.fill_poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                            (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
                           color, alpha)
        for x, y in pts:
            self.ellipse(x, y, r, r, color, alpha)

    def stroke_poly(self, pts, width, color, alpha=255, close=True):
        p = list(pts) + ([pts[0]] if close else [])
        self.thick_line(p, width, color, alpha)


def bez(p0, p1, p2, p3, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def chain(*segs):
    out = []
    for s in segs:
        out.extend(s[1:] if out else s)
    return out


def rrect(cx, cy, w, h, r, rot=0.0):
    pts = []
    ca, sa = math.cos(rot), math.sin(rot)
    for ccx, ccy, a0 in ((w/2-r, -h/2+r, -90), (w/2-r, h/2-r, 0),
                         (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180)):
        for i in range(13):
            t = math.radians(a0 + 90 * i / 12)
            x, y = ccx + r * math.cos(t), ccy + r * math.sin(t)
            pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


INK = hx("#4a3428")


def draw():
    c = Canvas()

    # ---- background: warm kitchen wall, big soft arch of window light
    for y in range(H):
        t = y / H
        rgb = mix(hx("#f8ecd4"), hx("#f0d9b4"), t)
        c.fill_poly([(0, y), (W, y), (W, y + 1), (0, y + 1)], rgb)
    # one big soft sun disc behind the pair, nothing else competing
    for r, a in ((440, 34), (385, 44), (332, 58)):
        c.ellipse(512, 470, r, r, hx("#ffe9b8"), alpha=a)
    # floor / counter
    c.fill_poly([(0, 884), (W, 884), (W, H), (0, H)], hx("#e3b98a"))
    c.fill_poly([(0, 884), (W, 884), (W, 900), (0, 900)], hx("#cfa06f"))
    for x in range(-100, 1150, 150):
        c.thick_line([(x, 1024), (x + 90, 902)], 5, hx("#d8ab7c"))

    # soft shadow under robot (layered translucent ellipses)
    for rx, ry, a in ((300, 46, 26), (250, 38, 34), (195, 30, 44)):
        c.ellipse(500, 938, rx, ry, hx("#8a5a33"), alpha=a)

    # ================= ROBOT (leaning left, countering the loaf) =====
    # legs: left planted on tiptoe, right lifted and bent
    c.thick_line([(452, 828), (438, 896)], 44, hx("#3f7d7a"))
    c.thick_line([(452, 828), (438, 896)], 30, hx("#57a39c"))
    c.thick_line([(545, 820), (618, 858), (600, 918)], 44, hx("#3f7d7a"))
    c.thick_line([(545, 820), (618, 858), (600, 918)], 30, hx("#57a39c"))
    # feet: left shoe flat-ish on tiptoe, right shoe kicked up
    c.fill_poly(rrect(432, 922, 118, 44, 22, rot=-0.10), hx("#b5502f"))
    c.fill_poly(rrect(432, 912, 118, 26, 13, rot=-0.10), hx("#cf6a42"))
    c.fill_poly(rrect(618, 932, 112, 44, 22, rot=0.55), hx("#b5502f"))
    c.fill_poly(rrect(606, 920, 104, 26, 13, rot=0.55), hx("#cf6a42"))

    # torso: round enamel body tilted left, rust apron
    body = chain(bez((330, 700), (330, 610), (390, 585), (478, 590)),
                 bez((478, 590), (580, 596), (622, 650), (612, 742)),
                 bez((612, 742), (604, 830), (545, 862), (462, 858)),
                 bez((462, 858), (372, 854), (330, 792), (330, 700)))
    c.fill_poly(body, hx("#f6ead2"),
                grad=(hx("#fff8e8"), hx("#ecd9b8"), 585, 865))
    c.stroke_poly(body, 6, hx("#c9a87e"))
    apron = chain(bez((386, 668), (450, 642), (540, 648), (576, 682)),
                  bez((576, 682), (586, 770), (548, 838), (474, 842)),
                  bez((474, 842), (398, 838), (368, 762), (386, 668)))
    c.fill_poly(apron, hx("#c65a35"),
                grad=(hx("#d96f45"), hx("#a8462a"), 645, 845))
    c.stroke_poly(apron, 6, hx("#8f3a20"))
    # apron pocket + a soft flour smear (not a paw print)
    c.fill_poly(rrect(492, 792, 112, 68, 16, rot=0.03), hx("#b34c2c"))
    c.stroke_poly(rrect(492, 792, 112, 68, 16, rot=0.03), 5, hx("#8f3a20"))
    for x, y, rx, ry, a in ((438, 716, 30, 16, 105), (462, 702, 20, 11, 85),
                            (528, 728, 17, 10, 75)):
        c.ellipse(x, y, rx, ry, hx("#ffffff"), alpha=a, rot=-0.3)
    # apron straps over the shoulders
    c.thick_line([(408, 664), (398, 612)], 20, hx("#a8462a"))
    c.thick_line([(548, 664), (556, 614)], 20, hx("#a8462a"))
    # neckerchief knot
    c.fill_poly([(438, 622), (516, 618), (478, 676)], hx("#3f7d7a"))
    c.ellipse(478, 626, 22, 18, hx("#57a39c"))

    # arms raised to the loaf: left long & straight, right buckled
    # (drawn before head so shoulders tuck behind)
    c.thick_line([(368, 660), (278, 505), (298, 345)], 52, hx("#3f7d7a"))
    c.thick_line([(368, 660), (278, 505), (298, 345)], 36, hx("#6db5ad"))
    c.thick_line([(578, 652), (692, 624), (620, 508), (738, 412)], 52,
                 hx("#3f7d7a"))
    c.thick_line([(578, 652), (692, 624), (620, 508), (738, 412)], 36,
                 hx("#6db5ad"))
    # elbow joint discs
    c.ellipse(278, 505, 30, 30, hx("#57a39c"))
    c.ellipse(692, 624, 30, 30, hx("#57a39c"))
    c.ellipse(620, 508, 27, 27, hx("#57a39c"))

    # ---- head: big rounded enamel head, tilted proudly
    head = rrect(452, 512, 318, 272, 96, rot=-0.06)
    c.fill_poly(head, hx("#fdf3dd"),
                grad=(hx("#fffaf0"), hx("#f0dcba"), 380, 650))
    c.stroke_poly(head, 7, hx("#c9a87e"))
    # ear caps
    c.ellipse(292, 528, 34, 52, hx("#57a39c"), rot=-0.06)
    c.ellipse(292, 528, 18, 34, hx("#3f7d7a"), rot=-0.06)
    c.ellipse(612, 496, 34, 52, hx("#57a39c"), rot=-0.06)
    c.ellipse(612, 496, 18, 34, hx("#3f7d7a"), rot=-0.06)
    # face screen
    face = rrect(452, 522, 252, 196, 78, rot=-0.06)
    c.fill_poly(face, hx("#2e4a4a"),
                grad=(hx("#3a5c5a"), hx("#223c3c"), 425, 625))
    # eyes looking up at the heavy end, brows raised
    for ex, ey in ((398, 502), (500, 494)):
        c.ellipse(ex, ey, 29, 35, hx("#fffdf4"))
        c.ellipse(ex + 13, ey - 12, 15, 18, hx("#24302e"))
        c.ellipse(ex + 18, ey - 19, 6, 7, hx("#ffffff"))
    c.thick_line(bez((362, 448), (388, 428), (420, 428), (438, 444), 16),
                 11, hx("#ffd98a"))
    c.thick_line(bez((466, 440), (494, 420), (526, 422), (542, 438), 16),
                 11, hx("#ffd98a"))
    # proud open grin
    mouth = chain(bez((404, 556), (430, 606), (492, 606), (514, 548)),
                  bez((514, 548), (478, 572), (438, 574), (404, 556)))
    c.fill_poly(mouth, hx("#7a2e22"))
    tongue = chain(bez((436, 588), (458, 570), (488, 572), (498, 586)),
                   bez((498, 586), (482, 600), (452, 600), (436, 588)))
    c.fill_poly(tongue, hx("#ef8a7a"))
    c.thick_line(bez((404, 556), (430, 606), (492, 606), (514, 548), 20),
                 8, hx("#ffd98a"))
    # rosy cheeks
    c.ellipse(356, 562, 26, 16, hx("#f2a184"), alpha=190, rot=-0.2)
    c.ellipse(552, 548, 26, 16, hx("#f2a184"), alpha=190, rot=-0.2)
    # flour dust on head: forehead smear + cheek dab + speckles
    c.ellipse(372, 428, 42, 17, hx("#ffffff"), alpha=185, rot=-0.25)
    c.ellipse(556, 596, 30, 17, hx("#ffffff"), alpha=175, rot=0.3)
    for x, y, r in ((330, 462, 9), (520, 412, 8), (576, 452, 7),
                    (348, 610, 8), (470, 402, 7)):
        c.ellipse(x, y, r, r * 0.8, hx("#ffffff"), alpha=220)
    # one small headlamp button, flour-dusted
    c.ellipse(452, 404, 15, 11, hx("#e07850"))
    c.ellipse(452, 400, 15, 7, hx("#ffffff"), alpha=190)

    # ================= LOAF: hilariously lopsided sourdough =========
    # small pointy tail on the left, huge drooping dome on the right
    loaf = chain(
        bez((268, 268), (276, 208), (336, 176), (414, 182)),
        bez((414, 182), (492, 76), (632, 44), (742, 98)),
        bez((742, 98), (852, 148), (894, 264), (856, 372)),
        bez((856, 372), (830, 452), (744, 472), (656, 436)),
        bez((656, 436), (560, 402), (462, 382), (378, 362)),
        bez((378, 362), (306, 344), (268, 316), (268, 268)))
    c.fill_poly(loaf, hx("#c9823e"),
                grad=(hx("#ecb96e"), hx("#9c5a26"), 45, 475))
    c.stroke_poly(loaf, 8, hx("#7c4a20"))
    # baked shading: sagging belly under the heavy end, crust side band
    belly = chain(bez((330, 344), (500, 392), (716, 456), (848, 366)),
                  bez((848, 366), (824, 448), (742, 472), (654, 436)),
                  bez((654, 436), (548, 398), (428, 372), (330, 344)))
    c.fill_poly(belly, hx("#8f5426"), alpha=90)
    c.ellipse(632, 148, 180, 70, hx("#f6cf8a"), alpha=60, rot=-0.10)
    # the score: one bold pale slash opening across the dome
    score = chain(bez((430, 198), (546, 134), (686, 138), (788, 208)),
                  bez((788, 208), (676, 180), (544, 182), (430, 198)))
    c.fill_poly(score, hx("#f9e7c0"))
    c.thick_line(bez((430, 198), (546, 134), (686, 138), (788, 208), 24),
                 7, hx("#8f5426"))
    ear = chain(bez((482, 174), (584, 122), (694, 132), (756, 186)),
                bez((756, 186), (652, 158), (556, 158), (482, 174)))
    c.fill_poly(ear, hx("#dda354"))
    # flour dusting on the crust: a scatter of tiny specks, not spots
    for x, y, r in ((322, 258, 7), (352, 242, 5), (296, 276, 5),
                    (700, 286, 6), (736, 264, 5), (668, 306, 5),
                    (520, 262, 5), (556, 246, 4)):
        c.ellipse(x, y, r, r * 0.7, hx("#fff6e2"), alpha=150)
    # hands gripping the crust (over the loaf so the hold reads)
    for hx_, hy_ in ((306, 340), (742, 414)):
        c.ellipse(hx_, hy_, 40, 34, hx("#fdf3dd"))
        c.stroke_poly([(hx_ + 40 * math.cos(t), hy_ + 34 * math.sin(t))
                       for t in [i * math.pi / 24 for i in range(48)]],
                      6, hx("#c9a87e"))
        for k in range(3):
            fx = hx_ - 22 + k * 22
            c.thick_line([(fx, hy_ - 26), (fx + 4, hy_ - 4)], 9,
                         hx("#e6d3ae"))
    # one flour skid under the planted foot, dust falling off the loaf
    c.ellipse(352, 934, 56, 17, hx("#ffffff"), alpha=165)
    c.ellipse(306, 924, 32, 12, hx("#ffffff"), alpha=120)
    for x, y, r in ((252, 420, 8), (856, 500, 9), (892, 392, 7)):
        c.ellipse(x, y, r, r * 0.8, hx("#ffffff"), alpha=205)
    return c


def downsample(c):
    out = bytearray(W * H * 3)
    px = c.px
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        base = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            o = base + 3 * x
            out[o] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3] + 2) >> 2
            out[o + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] +
                          px[i1 + 4] + 2) >> 2
            out[o + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] +
                          px[i1 + 5] + 2) >> 2
    return out


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    data = png_bytes(downsample(draw()))
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print(path, len(data))


if __name__ == "__main__":
    main()
