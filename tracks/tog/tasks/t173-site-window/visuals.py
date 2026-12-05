"""Show the admitted 1.6 s shot using the same color transform, frames and crop as T171."""
import argparse
import hashlib
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "t171-shot-comparison"))
from compare import FRAMES, PANELS, compare_pair, display, face, load_frames
from stills import palette, pixels, sheet
import player


FILES = ("comparison-stills.png", "display-difference.png", "detail-168.png",
         "comparison.mp4", "detail.mp4", "viewer.html", "IMAGE_SCORE.json")
TITLE = "Curtain burn duration   10 s → 1.6 s"


def comparison(folder, scene):
    raw, shown, hashes = {}, {}, {}
    for name in PANELS:
        rgba = load_frames(folder / f"{name}.npz")
        hashes[name] = hashlib.sha256(rgba.tobytes()).hexdigest()
        receipt = json.loads((folder / f"{name}.json").read_bytes())
        assert receipt["arm"] == name and receipt["duration"] == 1.6 and receipt["scene"] == scene
        assert receipt["rgba_sha256"] == hashes[name]
        assert [r["frame"] for r in receipt["frames"]] == list(FRAMES)
        for frame, record in zip(rgba, receipt["frames"]):
            assert hashlib.sha256(frame.tobytes()).hexdigest() == record["pixel_sha256"]
        raw[name] = rgba
        shown[name] = np.stack([display(im[..., :3].astype(np.float64)) for im in rgba])
    pairs = {}
    for a, b in combinations(PANELS, 2):
        pairs[f"{a}_vs_{b}"] = compare_pair(raw[a], raw[b], shown[a], shown[b])
    score = {"schema": "t173-camera-images-v1", "target_duration_seconds": 1.6, "fps": 24,
             "first_frame": FRAMES.start, "last_frame": FRAMES[-1], "sources_rgba_sha256": hashes,
             "rebuilt_equals_ordinary_rgba": pairs["rebuilt_vs_ordinary"]["aggregate"]["raw_rgba_equal"],
             "pixel_counts": "Each of 27 complete frames counted once before compression.",
             "pairs": pairs}
    return shown, score


def counts(score, heat):
    name = "forward_vs_rebuilt" if heat else "rebuilt_vs_ordinary"
    pair = "A vs B" if heat else "B vs C"
    stats = score["pairs"][name]["aggregate"]
    return (f"{pair}   ·   Pixels with unequal RGB over 27 full frames   ·   "
            f"Linear {stats['changed_rgb_pixel_frames']:,}   ·   Displayed {stats['displayed_pixel_frames']['1']:,}"
            f"   ·   Total {stats['pixel_frames']:,}")


def full_sheet(shown, score, heat):
    # Retain the existing fixed-frame sheet, replacing the entire caption above the plot area.
    result = sheet(shown, heat)
    draw = ImageDraw.Draw(result)
    draw.rectangle((0, 0, result.width-1, 144), fill="white")
    text = TITLE + ("    ·    Max |A − B| in 8-bit sRGB, clipped at 32" if heat else "")
    draw.text((32,51), text, font=face(44,True), fill="#172633", anchor="lm")
    draw.text((32,103), counts(score,heat), font=face(31), fill="#425970", anchor="lm")
    for col, ((title, _), x) in enumerate(zip(PANELS.values(), (280,944,1608))):
        if heat and col==2:
            continue
        draw.rectangle((x,151,x+639,208),fill="white")
        draw.text((x,180),f"{'ABC'[col]}   {title}",font=face(35,True),fill="#172633",anchor="lm")
    return result


