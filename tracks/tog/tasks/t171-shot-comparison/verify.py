"""Verify archived captures, dispatches, per-frame comparisons and delivery timing."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess

import compare
import numpy as np

HERE = Path(__file__).resolve().parent

def sha(data):
    return hashlib.sha256(data).hexdigest()

def probe(movie,n):
    args = ["ffprobe","-v","error","-count_frames","-select_streams","v:0",
            "-show_entries","stream=r_frame_rate,nb_read_frames,width,height","-of","json",str(movie)]
    stream = json.loads(subprocess.check_output(args))["streams"][0]
    assert stream["r_frame_rate"]=="24/1" and int(stream["nb_read_frames"])==n
    return dict(**stream,sha256=sha(movie.read_bytes()))

def verify(folder):
    def get(name):
        return json.loads((folder/(name+".json")).read_bytes())
    score = get("SCORE")
    records = {}
    arrays = {}
    rgb = {}
    for arm in compare.PANELS:
        a = arrays[arm] = compare.load_frames(folder/(arm+".npz"))
        rgb[arm] = compare.display(a[...,:3].astype(float))
        assert [sha(p.tobytes()) for p in rgb[arm]] == get("BROWSER")[arm]
        r = records[arm] = get(arm)
        assert r["audit"] and sha(a.tobytes()) == r["rgba_sha256"]
        assert [x["frame"] for x in r["frames"]] == list(range(142,169))
        assert [x["frame"] for x in r["frames"] if x["full_reference"]] == [144,156,168]
        for pixels,item in zip(a,r["frames"]):
            assert sha(pixels.tobytes())==item["pixel_sha256"] and item["dispatches"]>=1
    assert set(score["pairs"])=={"forward_vs_rebuilt","forward_vs_ordinary","rebuilt_vs_ordinary"}
    assert score["sources_rgba_sha256"]=={k:row["rgba_sha256"] for k,row in records.items()}
    with compare.Image.open(folder/"loop.png") as im:
        assert im.n_frames==27
        for i in range(27):
            im.seek(i)
            pixels=np.asarray(im.convert("RGB"))
            assert abs(im.info["duration"]-1000/24)<.02
            for x,key in zip([16,352,688],compare.PANELS):
                assert np.array_equal(pixels[47:227,x:x+320],rgb[key][i])
    for key,value in score["pairs"].items():
        a,b = key.split("_vs_")
        assert compare.compare_pair(arrays[a],arrays[b],rgb[a],rgb[b]) == value
    r,o = records["rebuilt"],records["ordinary"]
    def states(rec):
        return [x["state_sha256"] for x in rec["frames"]]
    assert states(r)==states(o) and all(states(r))
    assert r["movie_sha256"]==o["movie_sha256"]
    with np.load(folder/"warmup.npz") as f:
        warm = f["rgba"]
    first = HERE/"first-attempt"
    old = json.loads((first/"RENDER.json").read_bytes())
    assert sha(warm.tobytes()) == get("RENDER")["pixel_sha256"]
    assert old["state_sha256"] == get("RENDER")["state_sha256"] == states(r)[-1]
    warm_rgb = compare.display(warm[..., :3].astype(float))
    warmup = dict(
        first_to_second_rgba_equal=old["pixel_sha256"]==sha(warm.tobytes()),
        first_to_second_rgb8_equal=np.array_equal(warm_rgb,np.asarray(compare.Image.open(first/"warmup-display.png"))),
        second_to_capture_rgba_equal=warm.tobytes()==arrays["rebuilt"][-1].tobytes(),
        second_to_capture_rgb8_equal=np.array_equal(warm_rgb,rgb["rebuilt"][-1]))

    movies = {name:probe(folder/name,n) for name,n in
              [("comparison.mp4",81),("forward-vs-rebuilt.mp4",135),("delivery.mp4",27),("detail-zh.mp4",324)]}
    assert movies["comparison.mp4"]["sha256"]==score["video"]["sha256"]
    assert movies["delivery.mp4"]["sha256"]==o["movie_sha256"]
    source = get("SOURCE")
    prep = sum(source[k] for k in ("hook_body_s","readback_s","persist_s"))
    pairs, checks, details = [], [], []
    def difference(a,b):
        d=np.abs(a.astype(np.int16)-b).max(axis=-1)
        return dict(pixel_frames=int((d>0).sum()),max_code=int(d.max()))
    def decoded(path):
        data=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-f","rawvideo",
                                      "-pix_fmt","rgb24","pipe:1"])
        return np.frombuffer(data,dtype="u1").reshape(27,180,320,3)
    refmovie=decoded(folder/"delivery.mp4")
    for i,order in enumerate(["RO","OR","OR","RO"]):
        block = {}
        for pos,k in enumerate(order):
            name="trial"+str(i*2+pos+1)
            trial = get(name)
            assert trial["arm"] == dict(R="rebuilt",O="ordinary")[k] and not trial["audit"]
            assert trial["terminal_sha256"]==states(o)[-1]
            raw=arrays["ordinary"]
            delta=folder/(name+"-xor.npz")
            if delta.exists():
                with np.load(delta) as f:
                    raw=(raw.view("<u2")^f["xor"]).view("<f2")
            assert sha(raw.tobytes())==trial["rgba_sha256"]
            assert [(x["frame"],x["pixel_sha256"]) for x in trial["frames"]]==[(j,sha(p.tobytes())) for j,p in enumerate(raw,142)]
            shown=compare.display(raw[...,:3].astype(float))
            equal=trial["movie_sha256"]==o["movie_sha256"]
            movie=folder/("delivery.mp4" if equal else name+".mp4")
            assert sha(movie.read_bytes())==trial["movie_sha256"]
            checks.append(dict(name=name,arm=trial["arm"],exact_mp4=equal,exact_raw=trial["rgba_sha256"]==o["rgba_sha256"],
                raw_pixels=int(np.any(raw.view("<u2")!=arrays["ordinary"].view("<u2"),axis=-1).sum()),
                raw_max=float(np.abs(raw.astype(float)-arrays["ordinary"]).max()),
                display=difference(shown,rgb["ordinary"]),decoded=difference(refmovie,decoded(movie))))
            assert all(x["dispatches"]>=1 and x["state_sha256"] is None for x in trial["frames"])
            assert abs(sum(trial[x+"_s"] for x in ("setup","prefix","to141","shot","encode"))-trial["total_s"])<1e-6
            block[k]=trial
            detail = {k:trial[k] for k in ("arm","setup_s","prefix_s","load_s","invert_s","to141_s","shot_s","encode_s","total_s")}
            for field in ("advance_s","readback_s","transfer_render_s","render_s"):
                detail[field]=sum(it[field] for it in trial["frames"])
            details.append(detail)
        a,b = block["R"]["total_s"],block["O"]["total_s"]
        d = b-a
        pairs.append(dict(order=order,rebuilt_s=a,ordinary_s=b,saved_s=d,saved_pct=100*d/b,
                          prefix_saved_s=block["O"]["prefix_s"]-block["R"]["prefix_s"],
                          storage_charged_s=d-prep,storage_charged_pct=100*(d-prep)/b))
    return dict(pairs=pairs,medians={k:median(x[k] for x in pairs) for k in pairs[0] if k!="order"},
                checkpoint_increment_estimate_s=prep,movies=movies,warmup=warmup,
                same_rendered_state_hashes=27,matched_timed_deliveries=sum(x["exact_mp4"] for x in checks),
                comparisons_to_audited_replay=checks,stages=details)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir",type=Path,default=HERE/"evidence")
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    result=verify(args.dir)
    path=args.dir/"DELIVERY.json"
    if args.write:
        path.write_text(json.dumps(result,indent=2)+"\n")
    else:
        assert result==json.loads(path.read_bytes())
    print(json.dumps(result,indent=2))
