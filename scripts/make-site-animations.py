#!/usr/bin/env python3
"""Generates the Lottie animations used by the website (docs/assets/lottie/*.json).

The animations are described here in code instead of being drawn in After Effects, so anyone
can change them without design tools:

    scripts/make-site-animations.py

Everything loops, uses plain shapes only (no text, images or expressions) and runs at 30 fps.
"""
import json
import math
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "assets", "lottie")
FPS = 30

WHITE = (1, 1, 1)
AMBER = (1.0, 0.81, 0.54)      # the voice going in
ORANGE = (1.0, 0.48, 0.24)     # Dubon
PINK = (1.0, 0.37, 0.64)       # the voice coming out
VIOLET = (0.62, 0.55, 1.0)
BLACK = (0, 0, 0)

TAU = 2 * math.pi


# ---------------------------------------------------------------- Lottie building blocks

def static(v):
    return {"a": 0, "k": v}


def keys(frames, linear=False):
    """Animated property from [(frame, value), ...]. Eases in and out unless linear."""
    out = []
    for n, (t, v) in enumerate(frames):
        k = {"t": round(t, 2), "s": [round(x, 2) for x in (v if isinstance(v, (list, tuple)) else [v])]}
        if n < len(frames) - 1:
            k["i"] = {"x": [1 if linear else 0.4], "y": [1]}
            k["o"] = {"x": [0 if linear else 0.6], "y": [0]}
        out.append(k)
    return {"a": 1, "k": out}


def prop(v):
    """Accept either a ready-made animated property or a plain value."""
    return v if isinstance(v, dict) else static(list(v) if isinstance(v, tuple) else v)


def transform(p=(0, 0), s=(100, 100), o=100, r=0, a=(0, 0)):
    return {"ty": "tr", "p": prop(p), "a": prop(a), "s": prop(s), "r": prop(r), "o": prop(o)}


def group(items, **kw):
    return {"ty": "gr", "it": list(items) + [transform(**kw)]}


def rect(w, h, r=0, p=(0, 0)):
    return {"ty": "rc", "d": 1, "s": prop((w, h)), "p": prop(p), "r": prop(r)}


def ellipse(w, h=None, p=(0, 0)):
    size = w if isinstance(w, dict) else (w, h if h is not None else w)
    return {"ty": "el", "d": 1, "s": prop(size), "p": prop(p)}


def path(points, tin=None, tout=None, closed=False):
    zero = [[0, 0]] * len(points)
    return {"ty": "sh", "ks": static({"i": tin or zero, "o": tout or zero, "v": [list(p) for p in points], "c": closed})}


def fill(color, o=100):
    c = color if isinstance(color, dict) else static(list(color) + [1])
    return {"ty": "fl", "c": c, "o": prop(o), "r": 1}


def stroke(color, w, o=100):
    return {"ty": "st", "c": static(list(color) + [1]), "o": prop(o), "w": prop(w), "lc": 2, "lj": 2}


def trim(s=0, e=100):
    return {"ty": "tm", "s": prop(s), "e": prop(e), "o": static(0), "m": 1}


def layer(name, shapes, frames, p=(0, 0), o=100, s=(100, 100)):
    scale = s if isinstance(s, dict) else static([s[0], s[1], 100])
    return {"ddd": 0, "ty": 4, "nm": name, "sr": 1, "ao": 0, "bm": 0, "ip": 0, "op": frames, "st": 0,
            "ks": {"o": prop(o), "r": static(0), "p": prop(p), "a": static([0, 0, 0]), "s": scale},
            "shapes": list(shapes)}


def animation(name, w, h, frames, layers):
    for n, l in enumerate(layers):
        l["ind"] = n + 1
    return {"v": "5.9.0", "fr": FPS, "ip": 0, "op": frames, "w": w, "h": h, "nm": name, "ddd": 0, "assets": [], "layers": layers}


def arc(cx, cy, r, a0, a1, steps=4):
    """Points and tangents approximating a circular arc (degrees, clockwise in screen space)."""
    pts, tin, tout = [], [], []
    span = math.radians(a1 - a0) / steps
    k = 4 / 3 * math.tan(span / 4) * r
    for n in range(steps + 1):
        a = math.radians(a0) + span * n
        pts.append([cx + r * math.cos(a), cy + r * math.sin(a)])
        tx, ty = -math.sin(a) * k, math.cos(a) * k
        tin.append([-tx, -ty] if n > 0 else [0, 0])
        tout.append([tx, ty] if n < steps else [0, 0])
    return pts, tin, tout


