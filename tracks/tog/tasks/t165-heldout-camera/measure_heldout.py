"""Recheck the held-out native emission and composite at the registered exposure."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "t162-postburn-original-camera"))
from measure import WEIGHTS, display, read


def compare(directory):
    receipt = json.loads((directory / "RESULT.json").read_bytes())
    exit_info = json.loads((directory / "EXIT.json").read_bytes())
    assert receipt["status"] == "complete" and exit_info["exit"] == 0 and exit_info["elapsed_wall_s"] <= 660
    assert receipt["settings"] == dict(size=[320, 180], seed=0, final=True, samples=1, motion_blur=False)
    arms = ("ten", "heldout")
    assert all(receipt["arms"][arm]["composite_classic_dispatches"] >= 1 for arm in arms)
    sheet = Image.new("RGB", (640, 412), (26, 27, 30))
    labels = ImageDraw.Draw(sheet)
    measurements = {}
    for row, kind in enumerate(("composite", "emission")):
        original, edited = [read(directory, arm, kind) for arm in arms]
        rgb = [p[..., :3].astype(np.float64) for p in (original, edited)]
        shown = [display(p) for p in rgb]
        raw = rgb[1] - rgb[0]
        lum = raw @ WEIGHTS
        codes = np.abs(shown[1].astype(np.int16) - shown[0].astype(np.int16)).max(axis=-1)
        measurements[kind] = dict(
            raw_rgba_equal=original.tobytes() == edited.tobytes(),
            changed_rgb_pixels=int(np.count_nonzero((raw != 0).any(axis=-1))),
            max_abs_rgb=float(abs(raw).max()),
            sum_abs_rgb=float(abs(raw).sum()),
            sum_abs_luminance=float(abs(lum).sum()),
            signed_luminance_heldout_minus_ten=float(lum.sum()),
            max_display_channel_delta=int(codes.max()),
            displayed_pixels={str(k): int(np.count_nonzero(codes >= k)) for k in (1, 4, 16)},
        )
        for col, (title, image) in enumerate(zip(("10 s source", "7.5 s late edit"), shown)):
            x, y = col * 320, row * 206
            labels.text((x + 8, y + 6), f"{kind.capitalize()}    {title}", fill="white")
            sheet.paste(Image.fromarray(image), (x, y + 26))
    return measurements, sheet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "evidence")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    results, sheet = compare(args.out)
    score_path = args.out / "SCORE.json"
    image_path = args.out / "heldout-camera.png"
    if args.write:
        score_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
        sheet.save(image_path)
    else:
        assert json.loads(score_path.read_bytes()) == results
        with Image.open(image_path) as reference:
            assert np.array_equal(reference, sheet)
    print(json.dumps(results, indent=2))
