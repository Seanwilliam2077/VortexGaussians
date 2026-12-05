"""Build the two print figures from saved ledgers and composites. No simulator is used.

Run with Python, NumPy, Pillow and ReportLab (bundled Bitstream Vera fonts).
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import reportlab

HERE = Path(__file__).resolve().parent
TASKS = HERE.parents[2] / "tasks"
CAMERA = TASKS / "t171-shot-comparison"
T166 = TASKS / "t166-first-debit-inversion"
T164 = TASKS / "t164-heldout-burn-duration"
sys.path[:0] = [str(CAMERA), str(T166), str(T164)]
from compare import PANELS, display, load_frames
from stills import palette
from invert import inverse_tables, model
from predict import material_stream


DPI = 360
INK = "#182839"
RULE = "#8494a1"
BLUE = "#03689a"
ORANGE = "#b34800"


def face(points, bold=False):
    font = "VeraBd.ttf" if bold else "Vera.ttf"
    path = Path(reportlab.__file__).parent / "fonts" / font
    return ImageFont.truetype(str(path), round(points*DPI/72))


def curtain():
    folder = CAMERA / "evidence"
    score = json.loads((folder / "SCORE.json").read_bytes())
    images = []
    for name in PANELS:
        rgba = load_frames(folder / f"{name}.npz")
        assert hashlib.sha256(rgba.tobytes()).hexdigest() == score["sources_rgba_sha256"][name]
        images.append(display(rgba[-1, :, :, :3].astype(np.float64)))
    a, b, c = images
    assert np.array_equal(b, c)  # Frame 168 displayed bytes only.
    delta = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
    ref = score["pairs"]["forward_vs_rebuilt"]["frames"][-1]
    assert ref["frame"] == 168 and delta.max() == ref["max_display_channel_delta"] == 32
    assert np.count_nonzero(delta >= 16) == ref["displayed_pixels"]["16"]
    colors = palette()
    images.append(colors[delta])
    out = Image.new("RGB", (2520, 810), "white")
    d = ImageDraw.Draw(out)
    titles = ("A   Future switch", "B   Rebuilt state", "C   Full replay", "Max |A − B|   (sRGB)")
    for col, (pixels, title) in enumerate(zip(images, titles)):
        x = 600 * col
        crop = Image.fromarray(pixels[:, 88:232])
        out.paste(crop.resize((576, 720), Image.Resampling.NEAREST), (x, 90))
        d.text((x + 288, 43), title, fill=INK, font=face(8.4, True), anchor="mm")
    # Match the heat panel exactly. All values at frame 168 fit on this scale.
    top, bottom = 118, 780
    for y in range(top, bottom + 1):
        value = round((bottom - y) * 32 / (bottom - top))
        d.line((2400, y, 2431, y), fill=tuple(int(k) for k in colors[value]))
    for val in range(0, 33, 8):
        y = round(bottom - val * (bottom - top) / 32)
        d.line((2432, y, 2445, y), fill=INK, width=3)
        d.text((2453, y), str(val), font=face(8), fill=INK, anchor="lm")
    return out


def fuel_traces():
    folder = T166 / "evidence"
    # The archived event order is first-debit index, then texel ID. Choose its first entry.
    events = np.fromfile(folder / "inferred-events.bin", dtype=model.EVENT)
    texel, first = int(events[0]["texel"]), int(events[0]["first"])
    assert (texel, first) == (46696, 17)
    with np.load(folder / "endpoints.npz", allow_pickle=False) as d:
        dt = d["dt"]
        initial = int(d["initial"].view("<u2").reshape(-1,4)[texel,0])
        source_end = int(d["terminal"].view("<u2").reshape(-1,4)[texel,0])
    # Derive the entire timing and both curves from the source endpoints and clock.
    _, tables = inverse_tables(dt)
    original = np.full(len(dt) + 1, initial, dtype="<u2")
    original[-1] = source_end
    boundary = len(dt)
    while original[boundary] != initial:
        assert boundary > 0
        base, inverse = tables[float(dt[boundary-1])]
        index = int(original[boundary]) - base
        assert 0 <= index < len(inverse) and inverse[index] != 65535
        original[boundary-1] = inverse[index]
        boundary -= 1
    assert boundary == first and len(dt) == 112
    edited = np.full_like(original, initial)
    for j in range(boundary, len(dt)):
        word, ambiguous = model.debit(edited[j:j+1], np.float32(1/7.5), dt[j], "rtz")
        assert not ambiguous.any()
        edited[j+1] = word[0]
    # The independent streams enter only after reconstruction. Compare all 113 words per curve.
    for words, arm, source in [(original, "extended", TASKS / "t160-burning-plateau"),
                               (edited, "heldout", T164)]:
        observed = []
        for record, atlas in material_stream(source / "evidence", arm):
            if record["index"] <= len(dt):
                assert record["index"] == len(observed)
                observed.append(atlas.view("<u2").reshape(-1,4)[texel,0])
        np.testing.assert_array_equal(words, observed)
    return first, original.view("<f2").astype(float), edited.view("<f2").astype(float)


def fuel():
    first, source, edited = fuel_traces()
    out = Image.new("RGB", (1200, 648), "white")
    d = ImageDraw.Draw(out)
    left, right, top, bottom = 145, 1115, 90, 530
    def x(j):
        return round(left + (right - left) * j / 112)
    def y(v):
        return round(bottom - (bottom - top) * (v - .79) / (.975 - .79))
    def text(px, py, label, size=8, color=INK, anchor="mm", bold=False):
        d.text((px, py), label, font=face(size, bold), fill=color, anchor=anchor)
    text(14, 37, "Fuel", anchor="lm")
    text(x(first), 37, "Debit starts", bold=True)
    for v in (.80, .88, .96):
        d.line((left, y(v), right, y(v)), width=2, fill="#dce3e9")
        text(left-17, y(v), f"{v:.2f}", anchor="rm")
    for py in range(68, bottom, 18):
        d.line((x(first), py, x(first), py+9), width=3, fill=RULE)
    d.line(((left,top), (left,bottom), (right,bottom)), width=3, fill=RULE)
    for j in (0, first, 112):
        d.line((x(j), bottom, x(j), bottom+9), width=3, fill=INK)
        text(x(j), bottom+40, str(j))
    text((left+right)//2, 608, "Completed substeps")
    d.line((x(0), y(source[0]), x(first), y(source[first])), fill=INK, width=8)
    for series, color in ((source, BLUE), (edited, ORANGE)):
        points = [(x(i), y(series[i])) for i in range(first,len(series))]
        d.line(points, fill=color, width=8, joint="curve")
        ex, ey = points[-1]
        d.ellipse((ex-11, ey-11, ex+11, ey+11), fill=color)
    cx, cy = x(first), y(source[first])
    d.ellipse((cx-12,cy-12,cx+12,cy+12), fill=INK)
    # Arrows denote traversal of the same substep order in opposite directions.
    for series, color, j, sign in ((source, BLUE, 79, -1), (edited, ORANGE, 96, 1)):
        px, py = x(j), y(series[j])
        angle = math.atan2(y(series[j+sign])-y(series[j-sign]), x(j+sign)-x(j-sign))
        d.polygon([(px,py)] + [(px - 35*math.cos(angle+t), py - 35*math.sin(angle+t))
                               for t in (-.48,.48)], fill=color)
    text(875, 224, "Invert 10 s", color=BLUE, bold=True)
    text(568, 414, "Rebuild 7.5 s", color=ORANGE, bold=True)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    destination = parser.parse_args().out
    destination.mkdir(parents=True, exist_ok=True)
    for name, image in (("curtain", curtain()), ("fuel", fuel())):
        image.save(destination / f"{name}.png", dpi=(DPI, DPI))
        print(name, image.size, DPI, "dpi")
