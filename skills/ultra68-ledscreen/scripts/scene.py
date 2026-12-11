#!/usr/bin/env python3
"""Declarative scene renderer for the Ultra68 LED screen.

A scene is one JSON file: global settings, reusable sprite art, and an ordered list of
layers (drawn bottom to top). All times are absolute scene milliseconds, positions are
pixels (x 0..66 left->right, y 0..4 top->bottom, sprites are placed by their top-left).
Interactions (auto-aim guns, hits, hp, explosions, screen flashes) are simulated here,
so the author never has to compute per-frame positions. See SKILL.md for the format.
"""
import argparse
import json
import math
import random
import sys

import ledscreen as ls

DEFAULT_PAL = {"#": "#ffffff", "W": "#ffffff", "R": "#ff2020", "G": "#20ff40", "B": "#2060ff",
               "Y": "#ffd000", "C": "#00e5ff", "M": "#ff30d0", "O": "#ff8000", "P": "#9040ff",
               "K": "#ff7090"}

LAYER_KEYS = {
    "starfield": {"count", "speed", "color", "start", "end", "seed", "blend"},
    "sprite": {"id", "sprite", "color", "palette", "start", "end", "x", "y", "path", "ease", "wobble",
               "track", "hp", "die_at", "explosion", "death_flash", "blink", "blink_start", "blink_end",
               "blink_count", "collide", "follow", "flash_at", "flash_ms", "flip", "pose", "blend"},
    "gun": {"shooter", "muzzle", "targets", "start", "end", "every", "speed", "color", "trail",
            "damage", "style", "beam_ms", "blend"},
    "text": {"text", "start", "end", "x", "y", "path", "ease", "color", "colors", "color_mode",
             "reveal", "reveal_ms", "blink", "blink_start", "blink_end", "blink_count", "sparkle", "spacing",
             "blend"},
    "rect": {"x", "y", "w", "h", "color", "start", "end", "blend"},
    "scroll": {"pattern", "palette", "color", "y", "speed", "direction", "start", "end", "blend"},
    "burst": {"t", "x", "y", "at", "colors", "count", "speed", "life", "seed"},
    "flash": {"t", "duration", "color", "strength"},
    "effect": {"name", "start", "end", "color_mode", "colors", "period", "seed", "blend"},
}


class SceneError(ValueError):
    pass


def rgb(c, where):
    try:
        return ls.hex2rgb(c)
    except Exception:
        raise SceneError(f"{where}: bad colour {c!r} (use '#rrggbb')")


# ---------------------------------------------------------------- motion

def ease_fn(name):
    if name == "step":
        return lambda u: 0.0
    if name == "smooth":
        return lambda u: u * u * (3 - 2 * u)
    return lambda u: u


