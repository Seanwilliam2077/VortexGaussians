"""Count cumulative fuel exhaustion in the 399 archived T173 material atlases.

Run with Python, NumPy, Pillow, ReportLab and FFmpeg. No native solver is called.
The first exhaustion is the first observed frame with a positive count in each arm.
"""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import reportlab

from audit import ARMS, FRAMES, rows


HERE = Path(__file__).resolve().parent
COLORS = {"rebuilt": "#006692", "forward": "#b14607"}
INK = "#1c3143"
LEFT, RIGHT = 162, 1139
TOP, BASE = 153, 496
MID, RADIUS = 765, 137
FILES = ("exhaustion.png", "exhaustion.csv", "exhaustion.mp4")


def count(folder):
    summary = json.loads((folder / "PHYSICAL_SCORE.json").read_bytes())
    assert summary["status"] == "pass" and summary["verified_atlases"] == len(FRAMES)*len(ARMS)
    counts = {}
    original, eligible = [], None
    for name in ARMS:
        ledger = rows(name, folder)
        words = np.zeros(ledger[0]["atlas"]["shape"], dtype="<u2")
        prior = np.zeros(words.shape[:-1], dtype=bool)
        curve = []
        with gzip.open(folder / f"{name}-atlas.gz", "rb") as stream:
            for i, row in enumerate(ledger):
                delta = np.frombuffer(stream.read(words.nbytes), dtype="<u2")
                words ^= delta.reshape(words.shape)
                digest = hashlib.sha256(words.tobytes()).hexdigest()
                assert digest == row["atlas"]["sha256"]
                if name == "ordinary":
                    original.append(digest)
                if name == "rebuilt":
                    assert digest == original[i]
                state = words.view("<f2")
                mask = state[...,2] > .5
                if eligible is None:
                    eligible = mask.copy()
                assert np.array_equal(eligible,mask) and np.isfinite(state[...,0]).all()
                empty = mask & (state[...,0] <= 0)
                # A frame's count is cumulative only if earlier exhausted sites remain exhausted.
                assert not np.any(prior & ~empty)
                prior = empty
                curve.append(int(empty.sum()))
            assert not stream.read(1)
        first = FRAMES[next(i for i, n in enumerate(curve) if n)]
        assert first == summary["arms"][name]["exhausted_first"]
        assert curve[-1] == summary["arms"][name]["exhausted_final"]
        counts[name] = curve
    assert counts["ordinary"] == counts["rebuilt"]
    counts["gap"] = [b-f for b,f in zip(counts["rebuilt"],counts["forward"])]
    return counts, int(eligible.sum())


def label(draw, xy, text, size=38, color=INK, anchor="lm", bold=False):
    filename = "VeraBd.ttf" if bold else "Vera.ttf"
    font = ImageFont.truetype(str(Path(reportlab.__file__).parent/"fonts"/filename), size)
    draw.text(xy, text, font=font, fill=color, anchor=anchor)


def x(frame):
    return round(LEFT + (frame-FRAMES[0])*(RIGHT-LEFT)/(FRAMES[-1]-FRAMES[0]))


def y(value):
    return round(BASE - value*(BASE-TOP)/8000)


def y_diff(gap):
    return round(MID - gap*RADIUS/400)


def signed(value):
    return ("+" if value>0 else "−" if value<0 else "") + str(abs(value))


