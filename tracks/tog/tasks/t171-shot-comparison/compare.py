"""Measure three native curtain trajectories and show the registered cut three times."""
import argparse
from fractions import Fraction
import hashlib
from itertools import combinations
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "t156-rendered-surface-edits"))
from score_images import WEIGHTS, display  # Same function as T165, with float64 input.


FRAMES = range(142, 169)
PANELS = {
    "forward": ("Forward edit", "New duration from frame 37"),
    "rebuilt": ("Rebuilt state", "Material reconstructed at frame 36"),
    "ordinary": ("Full replay", "New duration from the start"),
}
CUTOFFS = (1, 4, 16)
CANVAS = (2048, 672)
PASSES = 3


def load_frames(path):
    with np.load(path, allow_pickle=False) as f:
        rgba = f["rgba"]
    if rgba.shape != (len(FRAMES), 180, 320, 4) or rgba.dtype != np.float16:
        raise ValueError(f"{path.name} must contain 27 x 180 x 320 x 4 float16 values")
    if not np.isfinite(rgba).all():
        raise ValueError(f"{path.name} contains nonfinite image samples")
    return rgba


def compare_pair(left, right, shown_left, shown_right):
    rows = []
    for i, frame in enumerate(FRAMES):
        raw = right[i, ..., :3].astype(np.float64) - left[i, ..., :3].astype(np.float64)
        lum = raw @ WEIGHTS
        codes = np.abs(shown_right[i].astype(np.int16) - shown_left[i].astype(np.int16)).max(axis=-1)
        rows.append({
            "frame": frame,
            "raw_rgba_equal": left[i].tobytes() == right[i].tobytes(),
            "changed_rgb_pixels": int(np.count_nonzero(np.any(raw != 0, axis=-1))),
            "max_abs_rgb": float(np.abs(raw).max()),
            "sum_abs_rgb": float(np.abs(raw).sum()),
            "sum_abs_luminance": float(np.abs(lum).sum()),
            "signed_luminance_right_minus_left": float(lum.sum()),
            "max_display_channel_delta": int(codes.max()),
            "displayed_pixels": {str(k): int(np.count_nonzero(codes >= k)) for k in CUTOFFS},
        })
    aggregate = {
        "raw_rgba_equal": all(row["raw_rgba_equal"] for row in rows),
        "matching_rgba_frames": sum(row["raw_rgba_equal"] for row in rows),
        "pixel_frames": len(FRAMES) * 180 * 320,
        "changed_rgb_pixel_frames": sum(row["changed_rgb_pixels"] for row in rows),
        "max_abs_rgb": max(row["max_abs_rgb"] for row in rows),
        "max_display_channel_delta": max(row["max_display_channel_delta"] for row in rows),
        "displayed_pixel_frames": {str(k): sum(row["displayed_pixels"][str(k)] for row in rows) for k in CUTOFFS},
    }
    for field in ("sum_abs_rgb", "sum_abs_luminance", "signed_luminance_right_minus_left"):
        aggregate[field] = math.fsum(row[field] for row in rows)
    return {"aggregate": aggregate, "frames": rows}


def face(size, bold=False):
    names = ("Inter-Bold.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else (
        "Inter-Regular.ttf", "segoeui.ttf", "DejaVuSans.ttf")
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise OSError("Install Inter, Segoe UI or DejaVu Sans for the video labels.")