class Path:
    """Keyframes [{t, x, y}] in absolute ms; missing x/y carry over from the previous point."""

    def __init__(self, pts, ease, where, x0=0.0, y0=0.0):
        if not pts:
            raise SceneError(f"{where}: path is empty")
        lx, ly, self.pts = x0, y0, []
        for p in sorted(pts, key=lambda p: p.get("t", 0)):
            lx = float(p.get("x", lx))
            ly = float(p.get("y", ly))
            self.pts.append((float(p.get("t", 0)), lx, ly))
        self.ease = ease_fn(ease)

    def at(self, t):
        p = self.pts
        if t <= p[0][0]:
            return p[0][1], p[0][2]
        for (t0, x0, y0), (t1, x1, y1) in zip(p, p[1:]):
            if t < t1:
                u = self.ease((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
                return x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
        return p[-1][1], p[-1][2]


def static_or_path(L, where, default_ease="linear"):
    if "path" in L:
        return Path(L["path"], L.get("ease", default_ease), where, L.get("x", 0), L.get("y", 0))
    x, y = L.get("x", 0), L.get("y", 0)
    return Path([{"t": 0, "x": x if isinstance(x, (int, float)) else 0, "y": y}], "linear", where)

def blink_off(L, t, default_start):
    """True while a blinking layer is in its 'off' half. Blinks start 'on'."""
    bl = L.get("blink")
    if not bl:
        return False
    bs = L.get("blink_start", default_start)
    be = L.get("blink_end", bs + (2 * L["blink_count"] - 1) * bl if L.get("blink_count") else float("inf"))
    return bs <= t < be and int((t - bs) // bl) % 2 == 1

# ---------------------------------------------------------------- drawing helpers


class Canvas:
    def __init__(self):
        self.px = [[None] * ls_W() for _ in range(ls_H())]

    def put(self, x, y, c, blend="over", a=1.0):
        x, y = int(math.floor(x + 0.5)), int(math.floor(y + 0.5))
        if not (0 <= x < ls_W() and 0 <= y < ls_H()) or a <= 0:
            return
        if blend == "add":
            o = self.px[y][x] or (0, 0, 0)
            self.px[y][x] = tuple(min(255, int(o[i] + c[i] * a)) for i in range(3))
        elif a >= 1:
            self.px[y][x] = tuple(c)
        else:
            o = self.px[y][x] or (0, 0, 0)
            self.px[y][x] = tuple(int(o[i] * (1 - a) + c[i] * a) for i in range(3))


_DIM = [67, 5]


def ls_W():
    return _DIM[0]


def ls_H():
    return _DIM[1]

# ---------------------------------------------------------------- scene


def render(scene, W=67, H=5):
    _DIM[0], _DIM[1] = W, H
    fps = scene.get("fps", 20)
    dt = 1000.0 / fps
    dur = scene.get("duration")
    if not dur:
        raise SceneError("scene: 'duration' (ms) is required")
    n = int(math.ceil(dur / dt))
    rnd = random.Random(scene.get("seed", 1))
    bg = rgb(scene["background"], "background") if scene.get("background") else None

    # sprite library
    lib = {}
    for name, d in (scene.get("sprites") or {}).items():
        frames = d.get("frames") or ([d["art"]] if "art" in d else None)
        if not frames:
            raise SceneError(f"sprites.{name}: needs 'art' (list of strings) or 'frames'")
        pal = dict(DEFAULT_PAL)
        pal.update(d.get("palette", {}))
        fms = d.get("frame_ms", 200)
        if isinstance(fms, list):
            if len(fms) != len(frames):
                raise SceneError(f"sprites.{name}: frame_ms list has {len(fms)} entries for {len(frames)} frames")
        else:
            fms = [fms] * len(frames)
        w = max(len(r) for f in frames for r in f)
        frames = [[r.ljust(w, ".") for r in f] for f in frames]
        lib[name] = {"frames": frames, "frame_ms": fms, "cycle": sum(fms), "pal": pal,
                     "w": w, "h": max(len(f) for f in frames)}

    def frame_at(d, t):
        k = t % d["cycle"] if d["cycle"] > 0 else 0
        for fr, ms in zip(d["frames"], d["frame_ms"]):
            if k < ms:
                return fr
            k -= ms
        return d["frames"][-1]

    layers = scene.get("layers") or []
    sprites, guns, shots, particles, flashes, bursts = {}, [], [], [], [], []
    stars, effects = {}, {}

    for i, L in enumerate(layers):
        where = f"layers[{i}]"
        typ = L.get("type")
        if typ not in LAYER_KEYS:
            raise SceneError(f"{where}: unknown type {typ!r}; use one of {sorted(LAYER_KEYS)}")
        extra = set(L) - LAYER_KEYS[typ] - {"type"}
        if extra:
            print(f"[warn] {where} ({typ}): ignored keys {sorted(extra)}", file=sys.stderr)
        if typ == "sprite":
            if L.get("sprite") not in lib:
                raise SceneError(f"{where}: sprite {L.get('sprite')!r} not defined in 'sprites'")
            poses = sorted(L.get("pose") or [], key=lambda p: p.get("t", 0))
            for p in poses:
                if p.get("sprite") not in lib:
                    raise SceneError(f"{where}: pose sprite {p.get('sprite')!r} not defined in 'sprites'")
            sid = L.get("id") or f"sprite{i}"
            if sid in sprites:
                raise SceneError(f"{where}: duplicate id {sid!r}")
            d = lib[L["sprite"]]

            def layer_pal(dd, L=L, where=where):
                pp = dict(dd["pal"])
                pp.update(L.get("palette", {}))
                if "color" in L:
                    pp["#"] = L["color"]
                return {k: rgb(v, where) for k, v in pp.items()}
            pal = layer_pal(d)
            pose_pals = [layer_pal(lib[p["sprite"]]) for p in poses]
            path = static_or_path(L, where)
            sprites[sid] = {"L": L, "d": d, "d0": d, "pal0": pal, "poses": list(zip(poses, pose_pals)), "pose_t": L.get("start", 0), "pal": pal, "path": path, "where": where, "idx": i,
                            "hp": L.get("hp", 1), "alive": True, "hit_until": -1, "flash_from": 0, "flash_until": -1,
                            "start": L.get("start", 0), "end": L.get("end", float("inf")),
                            "x": path.at(0)[0], "y": path.at(0)[1], "ty": None}
            L["_id"] = sid
        elif typ == "gun":
            guns.append({"L": L, "last": -1e9, "where": where})
        elif typ == "burst":
            for p in (L.get("at") or [{"t": L.get("t", 0), "x": L.get("x", 0), "y": L.get("y", 0)}]):
                bursts.append({"t": p["t"], "x": p["x"], "y": p["y"],
                               "colors": [rgb(c, where) for c in L.get("colors", ["#ff8000", "#ffd000"])],
                               "count": L.get("count", 12), "speed": L.get("speed", 18),
                               "life": L.get("life", 450), "done": False})
        elif typ == "flash":
            flashes.append((L.get("t", 0), L.get("duration", 300), rgb(L.get("color", "#ffffff"), where),
                            L.get("strength", 0.8)))
        elif typ == "starfield":
            sr = random.Random(L.get("seed", i))
            lo, hi = L.get("speed", [3, 12])
            stars[i] = [[sr.uniform(0, W), sr.randrange(H), sr.uniform(lo, hi)] for _ in range(L.get("count", 12))]
        elif typ == "effect":
            s0, s1 = L.get("start", 0), L.get("end", dur)
            cnt = max(1, int(math.ceil((s1 - s0) / dt)))
            ns = argparse.Namespace(name=L["name"], frames=cnt, color_mode=L.get("color_mode", "rainbow"),
                                    colors=L.get("colors", ["#00e5ff"]), period=L.get("period", 16),
                                    seed=L.get("seed", 1))
            effects[i] = ls.cmd_effect(ns, W, H)
    for g in guns:
        if g["L"].get("shooter") not in sprites:
            raise SceneError(f"{g['where']}: shooter {g['L'].get('shooter')!r} is not a sprite id")
    hits_done = set()
    events = []
    beams = []
    for sid, s in sprites.items():
        co = s["L"].get("collide")
        if co is not None and not isinstance(co, dict):
            raise SceneError(f"{s['where']}: collide must be an object like {{\"with\": \"all\"}}")
        tr = s["L"].get("track")
        if tr and not isinstance(tr, dict):
            raise SceneError(f"{s['where']}: track must be an object like {{\"targets\": \"all\", \"speed\": 12}}")

    def visible(s, t):
        return s["alive"] and s["start"] <= t < s["end"]

    def targets_of(spec, exclude):
        if spec in (None, "all"):
            return [v for k, v in sprites.items() if k != exclude]
        ids = spec if isinstance(spec, list) else [spec]
        missing = [x for x in ids if x not in sprites]
        if missing:
            raise SceneError(f"unknown target id(s) {missing}")
        return [sprites[x] for x in ids]

    def centre(s):
        return s["x"] + (s["d"]["w"] - 1) / 2, s["y"] + (s["d"]["h"] - 1) / 2

    def boom(x, y, colors, count, speed, life):
        for k in range(count):
            a = 2 * math.pi * k / count + rnd.uniform(-0.35, 0.35)
            sp = speed * rnd.uniform(0.45, 1.0)
            particles.append([x, y, math.cos(a) * sp, math.sin(a) * sp * 0.55,
                              life * rnd.uniform(0.6, 1.0), life, rnd.choice(colors)])

    def kill(s, t):
        s["alive"] = False
        events.append((int(t), "destroyed", s["L"]["_id"]))
        ex = s["L"].get("explosion", {})
        cols = [rgb(c, s["where"]) for c in ex["colors"]] if "colors" in ex else \
            list({v for k, v in s["pal"].items() if any(k in row for row in s["d"]["frames"][0])}) + [(255, 220, 60)]
        cx, cy = centre(s)
        area = s["d"]["w"] * s["d"]["h"]
        boom(cx, cy, cols, ex.get("count", 6 + area), ex.get("speed", 14 + area), ex.get("life", 500))
        if s["L"].get("death_flash"):
            flashes.append((t, s["L"]["death_flash"], (255, 240, 220), 0.8))

    def hit(tg, dmg, t, x, y, col):
        tg["hp"] -= dmg
        tg["hit_until"] = t + 100
        events.append((int(t), "hit", tg["L"]["_id"]))
        boom(x, y, [col, (255, 255, 255)], 3, 10, 200)
        if tg["hp"] <= 0:
            kill(tg, t)

    for sid, s in sprites.items():
        fo = s["L"].get("follow")
        if fo is not None and (not isinstance(fo, dict) or fo.get("id") not in sprites):
            raise SceneError(f"{s['where']}: follow needs an existing sprite id, e.g. {{\"id\": \"claw\", \"dx\": 1, \"dy\": 1}}")
    order = sorted(sprites.values(), key=lambda s: 1 if s["L"].get("follow") else 0)

    frames = []
    for fi in range(n):
        t = fi * dt
        for s in sprites.values():
            s["d"], s["pal"], s["pose_t"] = s["d0"], s["pal0"], s["start"]
            for p, pp in s["poses"]:
                if t >= p.get("t", 0):
                    s["d"], s["pal"], s["pose_t"] = lib[p["sprite"]], pp, p.get("t", 0)
        sec = dt / 1000.0

        # 1. sprite motion (followers last, so they see their leader's new position)
        for s in order:
            L = s["L"]
            x, y = s["path"].at(t)
            fo = L.get("follow")
            if fo and fo.get("start", 0) <= t < fo.get("end", float("inf")):
                ld = sprites[fo["id"]]
                x, y = ld["x"] + fo.get("dx", 0), ld["y"] + fo.get("dy", 0)
                s["x"], s["y"] = x, y
                continue
            if L.get("track") and visible(s, t):
                tr = L["track"]
                tg = [o for o in targets_of(tr.get("targets", "all"), L["_id"]) if visible(o, t)
                      and o["x"] > x + 1 and o["x"] < W]
                if s["ty"] is None:
                    s["ty"] = y
                if tg:
                    goal = centre(min(tg, key=lambda o: o["x"]))[1] - (s["d"]["h"] - 1) / 2
                    step = tr.get("speed", 12) * sec
                    s["ty"] += max(-step, min(step, goal - s["ty"]))
                s["ty"] = max(0, min(H - s["d"]["h"], s["ty"]))
                y = s["ty"]
            wb = L.get("wobble")
            if wb:
                ph = 2 * math.pi * t / wb.get("period", 1000)
                x += wb.get("x", 0) * math.sin(ph)
                y += wb.get("y", 0) * math.sin(ph + math.pi / 2)
            s["x"], s["y"] = x, y

        # 1a. scripted white flashes
        for s in sprites.values():
            for ft in s["L"].get("flash_at", []):
                if t <= ft < t + dt:
                    s["flash_from"], s["flash_until"] = ft, ft + s["L"].get("flash_ms", 300)
                    events.append((int(ft), "flash", s["L"]["_id"]))

        # 1b. forced deaths keep the story on schedule
        for s in sprites.values():
            da = s["L"].get("die_at")
            if da is not None and s["alive"] and da < t + dt and s["start"] <= t:
                kill(s, t)

        # 1c. sprite-to-sprite collisions
        for s in sprites.values():
            co = s["L"].get("collide")
            if not co or not visible(s, t):
                continue
            bx, by = math.floor(s["x"] + 0.5), math.floor(s["y"] + 0.5)
            for o in targets_of(co.get("with", "all"), s["L"]["_id"]):
                key = (s["L"]["_id"], o["L"]["_id"])
                if key in hits_done or not visible(o, t):
                    continue
                ox, oy = math.floor(o["x"] + 0.5), math.floor(o["y"] + 0.5)
                if bx < ox + o["d"]["w"] and ox < bx + s["d"]["w"] and by < oy + o["d"]["h"] and oy < by + s["d"]["h"]:
                    hits_done.add(key)
                    events.append((int(t), "collide", f"{key[0]}->{key[1]}"))
                    for who, act in ((s, co.get("self", "flash")), (o, co.get("other", "die"))):
                        if act == "die":
                            kill(who, t)
                        elif act == "flash":
                            who["flash_from"], who["flash_until"] = t, t + co.get("flash_ms", 600)
                    if co.get("screen_flash"):
                        flashes.append((t, co["screen_flash"], rgb(co.get("flash_color", "#ff8040"), s["where"]), 0.5))

        # 2. scheduled bursts
        for b in bursts:
            if not b["done"] and b["t"] < t + dt:
                b["done"] = True
                boom(b["x"], b["y"], b["colors"], b["count"], b["speed"], b["life"])

        # 3. guns
        for g in guns:
            L = g["L"]
            sh = sprites[L["shooter"]]
            if not (L.get("start", 0) <= t < L.get("end", float("inf")) and visible(sh, t)):
                continue
            if t - g["last"] < L.get("every", 250):
                continue
            mx, my = L.get("muzzle", [sh["d"]["w"], (sh["d"]["h"] - 1) / 2])
            ox, oy = sh["x"] + mx, sh["y"] + my
            tg = [o for o in targets_of(L.get("targets", "all"), L["shooter"])
                  if visible(o, t) and ox < o["x"] < W - 1]
            if not tg:
                continue
            g["last"] = t
            tgt = min(tg, key=lambda o: o["x"])
            if L.get("style") == "beam":
                cx, cy = centre(tgt)
                c = rgb(L.get("color", "#ff2020"), g["where"])
                beams.append({"x0": ox, "y0": oy, "x1": cx, "y1": cy, "until": t + L.get("beam_ms", 120),
                              "c": c, "layer": g})
                hit(tgt, L.get("damage", 1), t, cx, cy, c)
                continue
            shots.append({"x": ox, "y": oy, "tgt": tgt, "v": L.get("speed", 45),
                          "c": rgb(L.get("color", "#ffdc28"), g["where"]), "trail": L.get("trail", 2),
                          "dmg": L.get("damage", 1), "hist": [], "dir": (1.0, 0.0), "layer": g})

        # 4. shots (homing, guaranteed hit while the target lives)
        for s in shots[:]:
            tg = s["tgt"]
            s["hist"] = ([(s["x"], s["y"])] + s["hist"])[: s["trail"]]
            step = s["v"] * sec
            if visible(tg, t):
                cx, cy = centre(tg)
                dx, dy = cx - s["x"], cy - s["y"]
                dist = math.hypot(dx, dy)
                if dist <= step + 0.5 or (tg["x"] - 0.5 <= s["x"] + step <= tg["x"] + tg["d"]["w"] - 0.5
                                          and tg["y"] - 0.5 <= s["y"] <= tg["y"] + tg["d"]["h"] - 0.5):
                    hit(tg, s["dmg"], t, s["x"] + step, s["y"], s["c"])
                    shots.remove(s)
                    continue
                s["dir"] = (dx / dist, dy / dist) if dist else (1.0, 0.0)
            s["x"] += s["dir"][0] * step
            s["y"] += s["dir"][1] * step
            if not (-2 <= s["x"] <= W + 1 and -2 <= s["y"] <= H + 1):
                shots.remove(s)

        # 5. particles
        for p in particles:
            p[0] += p[2] * sec
            p[1] += p[3] * sec
            p[4] -= dt
        particles[:] = [p for p in particles if p[4] > 0]

        # 6. draw layers in order
        cv = Canvas()
        if bg:
            for yy in range(H):
                for xx in range(W):
                    cv.px[yy][xx] = bg
        for i, L in enumerate(layers):
            typ = L["type"]
            blend = L.get("blend", "add" if typ in ("starfield",) else "over")
            on = L.get("start", 0) <= t < L.get("end", float("inf"))
            if typ == "starfield" and on:
                lo, hi = L.get("speed", [3, 12])
                base = rgb(L.get("color", "#8090c0"), f"layers[{i}]")
                for st in stars[i]:
                    st[0] -= st[2] * sec
                    if st[0] < 0:
                        st[0] += W
                        st[1] = rnd.randrange(H)
                    a = 0.3 + 0.7 * (st[2] - lo) / max(hi - lo, 1e-6)
                    cv.put(st[0], st[1], base, blend, a)
            elif typ == "sprite":
                s = sprites[L["_id"]]
                if not visible(s, t):
                    continue
                if blink_off(L, t, s["start"]):
                    continue
                d = s["d"]
                fr = frame_at(d, t - s["pose_t"])
                if L.get("flip"):
                    fr = [row[::-1] for row in fr]
                white = t < s["hit_until"] or (t < s["flash_until"] and int((t - s["flash_from"]) // 100) % 2 == 0)
                bx, by = math.floor(s["x"] + 0.5), math.floor(s["y"] + 0.5)
                for r, row in enumerate(fr):
                    for c, ch in enumerate(row):
                        if ch in ". ":
                            continue
                        col = (255, 255, 255) if white else s["pal"].get(ch)
                        if col is None:
                            raise SceneError(f"{s['where']}: char {ch!r} has no palette colour")
                        cv.put(bx + c, by + r, col, blend)
            elif typ == "gun":
                for s in shots:
                    if s["layer"]["L"] is L:
                        for k, (hx, hy) in enumerate(s["hist"]):
                            cv.put(hx, hy, s["c"], "add", 0.5 / (k + 1))
                        cv.put(s["x"], s["y"], s["c"], "over")
                for bm in beams:
                    if bm["layer"]["L"] is L and t < bm["until"]:
                        steps = int(max(abs(bm["x1"] - bm["x0"]), abs(bm["y1"] - bm["y0"]))) + 1
                        for k in range(steps + 1):
                            u = k / steps
                            cv.put(bm["x0"] + (bm["x1"] - bm["x0"]) * u, bm["y0"] + (bm["y1"] - bm["y0"]) * u,
                                   bm["c"], "over")
            elif typ == "scroll" and on:
                pat = L.get("pattern", "###...")
                rows = [pat] if isinstance(pat, str) else pat
                pal = dict(DEFAULT_PAL)
                pal.update(L.get("palette", {}))
                if "color" in L:
                    pal["#"] = L["color"]
                n_ = max(len(r) for r in rows)
                off = L.get("speed", 20) * (t - L.get("start", 0)) / 1000.0
                if L.get("direction", "left") == "right":
                    off = -off
                for r, row in enumerate(rows):
                    row = row.ljust(n_, ".")
                    for xx in range(W):
                        ch = row[int(math.floor(xx + off)) % n_]
                        if ch not in ". ":
                            if ch not in pal:
                                raise SceneError(f"layers[{i}]: char {ch!r} has no palette colour")
                            cv.put(xx, L.get("y", 0) + r, rgb(pal[ch], f"layers[{i}]"), blend)
            elif typ == "rect" and on:
                c = rgb(L.get("color", "#ffffff"), f"layers[{i}]")
                for yy in range(int(L.get("y", 0)), int(L.get("y", 0) + L.get("h", 1))):
                    for xx in range(int(L.get("x", 0)), int(L.get("x", 0) + L.get("w", 1))):
                        cv.put(xx, yy, c, blend)
            elif typ == "effect" and on:
                ef = effects[i]
                k = int((t - L.get("start", 0)) // dt)
                if 0 <= k < len(ef):
                    for yy in range(H):
                        for xx in range(W):
                            if ef[k][yy][xx] is not None:
                                cv.put(xx, yy, ef[k][yy][xx], blend)
            elif typ == "text" and on:
                if blink_off(L, t, L.get("start", 0)):
                    continue
                bmp = ls.text_bitmap(L.get("text", ""), L.get("spacing", 1))
                tw = len(bmp[0]) if bmp[0] else 0
                if "path" in L:
                    x0, y0 = static_or_path(L, f"layers[{i}]").at(t)
                else:
                    xv = L.get("x", "center")
                    x0 = {"center": (W - tw) // 2, "left": 0, "right": W - tw}.get(xv, xv)
                    y0 = L.get("y", (H - 5) // 2)
                mode = L.get("color_mode", "solid")
                colors = L.get("colors") or [L.get("color", "#ffffff")]
                rev, rms = L.get("reveal", "none"), L.get("reveal_ms", 800)
                prog = min(1.0, (t - L.get("start", 0)) / rms) if rev != "none" else 1.0
                for r, row in enumerate(bmp):
                    for c, px_on in enumerate(row):
                        if not px_on:
                            continue
                        if rev == "left" and c > prog * tw:
                            continue
                        if rev == "right" and (tw - c) > prog * tw:
                            continue
                        if rev == "center" and abs(c - tw / 2) > prog * tw / 2 + 0.5:
                            continue
                        xx = x0 + c
                        if mode == "rainbow":
                            col = ls.hsv(xx / W + t / 3000.0, 0.85, 1.0)
                        elif mode == "cycle":
                            col = ls.hsv(t / 3000.0)
                        elif mode == "gradient":
                            a_, b_ = rgb(colors[0], "text"), rgb(colors[-1], "text")
                            u = c / max(tw - 1, 1)
                            col = tuple(int(a_[q] + (b_[q] - a_[q]) * u) for q in range(3))
                        else:
                            col = rgb(colors[0], f"layers[{i}]")
                        cv.put(xx, y0 + r, col, blend)
                sp = L.get("sparkle", 0)
                if sp and rnd.random() < sp:
                    cv.put(rnd.randrange(W), rnd.randrange(H), (255, 255, 255), "over")

        for p in particles:
            cv.put(p[0], p[1], p[6], "add", min(1.0, p[4] / (p[5] * 0.5)))
        for (ft, fd, fc, fs) in flashes:
            if ft <= t < ft + fd:
                a = fs * (1 - (t - ft) / fd)
                for yy in range(H):
                    for xx in range(W):
                        cv.put(xx, yy, fc, "add", a)
        frames.append(cv.px)
    render.events = sorted(events)
    return frames, [int(round(dt))] * len(frames), fps


def cmd_scene(a, W, H):
    with open(a.file, encoding="utf-8-sig") as f:
        try:
            scene = json.load(f)
        except json.JSONDecodeError as e:
            sys.exit(f"scene JSON error: {e}")
    try:
        frames, durs, fps = render(scene, W, H)
    except SceneError as e:
        sys.exit(f"scene error: {e}")
    a.fps = fps
    ev = getattr(render, "events", [])
    if ev:
        print(json.dumps({"events": [f"{t}ms {k} {who}" for t, k, who in ev[:80]]}, ensure_ascii=False))
    if len(frames) > 255:
        print(f"[warn] {len(frames)} frames; the screen is only verified up to 255. "
              f"Lower 'fps' or 'duration'.", file=sys.stderr)
    return frames, durs
