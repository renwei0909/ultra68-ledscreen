# Ultra68 LED screen protocol

Documented by observing WebHID traffic between the official UniHub web driver (v1.1.1) and the
screen module (firmware 1.18). Only what is needed to upload an animation is covered.

## Device

| | |
|---|---|
| USB ID | `0C45:8009`, product string "Wire Gaming Keyboard" (separate from the keyboard, `369B:02B1`) |
| Matrix | 67 columns × 5 rows, RGB, 335 LEDs |
| Data interface | usage page `0xFF67`, usage `0x61` (interface 3). Output report 4104 bytes, feature report 64 bytes, input report 64 bytes, report id 0 |
| Command interface | usage page `0xFF68`, usage `0x61` (interface 2). 64-byte reports, `AA …` request / `55 …` reply. Not needed for uploads |

Bluetooth connections do not expose the screen; use the cable or the 2.4 GHz receiver.

## Upload (command `0x41`)

An animation is a list of frames sharing **one** frame duration. Every frame is 1005 bytes:

```
for row in 0..4:
  for col in 0..66:
    R, G, B          # index = (row * 67 + col) * 3
```

All frames are concatenated into one stream, split into 4104-byte packets and zero padded:

```
offset  size  field
0       1     0xAA
1       1     0x41
2       2     packet index, big endian, starting at 0
4       2     packet count, big endian
6       2     0x0000
-- first packet only --
8       2     frame count, little endian
10      2     frame duration in 10 ms units, little endian
12      4092  pixel stream
-- other packets --
8       4096  pixel stream (continued)
```

Each packet is acknowledged on the same interface with an input report starting
`55 41 00 01`. Wait for it before sending the next packet.

### Examples

One frame with only the top-left LED white, shown for 1 s:

```
AA 41 00 00 00 01 00 00 01 00 64 00 FF FF FF 00 …
```

60 frames at 330 ms (60 × 1005 = 60300 bytes, 15 packets):

```
packet 0 : AA 41 00 00 00 0F 00 00 3C 00 21 00 …
packet 14: AA 41 00 0E 00 0F 00 00 …
```

## Notes

- UniHub applies a colour calibration on the PC before sending (e.g. white became `BB AD FF`).
  The device takes the bytes as they are.
- Verified on hardware up to 240 frames (59 packets). The frame count field has only been
  seen below 256, so little endian is inferred from the layout rather than observed.
- UniHub's keyboard interface (`369B:02B1`, usage page `0xFF60`) polls with `F2 11 FF`.
  It is not involved in screen uploads.

## UniHub animation JSON

UniHub imports and exports this format, and `ledscreen.py` writes it as `*.unihub.json`:

```json
{
  "kind": "gmkb-dot-matrix-animation",
  "version": 1,
  "name": "demo",
  "duration": 1000,
  "cols": 67,
  "rows": 5,
  "keyframes": [
    {"time": 0, "transition": "hold",
     "leds": [{"row": 1, "col": 1, "color": "#ff0000"}]}
  ]
}
```

`row` and `col` are 1-based, `time` is in milliseconds, and unlit LEDs are omitted.