# ---------------------------------------------------------------- shared motion

def speech(t, period=60):
    """Loudness of someone talking: phrases with a breath in between. Zero at every period."""
    return 0.5 - 0.5 * math.cos(TAU * t / period)


def bars(n, spacing, width, height, color, frames, level, step=4, seed=0.0, o=100):
    """A row of rounded bars, centred on the layer origin, dancing to level(t) in 0..1."""
    items = []
    for i in range(n):
        x = (i - (n - 1) / 2) * spacing
        k = 2 + (i * 3 + int(seed)) % 5                         # whole cycles per loop keep it seamless
        phase = seed + i * 1.7
        frames_ = []
        for t in range(0, frames + 1, step):
            wobble = 0.35 + 0.65 * abs(math.sin(TAU * k * t / frames + phase))
            frames_.append((t, (100, 12 + 88 * level(t) * wobble)))
        items.append(group([rect(width, height, width / 2), fill(color, o)], p=(x, 0), s=keys(frames_)))
    return items


def travelling_dots(x0, x1, frames, color, count=3, period=40):
    """Dots drifting from x0 to x1, fading in and out."""
    items = []
    for n in range(count):
        offset = n * period / count
        pos, opa = [], []
        t = -offset
        while t < frames:
            a, b = max(t, 0), min(t + period, frames)
            if b > a:
                fa, fb = (a - t) / period, (b - t) / period
                pos += [(a, (x0 + (x1 - x0) * fa, 0)), (b, (x0 + (x1 - x0) * fb, 0))]
                opa += [(a, 100 * math.sin(math.pi * fa)), ((a + b) / 2, 100 * math.sin(math.pi * (fa + fb) / 2)),
                        (b, 100 * math.sin(math.pi * fb))]
            t += period
        items.append(group([ellipse(7), fill(color)], p=keys(pos, linear=True), o=keys(opa, linear=True)))
    return items


def rings(size0, size1, frames, color, period=60, width=3):
    """Two rings expanding and fading, half a period apart."""
    def ring(offset):
        size, opa = [], []
        t = -offset
        while t < frames:
            a, b = max(t, 0), min(t + period, frames)
            if b > a:
                fa, fb = (a - t) / period, (b - t) / period
                sa, sb = size0 + (size1 - size0) * fa, size0 + (size1 - size0) * fb
                size += [(a, (sa, sa)), (b, (sb, sb))]
                opa += [(a, 55 * (1 - fa)), (b, 55 * (1 - fb))]
            t += period
        return group([ellipse(keys(size, linear=True)), stroke(color, width, keys(opa, linear=True))])
    return [ring(0), ring(period / 2)]


def logo_bars(scale, frames, level=None, color=WHITE):
    """The five bars of the Dubon mark."""
    heights = (30, 54, 78, 54, 30)
    items = []
    for i, h in enumerate(heights):
        fr = [(t, (100, 62 + 38 * (level(t) if level else 0.5 + 0.5 * math.sin(TAU * t / frames * 2 + i * 1.1))))
              for t in range(0, frames + 1, 5)]
        items.append(group([rect(9 * scale, h * scale, 4.5 * scale), fill(color)], p=((i - 2) * 18 * scale, 0), s=keys(fr)))
    return items


# ---------------------------------------------------------------- animations

def hero_flow():
    """Your voice goes in, Dubon converts it, another voice arrives on the call about a second later."""
    W, H, F = 1280, 320, 120
    y = H / 2
    delay = 30                                                   # the honest part: output trails input by ~1 s
    mic_arc = arc(0, -10, 30, 0, 180)
    mic = [
        group([rect(34, 60, 17, p=(0, -16)), fill(AMBER)]),
        group([path(*mic_arc), stroke(AMBER, 5)]),
        group([path([(0, 20), (0, 40)]), stroke(AMBER, 5)]),
        group([path([(-16, 40), (16, 40)]), stroke(AMBER, 5)]),
    ]
    out_level = lambda t: speech(t - delay)
    tile = [
        group([rect(176, 124, 20), stroke(PINK, 4, keys([(t, 15 + 85 * out_level(t)) for t in range(0, F + 1, 5)]))]),
        group([rect(176, 124, 20), fill(WHITE, 6)]),
        group([ellipse(40, p=(0, -14)), fill(WHITE, 85)]),
        group([rect(66, 28, 14, p=(0, 30)), fill(WHITE, 85)]),
    ]
    # first shape in a layer is drawn on top: bars, then the disc, then the rings behind it
    orb = logo_bars(1.0, F, level=lambda t: speech(t - delay / 2)) + [group([ellipse(132), fill(ORANGE)])] + rings(150, 270, F, ORANGE)
    return animation("hero-flow", W, H, F, [
        layer("call tile", tile, F, p=(1130, y)),
        layer("voice out", bars(8, 30, 12, 120, PINK, F, out_level, seed=3.3), F, p=(905, y)),
        layer("dots out", travelling_dots(-36, 36, F, WHITE), F, p=(758, y), o=70),
        layer("orb", orb, F, p=(640, y)),
        layer("dots in", travelling_dots(-36, 36, F, WHITE), F, p=(522, y), o=70),
        layer("voice in", bars(8, 30, 12, 120, AMBER, F, speech, seed=0.4), F, p=(375, y)),
        layer("microphone", mic, F, p=(150, y)),
    ])


