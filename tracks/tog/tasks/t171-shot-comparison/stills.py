"""Produce fixed-frame native image sheets and a larger, synchronized two-method cut."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from compare import FRAMES, PANELS, display, face, load_frames


PICKS = (142, 155, 168)
REPEATS = 5
FILES = ("comparison-stills.png", "display-difference.png", "forward-vs-rebuilt.mp4")
INK = "#172633"
SECONDARY = "#425970"


def pixels(data, scale):
    image = Image.fromarray(data)
    return image.resize((scale * image.width, scale * image.height), Image.Resampling.NEAREST)


def palette():
    # One global scale, including exact black at zero and a bright clipped upper bin.
    colors = [(0, 0, 0), (32, 50, 92), (38, 93, 127), (21, 139, 138),
              (49, 181, 140), (136, 209, 113), (213, 227, 86), (255, 244, 145)]
    stops = np.linspace(0, 32, len(colors))
    levels = np.arange(33)
    return np.rint([np.interp(levels, stops, c) for c in zip(*colors)]).T.astype(np.uint8)


def sheet(shown, diagnostic):
    image = Image.new("RGB", (2280, 1436), "#ffffff")
    draw = ImageDraw.Draw(image)
    columns = (280, 944, 1608)
    colors = palette()
    heading = "Displayed difference after a burn-duration edit" if diagnostic else "Curtain burn duration     10 s → 7.5 s"
    caption = ("Δ is the largest absolute RGB change in 8-bit sRGB. Counts are out of 57,600 pixels. The color scale clips at 32."
               if diagnostic else "The same camera and display mapping apply to all three methods.")
    draw.text((32, 51), heading, font=face(45, True), fill=INK, anchor="lm")
    draw.text((32, 103), caption, font=face(31), fill=SECONDARY, anchor="lm")
    draw.line((32, 146, 2247, 146), fill="#becbd2", width=2)
    for col, (title, sub) in enumerate(PANELS.values()):
        x = columns[col]
        if diagnostic and col == 2:
            draw.text((x, 180), "Max channel difference Δ", font=face(35, True), fill=INK, anchor="lm")
            # Equal screen spacing per code level, with labels centered at the indicated value.
            for offset in range(577):
                shade = tuple(int(n) for n in colors[round(offset / 18)])
                draw.line((x+26+offset, 210, x+26+offset, 227), fill=shade)
            for v in (0, 8, 16, 24, 32):
                draw.text((x+26+v*18, 246), "32+" if v == 32 else str(v), font=face(23, True), fill=INK, anchor="mm")
        else:
            draw.text((x, 180), title, font=face(35, True), fill=INK, anchor="lm")
            draw.text((x, 231), sub, font=face(30), fill=SECONDARY, anchor="lm")
    for row, frame in enumerate(PICKS):
        i = frame - FRAMES.start
        y = 272 + row * 386
        draw.text((32, y+35), f"Frame {frame}", font=face(35, True), fill=INK, anchor="lm")
        panels = [shown[name][i] for name in PANELS]
        if diagnostic:
            delta = np.max(np.abs(panels[0].astype(np.int16) - panels[1].astype(np.int16)), axis=-1)
            stats = [("Max Δ", int(delta.max()))]
            stats.extend((f"Δ ≥ {k}", int(np.count_nonzero(delta >= k))) for k in (1, 4, 16))
            stats.append(("Δ > 32", int(np.count_nonzero(delta > 32))))
            for j, (label, value) in enumerate(stats):
                center = y + 101 + j * 47
                draw.text((32, center), label, font=face(27), anchor="lm", fill=SECONDARY)
                draw.text((248, center), f"{value:,}", font=face(27, True), anchor="rm", fill=INK)
            panels[2] = colors[np.minimum(delta, 32)]
        for x, panel in zip(columns, panels):
            image.paste(pixels(panel, 2), (x, y))
    return image


def large_video(target, shown):
    base = Image.new("RGB", (1920, 1080), "#111920")
    draw = ImageDraw.Draw(base)
    draw.text((56, 66), "Curtain burn duration     10 s → 7.5 s", font=face(50, True), fill="#f7f9fc", anchor="lm")
    draw.text((1864, 66), "24 fps   ·   Original speed", font=face(36), fill="#d6e2ec", anchor="rm")
    draw.line((56, 130, 1864, 130), fill="#445461", width=2)
    for col, name in enumerate(("forward", "rebuilt")):
        title, sub = PANELS[name]
        draw.text((56 + 960*col, 192), title, font=face(49, True), fill="#f7f9fc", anchor="lm")
        draw.text((56 + 960*col, 253), sub, font=face(34), fill="#c2ceda", anchor="lm")
    counter = face(37)
    draw.line((56, 991, 1864, 991), fill="#445461", width=5)
    command = [
        "ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", "1920x1080", "-framerate", "24", "-i", "pipe:0", "-an",
        "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
        "-c:v", "libx264", "-preset", "medium", "-crf", "11", "-threads", "2",
        "-g", str(len(FRAMES)), "-sc_threshold", "0", "-movflags", "+faststart", str(target),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for run in range(1, REPEATS+1):
            for i, frame in enumerate(FRAMES):
                image = base.copy()
                for col, name in enumerate(("forward", "rebuilt")):
                    image.paste(pixels(shown[name][i], 3), (960*col, 300))
                overlay = ImageDraw.Draw(image)
                overlay.text((56, 916), f"Frame {frame}    /    {FRAMES[-1]}", font=counter, fill="#f7f9fc", anchor="lm")
                overlay.text((1864, 916), f"Pass {run} of {REPEATS}", font=counter, fill="#d6e2ec", anchor="rm")
                end = 56 + round((1864-56)*i/(len(FRAMES)-1))
                overlay.line((56, 991, end, 991), fill="#a5e1dc", width=5)
                encoder.stdin.write(image.tobytes())
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg failed while encoding the two-method comparison.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out", type=Path, help="Fresh output filenames, defaulting to the input directory")
    p.add_argument("--fps", type=float, default=24, choices=[24])
    args = p.parse_args()
    out = args.out or args.input
    if any((out / name).exists() for name in FILES):
        p.error("Previous results exist. Give a fresh --out directory.")
    shown = {name: np.stack([display(f[..., :3].astype(np.float64)) for f in load_frames(args.input / f"{name}.npz")])
             for name in PANELS}
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        staged = Path(tmp)
        sheet(shown, False).save(staged / FILES[0])
        sheet(shown, True).save(staged / FILES[1])
        large_video(staged / FILES[2], shown)
        for name in FILES:
            (staged / name).rename(out / name)
            print(name, (out / name).stat().st_size)


if __name__ == "__main__":
    main()