def layout(fps, matches):
    base = Image.new("RGB", CANVAS, "#111920")
    draw = ImageDraw.Draw(base)
    draw.text((32, 55), "Curtain burn duration    10 s → 7.5 s", font=face(42, True),
              fill="#f7f9fc", anchor="lm")
    draw.text((1250, 55), f"{fps:g} fps  ·  1×", font=face(31), fill="#d6e2ec", anchor="rm")
    draw.line((32, 102, 2015, 102), fill="#445461", width=2)
    for col, (title, detail) in enumerate(PANELS.values()):
        x = 32 + col * 672
        draw.text((x, 139), title, font=face(38, True), fill="#f7f9fc", anchor="lm")
        draw.text((x, 186), detail, font=face(29), fill="#c2ceda", anchor="lm")
    status = f"Rebuilt state and full replay match exactly in {matches} of {len(FRAMES)} native RGBA frames."
    color = "#a5e1dc" if matches == len(FRAMES) else "#ffbe80"
    draw.text((CANVAS[0] // 2, 624), status, font=face(30), fill=color, anchor="mm")
    return base


def movie(target, shown, fps, matches):
    base = layout(fps, matches)
    small = face(31)
    rate = str(Fraction(str(fps)).limit_denominator(1000000))
    command = [
        "ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", f"{CANVAS[0]}x{CANVAS[1]}", "-framerate", rate, "-i", "pipe:0", "-an",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
        "-c:v", "libx264", "-preset", "medium", "-crf", "11", "-threads", "2",
        "-g", str(len(FRAMES)), "-sc_threshold", "0", "-movflags", "+faststart", str(target),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for run in range(1, PASSES + 1):
            for i, frame in enumerate(FRAMES):
                image = base.copy()
                draw = ImageDraw.Draw(image)
                draw.text((1536, 55), f"Pass {run} of {PASSES}", font=small, fill="#d6e2ec", anchor="rm")
                draw.text((2016, 55), f"Frame {frame}  /  {FRAMES[-1]}", font=small, fill="#f7f9fc", anchor="rm")
                for col, name in enumerate(PANELS):
                    pixels = Image.fromarray(shown[name][i])
                    # Integer replication leaves each source pixel unchanged before compression.
                    image.paste(pixels.resize((640, 360), Image.Resampling.NEAREST), (32 + col * 672, 216))
                encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise RuntimeError("FFmpeg failed while encoding the comparison.")
    return rate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Directory of the three named native NPZs")
    parser.add_argument("--fps", type=float, required=True, help="Native chronological frame rate")
    parser.add_argument("--out", type=Path, help="Output directory, defaulting to the input directory")
    args = parser.parse_args()
    if not math.isfinite(args.fps) or args.fps <= 0:
        parser.error("The native frame rate must be finite and positive.")
    out = args.out or args.input
    video, summary = out / "comparison.mp4", out / "SCORE.json"
    if video.exists() or summary.exists():
        parser.error("Previous results exist. Give a fresh --out directory.")
    captures = {name: load_frames(args.input / f"{name}.npz") for name in PANELS}
    shown = {name: np.stack([display(x[..., :3].astype(np.float64)) for x in frames])
             for name, frames in captures.items()}
    pairs = {}
    for a, b in combinations(PANELS, 2):
        pairs[f"{a}_vs_{b}"] = compare_pair(captures[a], captures[b], shown[a], shown[b])
    matches = pairs["rebuilt_vs_ordinary"]["aggregate"]["matching_rgba_frames"]
    score = {
        "schema": "t171-native-composite-comparison-v1",
        "first_frame": FRAMES[0], "last_frame": FRAMES[-1], "fps": args.fps,
        "sources_rgba_sha256": {name: hashlib.sha256(arr.tobytes()).hexdigest() for name, arr in captures.items()},
        "display": "Clip linear RGB to [0,1], encode sRGB, round to uint8, as in T165.",
        "aggregation": "Each of 27 source frames counted once. Display counts use the largest absolute RGB channel difference before video encoding.",
        "rebuilt_equals_ordinary_rgba": matches == len(FRAMES),
        "pairs": pairs,
    }
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        staged = Path(tmp) / video.name
        rate = movie(staged, shown, args.fps, matches)
        score["video"] = {"file": video.name, "rate": rate, "frames": len(FRAMES) * PASSES, "passes": PASSES,
                          "sha256": hashlib.sha256(staged.read_bytes()).hexdigest()}
        staged.rename(video)
    with summary.open("x", encoding="utf8") as f:
        json.dump(score, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps({key: value["aggregate"] for key, value in pairs.items()}, indent=2))
    if matches != len(FRAMES):
        raise SystemExit("Rebuilt and full replay differ in native RGBA. All three original trajectories and their measurements were retained.")


if __name__ == "__main__":
    main()
