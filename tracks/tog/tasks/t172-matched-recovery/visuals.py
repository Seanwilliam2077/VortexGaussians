"""Show the first matched recovery pair and plot all four recorded differences."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
T171 = HERE.parent / "t171-shot-comparison"
sys.path.insert(0, str(T171))
from compare import FRAMES, display, face, load_frames


FILES = ("paired-cost.png", "matched-recovery.mp4")


def records(folder):
    rows = [json.loads((folder / f"trial{i}.json").read_bytes()) for i in range(1,9)]
    option = rows[1]["route"]
    if option not in ("F", "B"):
        raise ValueError("Trial 2 must use the selected forward-composition route.")
    assert [r["route"] for r in rows] == ["I", option, option, "I", option, "I", "I", option]
    assert all(math.isfinite(r["total_s"]) and 0 < r["invert_s"] <= r["total_s"] for r in rows)
    return rows, option


def checked(raw, receipt):
    assert np.isfinite(raw).all()
    assert hashlib.sha256(raw.tobytes()).hexdigest() == receipt["rgba_sha256"]
    assert [row["frame"] for row in receipt["frames"]] == list(FRAMES)
    for frame, row in zip(raw, receipt["frames"]):
        assert hashlib.sha256(frame.tobytes()).hexdigest() == row["pixel_sha256"]
    return np.stack([display(frame[..., :3].astype(np.float64)) for frame in raw])


def first_pair(folder, reference, rows):
    baseline = load_frames(reference / "ordinary.npz")
    full = checked(baseline, json.loads((reference / "ordinary.json").read_bytes()))
    shown = []
    for n in (1, 2):
        path = folder / f"trial{n}-xor.npz"
        raw = baseline
        if path.exists():
            with np.load(path, allow_pickle=False) as f:
                delta = f["xor"]
            assert delta.shape == baseline.shape and delta.dtype == np.uint16
            raw = (baseline.view("<u2") ^ delta).view("<f2")
        # With an omitted zero delta, every native output digest must still match.
        shown.append(checked(raw, rows[n-1]))
    return [*shown, full]


def paired_savings(rows, key, factor):
    values = []
    for j in range(0, 8, 2):
        left, right = rows[j:j+2]
        inverse, ordinary = (left, right) if left["route"] == "I" else (right, left)
        values.append((ordinary[key] - inverse[key]) * factor)
    return values


def axis_limit(values):
    high = max(map(abs, values))
    if high == 0:
        return 1.0
    decade = 10 ** math.floor(math.log10(high))
    return next(v * decade for v in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if v * decade >= high)


def signed(value):
    if not value:
        return "0"
    text = f"{value:+.3f}" if abs(value) >= .001 else f"{value:+.2g}"
    return text.replace("-", "−")


def chart(rows, option):
    image = Image.new("RGB", (2048, 956), "white")
    draw = ImageDraw.Draw(image)
    ink, muted = "#152a39", "#405971"
    regular, small, bold = face(34), face(31), face(35, True)

    def text(x, y, s, font=regular, color=ink, anchor="lm"):
        draw.text((x, y), s, font=font, fill=color, anchor=anchor)

    text(48, 61, "Time difference between fuel recovery methods", face(52, True))
    text(48, 126, f"Forward composition ({option}) minus inverse lookup (I). Positive values favor inverse lookup.", regular, muted)
    draw.line((48, 179, 1999, 179), fill="#c8d4dd", width=2)
    text(48, 228, "Pair · Order", bold)
    levels = (375, 473, 571, 669, 789)
    draw.line((48, 729, 1999, 729), fill="#c8d4dd", width=2)
    for j, y in enumerate(levels[:4]):
        left, right = rows[2*j:2*j+2]
        text(48, y, f"{j+1}    {left['route']} → {right['route']}")
    text(48, levels[4], "Median", bold)
    axes = ((292, "Shot delivery (s)", "total_s", 1),
            (1194, "Fuel recovery (ms)", "invert_s", 1000))
    for x, title, field, factor in axes:
        values = paired_savings(rows, field, factor)
        limit = axis_limit(values)
        zero, radius = x + 300, 290
        text(x, 228, title, face(38, True))
        for fraction in (-1, -.5, 0, .5, 1):
            xx = round(zero + radius*fraction)
            color = "#a0acb6" if fraction == 0 else "#dce5ec"
            draw.line((xx, 333, xx, 829), fill=color, width=4 if fraction == 0 else 2)
            tick = f"{limit*fraction:g}".replace("-", "−")
            text(xx, 294, tick, small, muted, "mm")
        for j, (y, value) in enumerate(zip(levels, values+[median(values)])):
            end = round(zero + radius*value/limit)
            color = "#006f76" if value > 0 else "#a94417" if value < 0 else muted
            draw.line((zero, y, end, y), fill=color, width=9)
            if j == 4:
                draw.polygon(((end-15,y),(end,y-15),(end+15,y),(end,y+15)), fill=color)
            else:
                draw.ellipse((end-11,y-11,end+11,y+11), fill=color)
            text(x + 806, y, signed(value), bold, color, "rm")
    text(48, 889, "Separate time scales. Shot delivery includes fuel recovery and ends after the video has been written to disk.",
         small, muted)
    return image


def movie(shown, option, output):
    base = Image.new("RGB", (2048, 608), "#111920")
    draw = ImageDraw.Draw(base)
    draw.text((32,55), "Curtain burn duration    10 s → 7.5 s", font=face(42,True), fill="#f7f9fc", anchor="lm")
    draw.line((32,102,2016,102), fill="#445461", width=2)
    labels = (("Inverse lookup (I)", "Trial 1  ·  Rebuild at frame 36"),
              (f"Forward composition ({option})", "Trial 2  ·  Rebuild at frame 36"),
              ("Full replay", "Reference  ·  Simulate from the start"))
    for col, (name, note) in enumerate(labels):
        x = 32 + col*672
        draw.text((x,139), name, font=face(36,True), fill="#f7f9fc", anchor="lm")
        draw.text((x,186), note, font=face(29), fill="#c2ceda", anchor="lm")
    counter = face(31)
    command = [
        "ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", "2048x608", "-framerate", "24", "-i", "pipe:0", "-an",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
        "-c:v", "libx264", "-preset", "medium", "-crf", "11", "-threads", "2", "-g", str(len(FRAMES)),
        "-sc_threshold", "0", "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for run in range(1,4):
            for i, frame in enumerate(FRAMES):
                image = base.copy()
                stamp = f"24 fps    ·    Pass {run} of 3    ·    Frame {frame} / {FRAMES[-1]}"
                ImageDraw.Draw(image).text((2016,55), stamp, font=counter, fill="#d6e2ec", anchor="rm")
                for col, trajectory in enumerate(shown):
                    panel = Image.fromarray(trajectory[i]).resize((640,360), Image.Resampling.NEAREST)
                    image.paste(panel, (32+col*672,216))
                encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg failed while encoding the comparison.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=HERE/"evidence")
    parser.add_argument("--reference", type=Path, default=T171/"evidence")
    parser.add_argument("--out", type=Path, help="Output directory, defaulting to the T172 input directory")
    args = parser.parse_args()
    out = args.out or args.input
    if any((out/name).exists() for name in FILES):
        parser.error("Previous outputs exist. Give a fresh --out directory.")
    rows, option = records(args.input)
    shown = first_pair(args.input, args.reference, rows)
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        staged = Path(tmp)
        chart(rows, option).save(staged/FILES[0])
        movie(shown, option, staged/FILES[1])
        for name in FILES:
            (staged/name).rename(out/name)
            print(name, (out/name).stat().st_size)


if __name__ == "__main__":
    main()