def chart(counts):
    assert max(max(counts[n]) for n in ARMS) <= 8000 and max(map(abs,counts["gap"])) <= 400
    image = Image.new("RGB",(1200,1030),"white")
    d = ImageDraw.Draw(image)
    label(d,(17,33),"Cumulative exhausted texels",43,bold=True)
    for start, name, title in ((19,"rebuilt","Rebuilt = full replay"),(644,"forward","Forward edit")):
        d.line((start,92,start+68,92),fill=COLORS[name],width=8)
        if name=="forward":
            d.line((start+30,92,start+41,92),fill="white",width=8)
        label(d,(start+86,92),title)
    for val in (0,4000,8000):
        d.line((LEFT,y(val),RIGHT,y(val)),width=3,fill="#bac7d2" if val==0 else "#e2e9ee")
        label(d,(LEFT-14,y(val)),f"{val:,}",anchor="rm")
    label(d,(LEFT+30,227),"First exhaustion",38)
    for name in ("rebuilt","forward"):
        series = counts[name]
        curve = [(x(f),y(v)) for f,v in zip(FRAMES,series)]
        color = COLORS[name]
        if name=="rebuilt":
            d.line(curve,fill=color,width=8,joint="curve")
        else:
            for j in range(0,len(curve)-1,5):
                d.line(curve[j:j+4],fill=color,width=8,joint="curve")
        first = next(i for i,n in enumerate(series) if n)
        px, py = curve[first]
        label(d,(px,285),str(FRAMES[first]),40,color,"mm",True)
        d.line((px,313,px,py-13),fill=color,width=4)
        d.ellipse((px-11,py-11,px+11,py+11),fill=color)
    label(d,(17,569),"Count difference (rebuilt − forward)",42,bold=True)
    for val in (-400,0,400):
        d.line((LEFT,y_diff(val),RIGHT,y_diff(val)),width=3,fill="#95a6b5" if val==0 else "#e2e9ee")
        label(d,(LEFT-14,y_diff(val)),signed(val),anchor="rm")
    curve = [(x(f),y_diff(v)) for f,v in zip(FRAMES,counts["gap"])]
    for i in range(1,len(curve)):
        d.line((curve[i-1],curve[i]),width=8,
               fill=COLORS["rebuilt" if counts["gap"][i]>=0 else "forward"])
    for f in (36,67,100,128,168):
        d.line((x(f), MID+RADIUS, x(f), MID+RADIUS+8), fill=INK,width=3)
        label(d,(x(f),944),str(f),anchor="mm")
    label(d,((LEFT+RIGHT)//2,997),"Simulation frame",anchor="mm")
    return image


def video(path, static, counts, eligible):
    base = Image.new("RGB",(1920,1080),"white")
    base.paste(static,(21,25))
    d = ImageDraw.Draw(base)
    d.rectangle((1254,0,1919,1079), fill="#f1f5f7")
    label(d,(1312,76),"Burn duration",46,bold=True)
    label(d,(1312,151),"10 s to 1.6 s",42)
    label(d,(1312,254),f"{eligible:,} eligible texels",35)
    for center, text in ((427,"Rebuilt = full replay"),(606,"Forward edit"),(785,"Rebuilt − forward")):
        label(d,(1312,center),text,37)
    label(d,(1312,994),"24 fps   ·   Frames 36–168",35)
    cmd = ["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size","1920x1080",
           "-framerate","24","-i","pipe:0","-an","-pix_fmt","yuv420p","-c:v","libx264",
           "-crf","13","-threads","2","-movflags","+faststart",str(path)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as ff:
        for i,frame in enumerate(FRAMES):
            shot = base.copy()
            draw = ImageDraw.Draw(shot)
            px = x(frame)+21
            cursor_top = min(330,y(max(counts["rebuilt"][i],counts["forward"][i])))
            for lower,upper in ((cursor_top,BASE),(MID-RADIUS,MID+RADIUS)):
                draw.line((px,lower+25,px,upper+25),width=3,fill="#606f7c")
            label(draw,(1312,326),f"Frame {frame}",48,bold=True)
            for k, name in enumerate(("rebuilt","forward","gap")):
                value = counts[name][i]
                color = COLORS.get(name,INK)
                py = (y_diff(value) if name=="gap" else y(value))+25
                draw.ellipse((px-11,py-11,px+11,py+11),fill=color,outline="white",width=3)
                text = signed(value) if name=="gap" else f"{value:,}"
                label(draw,(1312,495+k*179),text,56,color,bold=True)
            ff.stdin.write(shot.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError("Video encoding failed.")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--input",type=Path,default=HERE/"evidence")
    args.add_argument("--out",type=Path)
    options = args.parse_args()
    out = options.out or options.input
    if any((out/name).exists() for name in FILES):
        args.error("Choose a fresh output directory.")
    counts, eligible = count(options.input)
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        staged = Path(tmp)
        with (staged/"exhaustion.csv").open("w",encoding="utf8",newline="") as f:
            table = csv.writer(f,lineterminator="\n")
            table.writerow(["frame","eligible_texels",*(n+"_exhausted" for n in ARMS),"rebuilt_minus_forward"])
            for i,frame in enumerate(FRAMES):
                table.writerow([frame,eligible,*(counts[k][i] for k in (*ARMS,"gap"))])
        static = chart(counts)
        static.save(staged/"exhaustion.png",dpi=(360,360))
        video(staged/"exhaustion.mp4",static,counts,eligible)
        for name in FILES:
            (staged/name).rename(out/name)
            print(name,(out/name).stat().st_size)


if __name__ == "__main__":
    main()