def board(score, cropped, heat):
    size = (1920,1080) if cropped else (2048,672)
    xs = (64,672,1280) if cropped else (32,704,1376)
    base = Image.new("RGB",size,"#111920")
    d = ImageDraw.Draw(base)
    d.text((xs[0],55),TITLE,font=face(40,True),anchor="lm",fill="#f7f9fc")
    d.line((xs[0],98,size[0]-xs[0],98),fill="#445461",width=2)
    for k, (title, note) in enumerate(PANELS.values()):
        x=xs[k]
        label=f"{'ABC'[k]}   {title}"
        if heat and k==2:
            label="Max |A − B|   ·   8-bit sRGB"
            d.text((x,190),"0",font=face(26),anchor="lm",fill="#f7f9fc")
            for j,c in enumerate(palette()):
                d.rectangle((x+36+j*13,178,x+48+j*13,201), fill=tuple(map(int,c)))
            d.text((x+480,190),"≥ 32",font=face(26),anchor="lm",fill="#f7f9fc")
        else:
            d.text((x,186),note,font=face(28),anchor="lm",fill="#c2ceda")
        d.text((x,138),label,font=face(35,True),anchor="lm",fill="#f7f9fc")
    d.text((size[0]//2,1012 if cropped else 623),counts(score,heat),font=face(29),
           anchor="mm",fill="#badddc")
    return base,xs


def frames(shown, score, cropped, still_path):
    view = "Center 144 × 180" if cropped else "Full frame"
    delta = np.abs(shown["forward"].astype(np.int16)-shown["rebuilt"].astype(np.int16)).max(axis=-1)
    heat_frames = palette()[np.minimum(delta,32)]
    counter = face(28)
    for heat in ([False,True] if cropped else [False]):
        base,xs = board(score,cropped,heat)
        arrays = list(shown.values())
        if heat:
            arrays[2] = heat_frames
        for repeat in range(1,4):
            for i,frame in enumerate(FRAMES):
                im = base.copy()
                for x, array in zip(xs,arrays):
                    rgb = array[i,:,88:232] if cropped else array[i]
                    im.paste(pixels(rgb,4 if cropped else 2), (x,230 if cropped else 216))
                corner = (im.width-xs[0],55)
                if cropped and heat and frame==168 and repeat==1:
                    still = im.copy()
                    ImageDraw.Draw(still).text(corner,f"{view}   ·   Frame 168",font=counter,anchor="rm",fill="white")
                    still.save(still_path)
                stamp = f"{view}    ·    24 fps    ·    Pass {repeat} of 3    ·    Frame {frame} / 168"
                ImageDraw.Draw(im).text(corner,stamp,font=counter,anchor="rm",fill="white")
                yield im


def movie(output, shown, score, cropped):
    size = "1920x1080" if cropped else "2048x672"
    cmd = ["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24",
           "-video_size",size,"-framerate","24","-i","pipe:0","-an",
           "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p","-colorspace","bt709",
           "-color_primaries","bt709","-color_trc","iec61966-2-1","-c:v","libx264","-preset","medium",
           "-crf","11","-threads","2","-g","27","-sc_threshold","0","-movflags","+faststart",str(output)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as ff:
        for im in frames(shown,score,cropped,output.parent/"detail-168.png"):
            ff.stdin.write(im.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError("FFmpeg failed to encode the native cut.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,default=HERE/"evidence")
    parser.add_argument("--out",type=Path,help="Defaults to the input directory")
    args = parser.parse_args()
    forecast = json.loads((HERE/"forecast/PREDICTION.json").read_bytes())
    if forecast["status"]!="sealed" or forecast["duration"]!=1.6:
        parser.error("The 1.6 s edit requires an admitted, sealed forecast.")
    out = args.out or args.input
    if any((out/name).exists() for name in FILES):
        parser.error("Previous results exist. Give a fresh --out directory.")
    outcome = json.loads((args.input/"EXIT.json").read_bytes())
    if outcome["status"] != "complete":
        parser.error("The native 1.6 s comparison must complete first.")
    shown, score = comparison(args.input, forecast["scene"])
    out.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=out) as tmp:
        staged = Path(tmp)
        full_sheet(shown,score,False).save(staged/"comparison-stills.png")
        full_sheet(shown,score,True).save(staged/"display-difference.png")
        movie(staged/"comparison.mp4",shown,score,False)
        movie(staged/"detail.mp4",shown,score,True)
        payload, _ = player.pack(args.input)
        assert "7.5 秒" in player.PAGE
        page = player.PAGE.replace("7.5 秒","1.6 秒").replace("__PAYLOAD__",json.dumps(payload,separators=(",",":")))
        (staged/"viewer.html").write_bytes(page.encode("utf8"))
        (staged/"IMAGE_SCORE.json").write_bytes((json.dumps(score,indent=2,allow_nan=False)+"\n").encode())
        for name in FILES:
            (staged/name).rename(out/name)
            print(name,(out/name).stat().st_size)
    if (out/"viewer.html").stat().st_size > 5*1024**2:
        print("Viewer exceeds 5 MiB. Keep the generated HTML out of Git.")


if __name__ == "__main__":
    main()