def logo():
    F = 60
    return animation("logo", 128, 128, F, [
        layer("bars", logo_bars(0.82, F), F, p=(64, 64)),
        layer("disc", [group([ellipse(120), fill(ORANGE)])], F, p=(64, 64)),
    ])


def icon_any_app():
    """A call window with a live voice in it."""
    F = 90
    level = lambda t: 0.25 + 0.75 * speech(t, 45)
    return animation("icon-any-app", 120, 120, F, [
        layer("voice", bars(5, 11, 6, 34, PINK, F, level, step=3, seed=1.0), F, p=(60, 68)),
        layer("dots", [group([ellipse(5, p=(x, 0)), fill(WHITE, 60)]) for x in (-30, -21, -12)], F, p=(60, 34)),
        layer("window", [group([rect(92, 76, 14), stroke(WHITE, 4)])], F, p=(60, 60)),
    ])


def icon_menu_bar():
    """A menu bar item with its dropdown; the selection moves between voices."""
    F = 120
    rows = (56, 72, 88)
    sel = keys([(0, (0, rows[0])), (25, (0, rows[0])), (40, (0, rows[1])), (65, (0, rows[1])),
                (80, (0, rows[2])), (105, (0, rows[2])), (120, (0, rows[0]))])
    return animation("icon-menu-bar", 120, 120, F, [
        layer("selection", [group([ellipse(8), fill(ORANGE)], p=sel)], F, p=(44, 0)),
        layer("rows", [group([rect(34, 5, 2.5, p=(72, y)), fill(WHITE, 55)]) for y in rows], F),
        layer("dropdown", [group([rect(70, 62, 11), stroke(WHITE, 3.5)])], F, p=(64, 72)),
        layer("item", [group([ellipse(keys([(0, (10, 10)), (30, (14, 14)), (60, (10, 10)), (90, (14, 14)), (120, (10, 10))])),
                              fill(ORANGE)])], F, p=(88, 22)),
        layer("bar", [group([rect(100, 20, 10), fill(WHITE, 16)])], F, p=(60, 22)),
    ])


def icon_monitor():
    """Headphones with your converted voice in them."""
    F = 90
    band = arc(60, 62, 32, 180, 360)
    level = lambda t: 0.2 + 0.8 * speech(t, 45)
    return animation("icon-monitor", 120, 120, F, [
        layer("voice", bars(3, 11, 6, 30, PINK, F, level, step=3, seed=2.2), F, p=(60, 76)),
        layer("cups", [group([rect(15, 30, 7, p=(x, 78)), fill(WHITE)]) for x in (28, 92)], F),
        layer("band", [group([path(*band), stroke(WHITE, 5)])], F),
    ])


def icon_watchdog():
    """A pulse line that keeps drawing itself."""
    F = 90
    beat = [(12, 60), (40, 60), (50, 36), (62, 86), (72, 50), (80, 60), (108, 60)]
    return animation("icon-watchdog", 120, 120, F, [
        layer("pulse", [group([path(beat), stroke(ORANGE, 5),
                               trim(s=keys([(0, 0), (55, 0), (85, 100), (90, 100)]), e=keys([(0, 0), (45, 100), (90, 100)]))])], F),
        layer("ring", [group([ellipse(104), stroke(WHITE, 3, 20)])], F, p=(60, 60)),
    ])


