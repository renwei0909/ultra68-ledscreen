#!/usr/bin/env python3
"""Ultra68 LED dot-matrix screen designer.

Renders designs for the Dareu Ultra68 335-LED screen module into:
  * <name>.gif          native-resolution GIF (1 px = 1 LED) for importing into UniHub
  * <name>_preview.gif  enlarged "real LED" look preview (round dots, dark background)
  * <name>_preview.png  contact sheet of the first frames
  * <name>.json         frames as hex colour arrays (for any other tooling)

Sub-commands: text, art, image, effect, info. Run with -h for details.
Requires Pillow.
"""
import argparse
import colorsys
import json
import math
import os
import random
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(os.path.dirname(HERE), "screen.json")

# ---------------------------------------------------------------- config

def load_config():
    cfg = {"width": 67, "height": 5, "fps": 10, "off_color": "#1a1a1a"}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    return cfg

# ---------------------------------------------------------------- font (3x5)

_F = {
    "A": "010 101 111 101 101", "B": "110 101 110 101 110", "C": "011 100 100 100 011",
    "D": "110 101 101 101 110", "E": "111 100 110 100 111", "F": "111 100 110 100 100",
    "G": "011 100 101 101 011", "H": "101 101 111 101 101", "I": "111 010 010 010 111",
    "J": "001 001 001 101 010", "K": "101 101 110 101 101", "L": "100 100 100 100 111",
    "M": "10001 11011 10101 10001 10001", "N": "1001 1101 1011 1001 1001",
    "O": "010 101 101 101 010", "P": "110 101 110 100 100", "Q": "010 101 101 110 011",
    "R": "110 101 110 101 101", "S": "011 100 010 001 110", "T": "111 010 010 010 010",
    "U": "101 101 101 101 111", "V": "101 101 101 101 010",
    "W": "10001 10001 10101 11011 10001", "X": "101 101 010 101 101",
    "Y": "101 101 010 010 010", "Z": "111 001 010 100 111",
    "0": "111 101 101 101 111", "1": "010 110 010 010 111", "2": "110 001 010 100 111",
    "3": "110 001 010 001 110", "4": "101 101 111 001 001", "5": "111 100 110 001 110",
    "6": "011 100 111 101 111", "7": "111 001 010 010 010", "8": "111 101 111 101 111",
    "9": "111 101 111 001 110",
    " ": "00 00 00 00 00", "!": "1 1 1 0 1", ".": "0 0 0 0 1", ",": "00 00 00 01 10",
    ":": "0 1 0 1 0", ";": "00 01 00 01 10", "'": "1 1 0 0 0", '"': "101 101 000 000 000",
    "-": "000 000 111 000 000", "+": "000 010 111 010 000", "=": "000 111 000 111 000",
    "_": "000 000 000 000 111", "?": "110 001 010 000 010", "/": "001 001 010 100 100",
    "\\": "100 100 010 001 001", "%": "101 001 010 100 101", "#": "101 111 101 111 101",
    "(": "01 10 10 10 01", ")": "10 01 01 01 10", "[": "11 10 10 10 11", "]": "11 01 01 01 11",
    "<": "001 010 100 010 001", ">": "100 010 001 010 100", "*": "000 101 010 101 000",
    "&": "010 101 010 101 011", "@": "111 101 111 100 011", "$": "011 110 010 011 110",
    "^": "010 101 000 000 000", "~": "000 011 110 000 000", "|": "1 1 1 1 1",
    "♥": "01010 11111 11111 01110 00100", "★": "00100 11111 01110 01010 10001",
    "♪": "0110 0101 0100 1100 1100", "→": "0010 0001 1111 0001 0010",
    "←": "0100 1000 1111 1000 0100", "↑": "010 111 010 010 010", "↓": "010 010 010 111 010",
    "☺": "01110 10101 11111 10001 01110", "°": "11 11 00 00 00",
}
FONT = {k: [[c == "1" for c in row] for row in v.split()] for k, v in _F.items()}


