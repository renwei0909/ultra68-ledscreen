#!/usr/bin/env python3
"""Write an animation straight to the Dareu Ultra68 LED screen over USB HID (no UniHub needed).

Protocol (captured from UniHub v1.1.1, screen firmware 1.18):
  device   VID 0x0C45 PID 0x8009 ("Wire Gaming Keyboard"), interface usage page 0xFF67
  packet   4104-byte output report, report id 0
           [0]=0xAA [1]=0x41 [2:4]=packet index (BE) [4:6]=packet total (BE) [6:8]=0
           first packet only: [8:10]=frame count (LE) [10:12]=frame duration in 10 ms units (LE),
           pixel stream starts at byte 12; later packets: pixel stream starts at byte 8
  pixels   67x5, 3 bytes per LED in R,G,B order, row-major (index=(row-1)*67+(col-1)),
           1005 bytes per frame, frames concatenated and split across packets, zero padded
  ack      device answers each packet with input report 55 41 00 01
The whole animation shares one frame duration (firmware limitation).

Input: a ledscreen.py frames JSON (*.json with "frames"), a UniHub animation JSON
("kind": "gmkb-dot-matrix-animation"), or a GIF/PNG at 67x5.
"""
import argparse
import json
import math
import os
import sys

W, H = 67, 5
FRAME_BYTES = W * H * 3
PKT = 4104
VID, PID, USAGE_PAGE = 0x0C45, 0x8009, 0xFF67
MAX_FRAMES_DEFAULT = 255  # only counts < 256 have been verified on hardware


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- loading

