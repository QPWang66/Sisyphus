"""Offscreen PIL rendering: calligraphic brush strokes with a real glow.

Everything is drawn 2x supersampled on two layers — a bright core and a
wider ink layer that gets gaussian-blurred into the glow — then composited
and downscaled. `render(sim, stats)` is a pure function of the sim state.
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .geometry import (A, BASE, BUMPS, DL, DIR, FAR1, FAR2, H, LV, M, NRM, R,
                       SUMMIT, W, catmull, clamp, ease, lerp, terrain)

SS = 2                       # supersample factor


def _mute(rgb, keep=0.8, dark=0.94):
    """Pull a color toward its own gray and darken it a touch — muted, grounded
    tones read more refined than candy-bright ones."""
    g = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return tuple(int((g + (c - g) * keep) * dark) for c in rgb)


SEASONS = tuple(_mute(c) for c in
                ((150, 200, 120),   # spring — tender green
                 (224, 170, 100),   # summer — vintage amber
                 (210, 122, 66),    # autumn — rust
                 (172, 196, 212)))  # winter — pale ice
INK = list(SEASONS[1])       # current ink, eased toward the season each frame
WHITE = (255, 243, 216)      # warm white for stroke cores
DARKINK = (30, 35, 38)       # deep ink for bright wallpapers


def _opacity(alpha):
    return int(255 * clamp(alpha, 0, 1))


class Frame:
    def __init__(self, dark_ink):
        self.dark_ink = dark_ink
        self.rgb = DARKINK if dark_ink else tuple(round(lerp(i, w, 0.85)) for i, w in zip(INK, WHITE))
        size = (W * SS, H * SS)
        self.core = Image.new("RGBA", size)
        self.glow = Image.new("L", size)
        self.dc = ImageDraw.Draw(self.core)
        self.dg = ImageDraw.Draw(self.glow)

    def stroke(self, alpha):
        return (*self.rgb, _opacity(alpha * (1.20 if self.dark_ink else 1.0)))

    def out(self, dim=1.0, out_scale=1, shade=True, glow=True):
        img = self.core
        if glow and not self.dark_ink:
            # Blur opacity alone so transparent black never muddies the seasonal ink.
            base = Image.new("RGBA", self.core.size, tuple(map(int, INK)))
            base.putalpha(self.glow.point(lambda v: int(v * 0.64)).filter(ImageFilter.GaussianBlur(1.1 * SS)))
            img = Image.alpha_composite(base, self.core)
        # A narrow contrasting edge keeps strokes legible over other windows.
        if shade:
            edge = self.core.getchannel("A").filter(ImageFilter.BoxBlur(SS / 2))
            under = Image.new("RGBA", img.size, (250, 250, 247) if self.dark_ink else DARKINK)
            under.putalpha(edge.point(lambda v: min(245, v * 3)))
            img = Image.alpha_composite(under, img)
        if out_scale != SS:                     # HiDPI callers take SS-res as-is
            img = img.resize((W * out_scale, H * out_scale), Image.LANCZOS)
        if dim < 1.0:
            img.putalpha(img.getchannel("A").point(lambda v: int(v * dim)))
        return img


def brush(f, pts, w, alpha, tip=0.22):
    """A calligraphic stroke: sharp entry, full belly, flying exit."""
    line_pts = catmull(pts)
    n = len(line_pts)
    if n < 3:
        return
    left, right = [], []
    for i, p in enumerate(line_pts):
        q = line_pts[min(i + 1, n - 1)] if i < n - 1 else line_pts[i - 1]
        tx, ty = (q[0] - p[0], q[1] - p[1]) if i < n - 1 else (p[0] - q[0], p[1] - q[1])
        tl = math.hypot(tx, ty) or 1
        nx, ny = -ty / tl, tx / tl
        u = i / (n - 1)
        prof = (min(1, u / tip) ** 0.6) * (min(1, (1 - u) / tip) ** 0.45)
        hw = max(0.3, w * prof * (0.75 + 0.45 * math.sin(math.pi * u))) * SS / 2
        left.append((p[0] * SS + nx * hw, p[1] * SS + ny * hw))
        right.append((p[0] * SS - nx * hw, p[1] * SS - ny * hw))
    poly = left + right[::-1]
    f.dg.polygon(poly, fill=_opacity(min(1.0, alpha * 0.9)))
    f.dc.polygon(poly, fill=f.stroke(min(1.0, alpha * 1.15)))
    # flying white (飞白): as the brush lifts, it splits into a couple of dry hairs
    if n >= 6 and alpha > 0.5:
        p, q = line_pts[-1], line_pts[-4]
        dx, dy = p[0] - q[0], p[1] - q[1]
        dl = math.hypot(dx, dy) or 1
        dx, dy, nx, ny = dx / dl, dy / dl, -(p[1] - q[1]) / dl, (p[0] - q[0]) / dl
        for off in (-0.28, 0.28):
            a0 = (p[0] + nx * off * w - dx * w * 0.5,
                  p[1] + ny * off * w - dy * w * 0.5)
            a1 = (a0[0] + dx * w * 1.5, a0[1] + dy * w * 1.5)
            f.dc.line([(a0[0] * SS, a0[1] * SS), (a1[0] * SS, a1[1] * SS)],
                      fill=f.stroke(alpha * 0.35), width=max(1, round(SS * 0.55)))


def line(f, pts, w, alpha, closed=False, glow=True):
    sp = [(p[0] * SS, p[1] * SS) for p in pts]
    if closed:
        sp.append(sp[0])
    if glow:
        f.dg.line(sp, fill=_opacity(min(1.0, alpha * 0.85)), width=int(w * SS * 1.8),
                  joint="curve")
    f.dc.line(sp, fill=f.stroke(min(1.0, alpha * 1.15)), width=max(1, int(w * SS)),
              joint="curve")


def dot(f, p, r, alpha):
    x, y = p[0] * SS, p[1] * SS
    rr = r * SS
    f.dg.ellipse((x - rr * 2, y - rr * 2, x + rr * 2, y + rr * 2), fill=_opacity(alpha * 0.4))
    f.dc.ellipse((x - rr, y - rr, x + rr, y + rr), fill=f.stroke(alpha))


def graded_line(f, pts, w0, w1, a0, a1):
    """A stroke that fades from heavy and inky (near) to thin and pale (far) —
    calligraphic pressure and atmospheric depth in one pass."""
    n = len(pts)
    for i in range(n - 1):
        u = i / (n - 1)
        w, a = lerp(w0, w1, u), lerp(a0, a1, u)
        seg = [(pts[i][0] * SS, pts[i][1] * SS),
               (pts[i + 1][0] * SS, pts[i + 1][1] * SS)]
        f.dg.line(seg, fill=_opacity(a * 0.85), width=int(w * SS * 1.8), joint="curve")
        f.dc.line(seg, fill=f.stroke(a * 1.15), width=max(1, int(w * SS)), joint="curve")
        r = max(1, int(w * SS)) / 2                        # round off the joint
        x, y = pts[i + 1][0] * SS, pts[i + 1][1] * SS
        f.dc.ellipse((x - r, y - r, x + r, y + r), fill=f.stroke(a * 1.15))


@lru_cache(maxsize=2)
def _font(italic):
    size = (13 if italic else 18) * SS
    georgia = "georgiai.ttf" if italic else "georgia.ttf"
    for path, index in (("/System/Library/Fonts/Supplemental/Iowan Old Style.ttc", 2),
                        ("/System/Library/Fonts/Supplemental/Charter.ttc", 1),
                        (f"C:/Windows/Fonts/{georgia}", 0),
                        ("C:/Windows/Fonts/arial.ttf", 0)):
        try:
            return ImageFont.truetype(path, size, index=index if italic else 0)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_season(f, sim):
    """Seasonal touches on random laps — sprouts / fireflies / a leaf / snow."""
    t, s = sim.clock, sim.season
    if s == 0:      # spring — a few sprouts swaying on the slope
        for i, sp in enumerate(sim.spots):
            base = terrain(sp)
            sw = math.sin(t * 1.3 + sim.ph[i]) * 3
            tp = A(A(base, M(NRM, 9 + 2 * math.sin(t + i))), (sw, 0))
            mid = A(LV(base, tp, 0.55), (sw * 0.5, 0))
            brush(f, [base, mid, tp], 1.8, 0.7, tip=0.4)
    elif s == 1:    # summer — two or three fireflies, blinking
        for i, sp in enumerate(sim.spots):
            p = A(terrain(sp), (math.sin(t * 0.7 + sim.ph[i]) * 16,
                                -18 - 8 * math.sin(t * 0.53 + sim.ph[i] * 2)))
            a = max(0.0, math.sin(t * 1.1 + sim.ph[i] * 3))
            if a > 0.05:
                dot(f, p, 1.1, 0.25 + 0.6 * a)
    elif s == 2:    # autumn — now and then a leaf spirals down
        for i, sp in enumerate(sim.spots[:2]):
            fl = (t * 0.09 + sim.ph[i]) % 1.0
            p = A(terrain(sp), (math.sin(t * 1.7 + sim.ph[i]) * 10, -70 + fl * 85))
            ang = t * 2 + sim.ph[i]
            d = (math.cos(ang) * 3.5, math.sin(ang) * 1.8)
            brush(f, [A(p, M(d, -1)), p, A(p, d)], 2.2, 0.7, tip=0.5)
    else:           # winter — sparse snow
        for i in range(8):
            ph = sim.ph[i % len(sim.ph)] + i * 1.7
            fl = (t * (0.05 + 0.012 * (i % 3)) + ph * 0.13) % 1.0
            x = (ph * 61.8) % W
            dot(f, (x + math.sin(t * 0.8 + ph) * 6, fl * H), 0.9, 0.5)


def draw_ground(f, sim):
    for far, alpha in ((FAR1, 0.13), (FAR2, 0.10)):
        line(f, far, 0.8, alpha, glow=False)
    pts = [A(BASE, M(DIR, -R * 5.1))]
    pts += [terrain(t) for t, _ in BUMPS]
    for d in ((10, 9), (20, 13), (30, 26), (46, 33), (62, 52)):  # jagged far side
        pts.append(A(SUMMIT, d))
    graded_line(f, pts, 2.6, 0.7, 0.62, 0.16)
    if sim.windy and sim.state in ("TOP", "ROLL", "WATCH"):    # wind at the crest
        t = sim.clock
        wp = [A(A(SUMMIT, (-30 + i * 9, -16 - i * 1.5)),
                (0, math.sin(t * 3 + i * 0.9) * 2.5)) for i in range(9)]
        line(f, wp, 1.0, 0.10 + 0.08 * math.sin(t * 1.7), glow=False)


def draw_meteor(f, ev):
    """A meteor over the far ridge. He watches. Then back to work."""
    p = ev["p"]
    a, b = (W * 0.12, H * 0.10), (W * 0.82, H * 0.30)
    pos = LV(a, b, p)
    fade = min(1.0, 4 * p, 4 * (1 - p))
    tail = LV(a, b, max(0, p - 0.19))
    brush(f, [tail, LV(tail, pos, 0.78), pos], 1.5, 0.70 * fade, tip=0.48)
    dot(f, pos, 2.1, 0.95 * fade)


def draw_bird(f, sim):
    """A small bird: lands on the boulder, will not be touched."""
    ph, t = sim.bird["ph"], sim.bird["t"]
    perch = A(sim.ball_center, (0, -R * sim.rock - 3))
    if ph == "in":
        p = 1 - (1 - min(1, t / 1.2)) ** 2
        pos, flap = LV(A(perch, (130, -80)), perch, p), math.sin(t * 16) * 0.8
    elif ph == "perch":
        pos, flap = A(perch, (0, math.sin(t * 2.2) * 0.6)), 0.12
    else:
        p = (min(1, t / 1.2)) ** 1.5
        pos, flap = LV(perch, A(perch, (150, -110)), p), math.sin(t * 18) * 0.9
    if ph == "perch":
        nod = 2 * max(0, math.sin(t * 4)) ** 6
        brush(f, [A(pos, (-4, -1)), pos, A(pos, (8, -4))], 3.6, 0.86)
        dot(f, A(pos, (-3, -3 + nod)), 1.9, 0.92)
        line(f, [A(pos, (-6, -2 + nod)), A(pos, (-3, -3 + nod))], 1, 0.9)
    else:
        for sign in (-1, 1):
            brush(f, [pos, A(pos, (4 * sign, -3)), A(pos, (9 * sign, -8 * flap))],
                  1.7, 0.85)
        dot(f, pos, 1.4, 0.85)


# the companion walks the far ridge itself — its ascending first stretch, never
# the dips beyond. his feet are literally on FAR1, so he never floats.
COMP_PATH = FAR1[:3]


def draw_companion(f, ev, clock):
    """Another one, far away on another ridge, pushing another boulder.
    He fades out before the crest; his climb is never seen finished."""
    p = ev["p"]
    seg = p * (len(COMP_PATH) - 1)
    i = min(int(seg), len(COMP_PATH) - 2)
    pos = LV(COMP_PATH[i], COMP_PATH[i + 1], seg - i)          # his feet
    d = (COMP_PATH[i + 1][0] - COMP_PATH[i][0], COMP_PATH[i + 1][1] - COMP_PATH[i][1])
    dl = math.hypot(*d) or 1
    d = (d[0] / dl, d[1] / dl)
    n = (0.0, -1.0)                                            # up, simply
    a = 0.65 * min(1.0, 6 * p, 6 * (1 - p))                    # fades in and out
    s = 4.0                                                    # his scale unit
    ball = A(A(pos, M(d, s * 3.9)), M(n, s * 1.4))             # his boulder
    th = p * 40
    line(f, [A(ball, (math.cos(th + j * math.tau / 6) * s * 1.4,
                      math.sin(th + j * math.tau / 6) * s * 1.4))
             for j in range(6)], 1.0, a, closed=True, glow=False)
    hip = A(pos, M(n, s * 2.0))
    chest = A(A(hip, M(n, s * 1.7)), M(d, s * 0.9))            # bent into the push
    head = A(A(chest, M(n, s * 0.9)), M(d, s * 0.5))
    sw = math.sin(clock * 5.0)
    for sign in (1, -1):                                       # two little legs
        foot = A(pos, M(d, s * 0.9 * sw * sign))
        line(f, [hip, A(LV(hip, foot, 0.5), M(d, s * 0.4)), foot], 1.1, a, glow=False)
    line(f, [hip, A(LV(hip, chest, 0.6), M(d, s * 0.5)), chest], 1.3, a, glow=False)
    line(f, [chest, A(ball, M(d, -s * 1.2))], 1.1, a, glow=False)   # arm on the rock
    line(f, [A(head, (-s * 0.55, 0)), A(head, (0, -s * 0.55)),
             A(head, (s * 0.55, 0)), A(head, (0, s * 0.55))],
         1.0, a, closed=True, glow=False)                      # a tiny head loop


BOULDER_RADII = (1.0, 0.86, 1.08, 0.92, 1.12, 0.84, 1.05, 0.90, 1.10, 0.88)


def boulder_pts(center, theta, scale=1.0):
    n = len(BOULDER_RADII)
    return [A(center, (math.cos(theta + i * math.tau / n) * R * rr * scale,
                       math.sin(theta + i * math.tau / n) * R * rr * scale))
            for i, rr in enumerate(BOULDER_RADII)]


def draw_boulder(f, sim, center, theta):
    rk = sim.rock
    pts = boulder_pts(center, theta, rk)
    outline = [(x * SS, y * SS) for x, y in pts]
    f.dg.polygon(outline, fill=0)
    f.dc.polygon(outline, fill=f.stroke(0.045 if f.dark_ink else 0.09))
    line(f, pts, R * 0.10 * rk, 0.95, closed=True)
    for pos, age in sim.dust:                                  # impact dust
        x, y, vx, vy = pos
        kk = age * (1 - age * 0.5)
        dot(f, (x + vx * kk, y + vy * kk), 1.0, 0.5 * (1 - age / 0.8))


def draw_figure(f, sim, feet, ball_c):
    e, t, fc, fl = sim.effort, sim.clock, sim.face, sim.fallen
    q, ch = sim.sit, sim.chaos
    tug = ease(sim.tug)
    move = sim.moving * (1 - fl) * (1 - q)
    step = math.sin(sim.walk)
    swing = move * step * fc
    brace = sim.push * (1 - move)
    catch = sim.slip_off * DL * sim.push
    dip = 2.5 * move * step ** 2 + brace * (2 + 2 * math.sin(t * 7)) + catch * 0.5
    hip = A(feet, (3 * sim.lean * sim.push + 6 * fc * tug, dip - R * 1.2 + 6 * tug))
    if q:
        seat = A(terrain(-R * (1.22 + sim.rock) / DL), M(NRM, 2))
        hip = LV(hip, seat, q)
        hip = A(hip, M(NRM, 3 * math.sin(math.pi * q)))
    hip = LV(hip, A(feet, M(DIR, -R * 0.65)), fl)
    lean = fc * sim.lean - 0.24 * sim.rest
    up = (math.sin(lean), -math.cos(lean))
    fwd = M(DIR, fc)
    head_r = R * 0.40
    amp = R * 0.045 * (0.35 + 0.65 * e) * (1 + 0.6 * ch)
    trem = M((math.sin(t * 34), math.sin(t * 29 + 1.7)), R * 0.02 * e * (1 + ch))
    breath = math.sin(t * 2.5 + sim.ph[0]) * (1 + q)
    chest = A(A(hip, M(up, R + breath)), (4 * fc * e - catch * 0.6, 0))
    chest = LV(A(chest, trem), A(A(hip, M(DIR, -R)), M(NRM, 5)), fl)
    if q:
        # The shoulder rests on the downhill edge, even on a heavy day.
        shoulder = (BASE[0] - 1.54 * R * sim.rock + 1, BASE[1] - 5 + 0.35 * breath)
        chest = LV(chest, shoulder, q)
        chest = A(chest, (-11 * math.sin(math.pi * q), 0))
    head_c = A(chest, (3 * fc * (1 - sim.push), -10))
    sigh = math.sin(math.pi * sim.st / sim.dur["WATCH"]) if sim.state == "WATCH" else 0
    head_c = A(head_c, (-3 * sim.push - 5 * sigh, 3 * sigh + 2 * sim.lean * sim.push))
    head_c = LV(head_c, A(chest, M(DIR, -10)), fl)
    head_c = LV(head_c, A(chest, (-7, -8 + breath * 0.5)), q)
    if sim.blocked > 0.02 and sim.cursor:
        head_c = A(head_c, M(fwd, 4 * sim.blocked))

    # Plant both feet when he stops, even if a step was halfway through.
    stride = lerp(0.35 + 0.43 * max(brace, tug), step * 0.65, move)
    legs = []
    for sign in (1, -1):
        lift = max(0, sign * math.cos(sim.walk)) * move
        offset = R * stride * sign
        foot = terrain(sim.foot_t + offset / DL)
        foot = A(foot, M(NRM, 7 * lift))
        foot = LV(foot, A(feet, M(NRM, 5 + 5 * sign)), fl)
        bend = 3 + 4 * lift + 3 * max(0, sign * fc * stride) + e
        knee = A(LV(hip, foot, 0.5), (fc * bend * (1 - fl), 0))
        knee = A(knee, M(NRM, 3 * fl))
        if q:
            heel = A(seat, M(DIR, -18 if sign == 1 else -34))
            foot = LV(foot, heel, q)
            knee = LV(knee, A(LV(seat, heel, 0.5), M(NRM, 14 if sign == 1 else 2)), q)
        legs.append((knee, foot))

    def sway(pts, t0):
        out = [pts[0]]
        for i, p in enumerate(pts[1:-1], 1):
            ph = sim.ph[i % len(sim.ph)]
            out.append(A(p, (math.sin(t0 * 2.1 + ph + i * 1.3) * amp,
                             math.cos(t0 * 1.7 + ph + i * 0.9) * amp * 0.7)))
        out.append(pts[-1])
        return out

    # one flowing line: head base → bowed back → hip → trailing leg. one stroke.
    belly = A(LV(hip, chest, 0.5), M(fwd, -R * 0.17 * e))
    belly = A(belly, (3 * q, 0))
    body = [LV(head_c, chest, 0.55), chest, belly, hip] + list(legs[0])
    brush(f, sway(body, t), R * 0.30, 0.92, tip=0.12)
    brush(f, sway([hip] + list(legs[1]), t + 2.2), R * 0.24, 0.80, tip=0.2)

    # head — a wobbly organic loop, no face, never a perfect circle
    hpts = []
    for i in range(13):
        a = i * math.tau / 12
        rr = head_r * (1 + 0.10 * math.sin(3 * a + t * 1.6 + sim.ph[2])
                       + 0.05 * math.sin(5 * a - t))
        hpts.append(A(head_c, (math.cos(a) * rr, math.sin(a) * rr * 1.08)))
    line(f, hpts, R * 0.13, 0.95, closed=True)

    # A dropped arm swings on the descent. A raised hand makes each pause legible.
    hand = A(chest, (fc * (6 - 12 * swing), 18 - 5 * abs(swing)))
    elbow = A(chest, (-fc * (2 + 5 * swing), 10))
    if sim.meteor and sim.meteor["paused"]:
        gesture = LV((3 * fc, 15), (12, -12), min(1, (1 - sim.meteor["p"]) * 6))
    elif sim.companion and sim.companion["paused"]:
        gesture = (-15 + 4 * math.sin(t * 9), -16)
    else:
        gesture = (3 * fc, 15)                  # hand on hip
    hand = LV(hand, A(chest, gesture), sim.rest)
    elbow = LV(elbow, A(chest, (clamp(gesture[0] / 3, -1, 1) * 13, gesture[1] * 0.4 + 4)), sim.rest)
    hand = LV(hand, A(chest, (17 * fc, -4)), sim.blocked)
    elbow = LV(elbow, A(chest, (10 * fc, 6)), sim.blocked)
    hand = LV(hand, A(legs[0][0], (-5, 4)), q)
    elbow = LV(elbow, A(chest, (-12, 8)), q)
    if sim.wipe:
        # Two passes across the brow, then let the arm drop.
        phase = 1 - sim.wipe
        weight = min(1, phase * 5, sim.wipe * 4)
        brow = A(head_c, (-7 * math.cos(phase * math.tau * 2), -5))
        hand = LV(hand, brow, weight)
        elbow = LV(elbow, A(chest, (15, -5 + 3 * math.sin(phase * math.tau))), weight)
        if 0.32 < phase < 0.75:
            fall = (phase - 0.32) / 0.43
            dot(f, A(head_c, (-10 - 6 * fall, 13 * fall ** 2)), 1.5, 1 - fall)
    contact = A(ball_c, M((-0.66, 0.36), R * sim.rock))
    hand = LV(hand, contact, sim.push)
    bend = 4 + 0.25 * catch + 0.05 * max(0, math.dist(chest, contact) - 35)
    elbow = LV(elbow, A(LV(chest, contact, 0.5), (3, bend)), sim.push)
    if tug:
        grip = A(ball_c, M(DIR, -0.7 * fc * R * sim.rock))
        hand = LV(hand, grip, tug)
        elbow = LV(elbow, A(LV(chest, grip, 0.5), (0, 6 + 12 * (1 - tug))), tug)
    hand = LV(hand, A(hip, M(DIR, -5)), fl)
    elbow = LV(elbow, A(chest, M(NRM, 8)), fl)
    brush(f, sway([chest, elbow, hand], t + 4.1), R * 0.20, 0.85, tip=0.22)


def render(sim, stats=None, out_scale=1, shade=True, glow=True):
    """One full frame as a PIL RGBA image, W*out_scale × H*out_scale."""
    tgt = SEASONS[sim.season]
    for i in range(3):
        INK[i] += (tgt[i] - INK[i]) * 0.02      # the season fades in over ~2s
    f = Frame(sim.dark_ink)
    draw_ground(f, sim)
    if sim.flourish:
        draw_season(f, sim)
    if sim.meteor:
        draw_meteor(f, sim.meteor)
    if sim.companion:
        draw_companion(f, sim.companion, sim.clock)
    radius = R * sim.rock
    for bt, age in sim.trail:
        c = A(terrain(bt), M(NRM, radius))
        line(f, boulder_pts(c, bt * DL / radius, sim.rock),
             1.2, 0.16 * (1 - age / 0.5), closed=True, glow=False)
    # Let the stone pass in front of him, with the fading trail behind.
    ball_c = sim.ball_center
    draw_figure(f, sim, sim.feet, ball_c)
    draw_boulder(f, sim, ball_c, sim.ball_t * DL / radius)
    if sim.bird:
        draw_bird(f, sim)
    if stats and sim.info > 0.02:                               # today's numbers
        x = 24 * SS
        for text, italic in ((f"{stats.keys:,}", False), ("keys today   ·   ", True),
                             ("0 m", False), ("net displacement", True)):
            font = _font(italic)
            if italic:
                x += 6 * SS
            alpha = 0.88 if italic else 1.0
            f.dc.text((x, 31 * SS), text, font=font, anchor="ls", fill=f.stroke(alpha * sim.info))
            x += f.dc.textlength(text, font=font)
    return f.out(sim.dim, out_scale, shade, glow)