def card_menu():
    """Pick a voice from the menu: the selection moves and the voice changes colour and shape."""
    W, H, F = 640, 320, 180
    rows = (104, 144, 184, 224, 264)
    widths = (120, 92, 140, 104, 116)
    stops = [(0, 0), (40, 0), (55, 2), (100, 2), (115, 4), (160, 4), (175, 0), (180, 0)]
    sel = keys([(t, (0, rows[r])) for t, r in stops])
    palette = {0: AMBER, 2: PINK, 4: VIOLET}
    colour = {"a": 1, "k": [dict({"t": t, "s": list(palette[r]) + [1]},
                                 **({"i": {"x": [0.4], "y": [1]}, "o": {"x": [0.6], "y": [0]}} if n < len(stops) - 1 else {}))
                            for n, (t, r) in enumerate(stops)]}
    voice = []
    for i in range(9):
        fr = [(t, (100, 14 + 86 * (0.3 + 0.7 * speech(t, 45)) * (0.35 + 0.65 * abs(math.sin(TAU * (2 + i % 4) * t / F + i * 1.3)))))
              for t in range(0, F + 1, 4)]
        voice.append(group([rect(12, 130, 6), fill(colour)], p=((i - 4) * 26, 0), s=keys(fr)))
    menu_items = [group([ellipse(12, p=(x, 0)), fill(WHITE, 30)]) for x in (-150, -118, -86)]
    return animation("card-menu", W, H, F, [
        layer("check", [group([ellipse(8), fill(WHITE)], p=sel)], F, p=(356, 0)),
        layer("labels", [group([rect(w, 8, 4, p=(380 + w / 2, y)), fill(WHITE, 50)]) for w, y in zip(widths, rows)], F),
        layer("selection", [group([rect(232, 32, 9), fill(ORANGE, 32)], p=sel)], F, p=(455, 0)),
        layer("dropdown", [group([rect(256, 232, 16), fill(BLACK, 40)]), group([rect(256, 232, 16), stroke(WHITE, 2, 18)])], F, p=(455, 184)),
        layer("menu item", [group([ellipse(22), fill(ORANGE)])] + rings(22, 52, F, ORANGE, period=60, width=2), F, p=(562, 36)),
        layer("other items", menu_items, F, p=(600, 36)),
        layer("menu bar", [group([rect(600, 36, 11), fill(WHITE, 8)])], F, p=(320, 36)),
        layer("voice", voice, F, p=(170, 184)),
    ])


def card_tail():
    """Top: a model's raw output stops dead. Bottom: with Dubon the phrase decays naturally."""
    W, H, F = 640, 320, 150
    n, x0, dx = 24, 62, 22.5
    spoken = 14                                                  # bars that carry the phrase itself
    def shape(i):
        return 0.45 + 0.55 * abs(math.sin(i * 1.9 + 0.6)) * (0.6 + 0.4 * math.sin(i * 0.7))
    def row(y, tail, color):
        items = []
        for i in range(n):
            if i < spoken:
                h, c = 86 * shape(i), WHITE
            else:
                h, c = tail(i - spoken), color
            t_on = 8 + i * 4.2                                   # the playhead reaches this bar
            opa = keys([(0, 22), (t_on, 22), (t_on + 5, 100), (132, 100), (146, 22), (150, 22)])
            items.append(group([rect(9, max(h, 6), 4.5), fill(c, opa)], p=(x0 + i * dx, y)))
        return items
    cut = lambda k: 6                                            # silence straight away
    decay = lambda k: 86 * shape(spoken - 1) * math.exp(-k * 0.42)
    head = keys([(0, (x0 - 12, 0)), (8, (x0 - 12, 0)), (8 + n * 4.2, (x0 + n * dx, 0)), (150, (x0 + n * dx, 0))], linear=True)
    return animation("card-tail", W, H, F, [
        layer("playhead", [group([rect(2, 250, 1), fill(WHITE, keys([(0, 0), (8, 60), (110, 60), (125, 0), (150, 0)]))], p=head)], F, p=(0, 160)),
        layer("with dubon", row(232, decay, ORANGE), F),
        layer("raw output", row(96, cut, WHITE), F),
    ])


def main():
    os.makedirs(OUT, exist_ok=True)
    for build in (hero_flow, logo, icon_any_app, icon_menu_bar, icon_monitor, icon_watchdog, card_menu, card_tail):
        anim = build()
        with open(os.path.join(OUT, anim["nm"] + ".json"), "w") as f:
            json.dump(anim, f, separators=(",", ":"))
        print("%-18s %4dx%-4d %3d frames  %5.1f kB" % (anim["nm"], anim["w"], anim["h"], anim["op"],
                                                      os.path.getsize(os.path.join(OUT, anim["nm"] + ".json")) / 1000))


if __name__ == "__main__":
    main()