def load_frames(path, frame_ms=None, max_frames=MAX_FRAMES_DEFAULT):
    """Return (frames, frame_ms). frames: list of bytes(1005)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, encoding="utf-8-sig") as f:
            j = json.load(f)
        if j.get("kind") == "gmkb-dot-matrix-animation":
            return from_unihub(j, frame_ms, max_frames)
        if "frames" in j:
            return from_ledscreen(j, frame_ms)
        sys.exit("unknown JSON format")
    return from_image(path, frame_ms)


def grid_to_bytes(get):
    buf = bytearray(FRAME_BYTES)
    for r in range(H):
        for c in range(W):
            rgb = get(r, c)
            if rgb:
                i = (r * W + c) * 3
                buf[i:i + 3] = bytes(rgb)
    return bytes(buf)


def from_ledscreen(j, frame_ms):
    if (j["width"], j["height"]) != (W, H):
        sys.exit(f"frames are {j['width']}x{j['height']}, screen is {W}x{H}")
    durs = j.get("durations_ms") or [1000 // j.get("fps", 10)] * len(j["frames"])
    frames = [grid_to_bytes(lambda r, c, f=f: hex2rgb(f[r][c]) if f[r][c] else None) for f in j["frames"]]
    return expand_holds(frames, durs, frame_ms)


def from_unihub(j, frame_ms, max_frames):
    kfs = sorted(j["keyframes"], key=lambda k: k["time"])
    total = j.get("duration") or (kfs[-1]["time"] + 1000)
    frames = []
    for k in kfs:
        m = {(l["row"] - 1, l["col"] - 1): hex2rgb(l["color"]) for l in k["leds"]}
        frames.append(grid_to_bytes(lambda r, c, m=m: m.get((r, c))))
    times = [k["time"] for k in kfs] + [total]
    durs = [max(10, times[i + 1] - times[i]) for i in range(len(kfs))]
    if any(k.get("transition", "hold") != "hold" for k in kfs):
        print("[warn] non-'hold' transitions are rendered as hold", file=sys.stderr)
    return expand_holds(frames, durs, frame_ms, max_frames)


def from_image(path, frame_ms):
    from PIL import Image
    im = Image.open(path)
    frames, durs = [], []
    for i in range(getattr(im, "n_frames", 1)):
        im.seek(i)
        fr = im.convert("RGB")
        if fr.size != (W, H):
            sys.exit(f"image is {fr.size[0]}x{fr.size[1]}; use ledscreen.py image to convert to {W}x{H} first")
        px = fr.load()
        frames.append(grid_to_bytes(lambda r, c: px[c, r] if any(px[c, r]) else None))
        durs.append(im.info.get("duration", 100) or 100)
    return expand_holds(frames, durs, frame_ms)


def expand_holds(frames, durs, frame_ms=None, max_frames=MAX_FRAMES_DEFAULT):
    """Device has one frame duration for the whole animation: repeat frames to emulate holds."""
    durs = [max(10, int(round(d / 10.0)) * 10) for d in durs]
    if frame_ms is None:
        g = 0
        for d in durs:
            g = math.gcd(g, d)
        frame_ms = max(10, g)
        while sum(d // frame_ms for d in durs) > max_frames and frame_ms < max(durs):
            frame_ms += 10
    out = []
    for f, d in zip(frames, durs):
        out.extend([f] * max(1, round(d / frame_ms)))
    if len(out) > max_frames:
        print(f"[warn] {len(out)} frames > {max_frames}; keeping one frame per source frame "
              f"with average duration", file=sys.stderr)
        out = frames[:max_frames]
        frame_ms = max(10, int(round(sum(durs) / len(durs) / 10.0)) * 10)
    return out, frame_ms


# ---------------------------------------------------------------- encoding

def apply_gain(frames, gain):
    if not gain:
        return frames
    g = [float(x) for x in gain.split(",")]
    res = []
    for f in frames:
        b = bytearray(f)
        for i in range(0, len(b), 3):
            for k in range(3):
                b[i + k] = min(255, int(round(b[i + k] * g[k])))
        res.append(bytes(b))
    return res


def encode(frames, frame_ms):
    n = len(frames)
    if not 1 <= n <= 0xFFFF:
        sys.exit("frame count out of range")
    unit = max(1, min(0xFFFF, int(round(frame_ms / 10.0))))
    stream = b"".join(frames)
    first_cap, cap = PKT - 12, PKT - 8
    total = 1 if len(stream) <= first_cap else 1 + math.ceil((len(stream) - first_cap) / cap)
    pkts, pos = [], 0
    for i in range(total):
        p = bytearray(PKT)
        p[0], p[1] = 0xAA, 0x41
        p[2:4] = i.to_bytes(2, "big")
        p[4:6] = total.to_bytes(2, "big")
        if i == 0:
            p[8:10] = n.to_bytes(2, "little")
            p[10:12] = unit.to_bytes(2, "little")
            chunk = stream[pos:pos + first_cap]
            p[12:12 + len(chunk)] = chunk
            pos += first_cap
        else:
            chunk = stream[pos:pos + cap]
            p[8:8 + len(chunk)] = chunk
            pos += cap
        pkts.append(bytes(p))
    return pkts


# ---------------------------------------------------------------- device

def open_device():
    try:
        import hid
    except ImportError:
        sys.exit("missing hidapi: pip install hidapi")
    devs = hid.enumerate(VID, PID)
    pick = [d for d in devs if d.get("usage_page") == USAGE_PAGE] or \
           [d for d in devs if d.get("interface_number") == 3]
    if pick:
        dev = hid.device()
        dev.open_path(pick[0]["path"])
        return dev
    hint = ""
    if sys.platform.startswith("linux"):
        hint = (" On Linux you may need a udev rule, e.g. "
                'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0c45", ATTRS{idProduct}=="8009", MODE="0660", TAG+="uaccess"')
    sys.exit("Ultra68 LED screen (0C45:8009, usage page FF67) not found. "
             "Use the USB cable or 2.4G receiver (not Bluetooth) and make sure the screen module is fitted." + hint)


def send(pkts, timeout_ms=2000):
    dev = open_device()
    try:
        for i, p in enumerate(pkts):
            dev.write(b"\x00" + p)
            ack = bytes(dev.read(64, timeout_ms) or b"")
            if ack[:2] != b"\x55\x41":
                sys.exit(f"packet {i}: unexpected/no ack {ack[:8].hex(' ')}")
            if ack[3] != 1:
                print(f"[warn] packet {i}: ack status {ack[3]}", file=sys.stderr)
    finally:
        dev.close()


def main():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="ledscreen frames .json, UniHub .json, or 67x5 .gif/.png")
    ap.add_argument("--frame-ms", type=int, help="force one frame duration (10 ms steps)")
    ap.add_argument("--max-frames", type=int, default=MAX_FRAMES_DEFAULT)
    ap.add_argument("--gain", help="per-channel gain r,g,b e.g. 0.73,0.68,1 (UniHub's colour calibration is not applied)")
    ap.add_argument("--dry-run", metavar="BIN", help="write packets to a file instead of the device")
    a = ap.parse_args()

    frames, frame_ms = load_frames(a.src, a.frame_ms, a.max_frames)
    frames = apply_gain(frames, a.gain)
    pkts = encode(frames, frame_ms)
    info = {"frames": len(frames), "frame_ms": int(round(frame_ms / 10.0)) * 10,
            "duration_ms": len(frames) * int(round(frame_ms / 10.0)) * 10, "packets": len(pkts)}
    if a.dry_run:
        with open(a.dry_run, "wb") as f:
            f.write(b"".join(pkts))
        info["dry_run"] = a.dry_run
    else:
        send(pkts)
        info["written"] = True
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