def text_bitmap(text, spacing=1):
    """Return 5-row list of bool lists for text."""
    rows = [[] for _ in range(5)]
    missing = set()
    for i, ch in enumerate(text):
        g = FONT.get(ch) or FONT.get(ch.upper())
        if g is None:
            missing.add(ch)
            g = FONT["?"]
        for r in range(5):
            rows[r].extend(g[r])
            if i < len(text) - 1:
                rows[r].extend([False] * spacing)
    if missing:
        print(f"[warn] no glyph for {''.join(sorted(missing))!r}; drawn as '?' "
              "(the 5-row screen cannot show CJK characters legibly)", file=sys.stderr)
    return rows

# ---------------------------------------------------------------- colour helpers

def hex2rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb2hex(c):
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, v))) for v in c)


def hsv(h, s=1.0, v=1.0):
    return tuple(int(x * 255) for x in colorsys.hsv_to_rgb(h % 1.0, s, v))


def colour_fn(mode, colors, width, t=0, nframes=1):
    """Return f(x, y) -> rgb for text/art pixels that are 'on'."""
    if mode == "rainbow":
        return lambda x, y: hsv(x / max(width, 1) + t / max(nframes, 1))
    if mode == "gradient":
        a, b = hex2rgb(colors[0]), hex2rgb(colors[-1])
        return lambda x, y: tuple(int(a[i] + (b[i] - a[i]) * x / max(width - 1, 1)) for i in range(3))
    if mode == "cycle":
        return lambda x, y: hsv(t / max(nframes, 1))
    c = hex2rgb(colors[0])
    return lambda x, y: c

# ---------------------------------------------------------------- frames

class Screen:
    def __init__(self, w, h):
        self.w, self.h = w, h

    def blank(self):
        return [[None] * self.w for _ in range(self.h)]


def blit(frame, bmp, ox, oy, colf, W, H):
    for r, row in enumerate(bmp):
        y = oy + r
        if not 0 <= y < H:
            continue
        for c, on in enumerate(row):
            x = ox + c
            if on and 0 <= x < W:
                frame[y][x] = colf(x, y)

# ---------------------------------------------------------------- output

def save_webp(native, path, durations, scale=12):
    """Animated WebP like UniHub's own share export: 67x5 scaled 12x (804x60), lossless,
    one LED = one solid 12x12 block. Imports back into UniHub and plays in chat apps."""
    try:
        big = [im.resize((im.width * scale, im.height * scale), Image.NEAREST) for im in native]
        big[0].save(path, save_all=True, append_images=big[1:], duration=list(durations),
                    loop=0, lossless=True, quality=100, method=4)
    except (OSError, ValueError, KeyError) as e:
        print(f"note: WebP not written ({e}); install a Pillow build with WebP support", file=sys.stderr)


def write_outputs(frames, W, H, out, fps, off_color, scale=12, durations=None):
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    base = os.path.splitext(out)[0]
    dur = durations or [int(1000 / fps)] * len(frames)
    off = hex2rgb(off_color)

    native = []
    for f in frames:
        im = Image.new("RGB", (W, H), (0, 0, 0))
        px = im.load()
        for y in range(H):
            for x in range(W):
                if f[y][x] is not None:
                    px[x, y] = f[y][x]
        native.append(im)
    save_gif(native, base + ".gif", dur)
    save_webp(native, base + ".webp", dur)

    pad = scale
    pw, ph = W * scale + pad * 2, H * scale + pad * 2
    prev = []
    for f in frames:
        im = Image.new("RGB", (pw, ph), (8, 8, 10))
        d = ImageDraw.Draw(im)
        r = scale * 0.38
        for y in range(H):
            for x in range(W):
                cx, cy = pad + x * scale + scale / 2, pad + y * scale + scale / 2
                c = f[y][x]
                if c is not None:
                    glow = tuple(int(v * 0.35) for v in c)
                    d.ellipse([cx - r * 1.5, cy - r * 1.5, cx + r * 1.5, cy + r * 1.5], fill=glow)
                d.ellipse([cx - r, cy - r, cx + r, cy + r],
                          fill=tuple(max(c[i], off[i]) for i in range(3)) if c is not None else off)
        prev.append(im)
    save_gif(prev, base + "_preview.gif", dur)

    n = min(len(prev), 8)
    sheet = Image.new("RGB", (pw, ph * n + 4 * (n - 1)), (40, 40, 40))
    idxs = [round(i * (len(prev) - 1) / max(n - 1, 1)) for i in range(n)]
    for i, k in enumerate(idxs):
        sheet.paste(prev[k], (0, i * (ph + 4)))
    sheet.save(base + "_preview.png")

    with open(base + ".json", "w", encoding="utf-8") as fh:
        json.dump({"width": W, "height": H, "fps": fps, "durations_ms": dur,
                   "frames": [[[rgb2hex(c) if c else None for c in row] for row in f] for f in frames]},
                  fh)
    # UniHub animation JSON (import via 灯屏创作 → 导入分享动画 → 其他文件)
    t, kfs = 0, []
    for f, d in zip(frames, dur):
        kfs.append({"time": t, "transition": "hold",
                    "leds": [{"row": y + 1, "col": x + 1, "color": rgb2hex(f[y][x])}
                             for y in range(H) for x in range(W) if f[y][x] is not None]})
        t += d
    with open(base + ".unihub.json", "w", encoding="utf-8") as fh:
        json.dump({"kind": "gmkb-dot-matrix-animation", "version": 1,
                   "name": os.path.basename(base), "duration": t, "cols": W, "rows": H,
                   "keyframes": kfs}, fh, ensure_ascii=False)
    lit = max(sum(c is not None for row in f for c in row) for f in frames)
    print(json.dumps({"frames": len(frames), "size": f"{W}x{H}", "max_lit_leds": lit,
                      "gif": base + ".gif", "preview_gif": base + "_preview.gif",
                      "preview_png": base + "_preview.png", "json": base + ".json",
                      "unihub_json": base + ".unihub.json"},
                     ensure_ascii=False, indent=2))


def save_gif(images, path, durations):
    if len(images) == 1:
        images[0].save(path)
        return
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations,
                   loop=0, disposal=2, optimize=False)

# ---------------------------------------------------------------- commands

def cmd_text(a, W, H):
    bmp = text_bitmap(a.text, a.spacing)
    tw = len(bmp[0]) if bmp[0] else 0
    oy = (H - 5) // 2 + a.yoffset
    frames = []
    mode = a.mode
    if mode == "auto":
        mode = "scroll" if tw > W else "static"
    if mode == "scroll":
        start, end = W, -tw
        if a.direction == "right":
            start, end = -tw, W
        step = -a.speed if a.direction == "left" else a.speed
        positions = list(range(start, end + step, step))
        n = len(positions)
        for i, ox in enumerate(positions):
            f = Screen(W, H).blank()
            blit(f, bmp, ox, oy, colour_fn(a.color_mode, a.colors, W, i, n), W, H)
            frames.append(f)
    else:
        ox = {"left": 0, "center": (W - tw) // 2, "right": W - tw}[a.align]
        n = a.frames if (a.color_mode in ("rainbow", "cycle") or mode == "blink") else 1
        for i in range(n):
            f = Screen(W, H).blank()
            if not (mode == "blink" and i % 2):
                blit(f, bmp, ox, oy, colour_fn(a.color_mode, a.colors, W, i, n), W, H)
            frames.append(f)
        if tw > W:
            print(f"[warn] text is {tw}px wide but screen is {W}px; use --mode scroll", file=sys.stderr)
    return frames


def parse_art(path):
    """ASCII art file. Header lines: 'palette: X=#hex Y=#hex', 'fps: N'.
    Frames are separated by lines starting with '---' (optionally '--- 300' =
    the next frame lasts 300 ms). '.' or space = LED off. Lines starting ';' are comments."""
    pal = {"#": "#ffffff", "W": "#ffffff", "R": "#ff2020", "G": "#20ff40", "B": "#2060ff",
           "Y": "#ffd000", "C": "#00e5ff", "M": "#ff30d0", "O": "#ff8000", "P": "#9040ff",
           "K": "#ff7090"}
    frames, durs, cur, fps, pending = [], [], [], None, None

    def flush():
        nonlocal cur, pending
        if cur:
            frames.append(cur)
            durs.append(pending)
        cur, pending = [], None

    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            s = line.rstrip()
            low = s.lower()
            if low.startswith("palette:"):
                for tok in s.split(":", 1)[1].split():
                    k, v = tok.split("=")
                    pal[k] = v
            elif low.startswith("fps:"):
                fps = int(s.split(":")[1])
            elif s.startswith(";"):
                continue
            elif s.startswith("---"):
                flush()
                rest = s.strip("- ")
                pending = int(rest) if rest.isdigit() else None
            elif s or cur:
                cur.append(s)
    flush()
    return frames, pal, fps, durs


def cmd_art(a, W, H):
    raw, pal, fps, durs = parse_art(a.file)
    pal = {k: hex2rgb(v) for k, v in pal.items()}
    if fps:
        a.fps = fps
    frames = []
    for art in raw:
        while art and not art[-1].strip():
            art = art[:-1]
        f = Screen(W, H).blank()
        oy = (H - len(art)) // 2 if a.vcenter else 0
        aw = max((len(r) for r in art), default=0)
        ox = (W - aw) // 2 if a.hcenter else 0
        if len(art) > H or aw > W:
            print(f"[warn] art frame {len(frames)} is {aw}x{len(art)}, screen is {W}x{H}; cropped", file=sys.stderr)
        for r, row in enumerate(art):
            for c, ch in enumerate(row):
                x, y = ox + c, oy + r
                if ch not in ". " and 0 <= x < W and 0 <= y < H:
                    if ch not in pal:
                        print(f"[warn] unknown palette char {ch!r}, using white", file=sys.stderr)
                    f[y][x] = pal.get(ch, (255, 255, 255))
        frames.append(f)
    base = int(1000 / a.fps)
    return frames, [d or base for d in durs]


def cmd_image(a, W, H):
    src = Image.open(a.file)
    frames, durs = [], []
    try:
        n = getattr(src, "n_frames", 1)
    except Exception:
        n = 1
    for i in range(min(n, a.max_frames)):
        src.seek(i)
        durs.append(src.info.get("duration", int(1000 / a.fps)) or int(1000 / a.fps))
        im = src.convert("RGBA")
        if a.fit == "stretch":
            im = im.resize((W, H), Image.LANCZOS)
            canvas = im
        else:
            r = (min if a.fit == "contain" else max)(W / im.width, H / im.height)
            nw, nh = max(1, round(im.width * r)), max(1, round(im.height * r))
            im = im.resize((nw, nh), Image.LANCZOS)
            canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            canvas.paste(im, ((W - nw) // 2, (H - nh) // 2))
        px = canvas.load()
        f = Screen(W, H).blank()
        for y in range(H):
            for x in range(W):
                r_, g_, b_, al = px[x, y]
                lum = (0.299 * r_ + 0.587 * g_ + 0.114 * b_) * al / 255
                if a.invert:
                    lum = 255 - lum
                if lum < a.threshold:
                    continue
                f[y][x] = hex2rgb(a.mono) if a.mono else (r_, g_, b_)
        frames.append(f)
    return frames, durs


def cmd_effect(a, W, H):
    rnd = random.Random(a.seed)
    N = a.frames
    frames = []
    col = lambda x, i: (hsv(x / W + i / N) if a.color_mode == "rainbow" else hex2rgb(a.colors[0]))
    if a.name == "spectrum":
        levels = [rnd.randint(0, H) for _ in range(W)]
        for i in range(N):
            f = Screen(W, H).blank()
            for x in range(W):
                tgt = int((math.sin(x * 0.35 + i * 0.6) * 0.5 + 0.5) * H * rnd.uniform(0.5, 1.2))
                levels[x] = max(0, min(H, (levels[x] + tgt) // 2 + rnd.randint(-1, 1)))
                for y in range(H - levels[x], H):
                    f[y][x] = hsv(0.33 - 0.33 * (H - y) / H) if a.color_mode == "solid-auto" else col(x, i)
            frames.append(f)
    elif a.name == "rain":
        drops = [[rnd.randrange(W), rnd.uniform(-H, H), rnd.uniform(0.3, 0.8)] for _ in range(W // 3)]
        for i in range(N):
            f = Screen(W, H).blank()
            for d in drops:
                d[1] += d[2]
                if d[1] > H + 2:
                    d[0], d[1] = rnd.randrange(W), -2
                for t in range(3):
                    y = int(d[1]) - t
                    if 0 <= y < H:
                        c = col(d[0], i)
                        f[y][d[0]] = tuple(int(v * (1 - t * 0.35)) for v in c)
            frames.append(f)
    elif a.name == "sparkle":
        for i in range(N):
            f = Screen(W, H).blank()
            for _ in range(W * H // 12):
                x, y = rnd.randrange(W), rnd.randrange(H)
                f[y][x] = col(x, i) if a.color_mode != "random" else hsv(rnd.random())
            frames.append(f)
    elif a.name == "wave":
        for i in range(N):
            f = Screen(W, H).blank()
            for x in range(W):
                y = round((math.sin(2 * math.pi * (x / a.period - i / N)) * 0.5 + 0.5) * (H - 1))
                f[y][x] = col(x, i)
            frames.append(f)
    elif a.name == "progress":
        for i in range(N):
            f = Screen(W, H).blank()
            fill = round(W * (i + 1) / N)
            for x in range(fill):
                for y in range(1, H - 1) if H > 2 else range(H):
                    f[y][x] = col(x, i)
            frames.append(f)
    elif a.name == "heartbeat":
        heart = text_bitmap("\u2665")
        red = hex2rgb(a.colors[0])
        line_w = W - 7
        for i in range(N):
            f = Screen(W, H).blank()
            ex = int(i / N * line_w)
            mid = H // 2
            for x in range(line_w):
                dy = {0: -2, 1: 2, -1: 1, 2: -1}.get(x - ex, 0)
                f[max(0, min(H - 1, mid - dy))][x] = red
            if i % (N // 2 or 1) < max(1, N // 8):
                blit(f, heart, W - 5, (H - 5) // 2, lambda x, y: red, W, H)
            frames.append(f)
    elif a.name == "breath":
        for i in range(N):
            v = 0.15 + 0.85 * (math.sin(2 * math.pi * i / N) * 0.5 + 0.5)
            f = Screen(W, H).blank()
            for y in range(H):
                for x in range(W):
                    c = col(x, i)
                    f[y][x] = tuple(int(c_ * v) for c_ in c)
            frames.append(f)
    else:
        sys.exit(f"unknown effect {a.name}")
    return frames


def cmd_sheet(a):
    """LED-style contact sheet of chosen moments, labelled with their time in ms."""
    with open(a.file, encoding="utf-8") as fh:
        j = json.load(fh)
    W, H, fr, du = j["width"], j["height"], j["frames"], j["durations_ms"]
    starts, acc = [], 0
    for d in du:
        starts.append(acc)
        acc += d
    if a.at:
        times = [int(x) for x in a.at.split(",")]
    else:
        step = a.every or max(1, acc // 12)
        times = list(range(0, acc, step))
    sc, pad, lab = a.scale, a.scale, 60
    pw, ph = W * sc + pad * 2, H * sc + pad * 2
    sheet = Image.new("RGB", (pw + lab, ph * len(times)), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    off = hex2rgb("#1a1a1a")
    for k, tm in enumerate(times):
        idx = max(i for i, s0 in enumerate(starts) if s0 <= max(0, min(tm, acc - 1)))
        f, y0 = fr[idx], k * ph
        d.text((4, y0 + ph // 2 - 6), f"{tm}ms", fill=(255, 220, 0))
        for y in range(H):
            for x in range(W):
                c = tuple(max(v, off[i]) for i, v in enumerate(hex2rgb(f[y][x]))) if f[y][x] else off
                cx, cy = lab + pad + x * sc + sc / 2, y0 + pad + y * sc + sc / 2
                r = sc * 0.38
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    out = a.out if a.out != "ultra68_design.gif" else os.path.splitext(a.file)[0] + "_sheet.png"
    sheet.save(out)
    print(json.dumps({"sheet": out, "times_ms": times, "total_ms": acc}))


def cmd_info(cfg):
    print(json.dumps({"config_file": CONFIG_PATH, **cfg,
                      "glyphs": "".join(sorted(FONT))}, ensure_ascii=False, indent=2))

# ---------------------------------------------------------------- cli

def main():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    cfg = load_config()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--width", type=int, default=cfg["width"])
    p.add_argument("--height", type=int, default=cfg["height"])
    p.add_argument("--fps", type=int, default=cfg["fps"])
    p.add_argument("--scale", type=int, default=12, help="preview pixel size")
    p.add_argument("-o", "--out", default="ultra68_design.gif")
    p.add_argument("--write", action="store_true",
                   help="also write the result to the Ultra68 screen over USB (needs hidapi)")
    p.add_argument("--gain", help="with --write: per-channel gain r,g,b, e.g. 0.75,0.7,1")
    sub = p.add_subparsers(dest="cmd", required=True)

    def colour_args(sp):
        sp.add_argument("--color", dest="colors", action="append", default=None,
                        help="hex colour; repeat twice for gradient")
        sp.add_argument("--color-mode", default="solid",
                        choices=["solid", "rainbow", "gradient", "cycle", "random", "solid-auto"])

    t = sub.add_parser("text", help="static / scrolling / blinking text")
    t.add_argument("text")
    t.add_argument("--mode", default="auto", choices=["auto", "static", "scroll", "blink"])
    t.add_argument("--direction", default="left", choices=["left", "right"])
    t.add_argument("--speed", type=int, default=1, help="px per frame when scrolling")
    t.add_argument("--align", default="center", choices=["left", "center", "right"])
    t.add_argument("--spacing", type=int, default=1)
    t.add_argument("--yoffset", type=int, default=0)
    t.add_argument("--frames", type=int, default=30, help="frames for static rainbow/cycle/blink")
    colour_args(t)

    r = sub.add_parser("art", help="pixel art / frame animation from an ASCII file")
    r.add_argument("file")
    r.add_argument("--hcenter", action="store_true")
    r.add_argument("--vcenter", action="store_true")

    im = sub.add_parser("image", help="convert PNG/JPG/GIF to the screen resolution")
    im.add_argument("file")
    im.add_argument("--fit", default="contain", choices=["contain", "cover", "stretch"])
    im.add_argument("--threshold", type=int, default=40, help="0-255 luminance cut-off")
    im.add_argument("--mono", help="draw all lit pixels in this hex colour")
    im.add_argument("--invert", action="store_true")
    im.add_argument("--max-frames", type=int, default=120)

    e = sub.add_parser("effect", help="procedural animations")
    e.add_argument("name", choices=["spectrum", "rain", "sparkle", "wave", "progress", "heartbeat", "breath"])
    e.add_argument("--frames", type=int, default=40)
    e.add_argument("--period", type=float, default=16)
    e.add_argument("--seed", type=int, default=1)
    colour_args(e)

    sh = sub.add_parser("sheet", help="contact sheet of an existing frames .json at chosen times")
    sh.add_argument("file", help="the X.json written next to a generated GIF")
    sh.add_argument("--at", help="comma separated times in ms, e.g. 4800,5000,7400")
    sh.add_argument("--every", type=int, help="sample every N ms instead")
    sc = sub.add_parser("scene", help="render a declarative scene JSON (layers, sprites, guns, bursts, text)")
    sc.add_argument("file")
    sub.add_parser("info", help="show screen config and available glyphs")

    a = p.parse_args()
    if a.cmd == "info":
        return cmd_info(cfg)
    if a.cmd == "sheet":
        return cmd_sheet(a)
    if hasattr(a, "colors") and not a.colors:
        a.colors = ["#ff3030"] if a.cmd == "effect" and a.name == "heartbeat" else ["#00e5ff"]
    W, H = a.width, a.height
    durs = None
    if a.cmd == "text":
        frames = cmd_text(a, W, H)
    elif a.cmd == "art":
        frames, durs = cmd_art(a, W, H)
    elif a.cmd == "image":
        frames, durs = cmd_image(a, W, H)
    elif a.cmd == "scene":
        sys.path.insert(0, HERE)
        import scene as scene_mod
        frames, durs = scene_mod.cmd_scene(a, W, H)
    else:
        frames = cmd_effect(a, W, H)
    write_outputs(frames, W, H, a.out, a.fps, cfg["off_color"], a.scale, durs)
    if a.write:
        if (W, H) != (67, 5):
            sys.exit("--write needs a 67x5 design")
        sys.path.insert(0, HERE)
        import ultra68_write as uw
        src = os.path.splitext(a.out)[0] + ".json"
        fr, ms = uw.load_frames(src)
        pk = uw.encode(uw.apply_gain(fr, a.gain), ms)
        uw.send(pk)
        print(json.dumps({"written": True, "frames": len(fr), "frame_ms": ms, "packets": len(pk)}))


if __name__ == "__main__":
    main()
