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
        r = records[arm] = get(arm)
        assert r["audit"] and sha(a.tobytes()) == r["rgba_sha256"]
        assert [x["frame"] for x in r["frames"]] == list(range(142,169))
        assert [x["frame"] for x in r["frames"] if x["full_reference"]] == [144,156,168]
        for pixels,item in zip(a,r["frames"]):
            assert sha(pixels.tobytes())==item["pixel_sha256"] and item["dispatches"]>=1
    for key,value in score["pairs"].items():
        a,b = key.split("_vs_")
        assert compare.compare_pair(arrays[a],arrays[b],rgb[a],rgb[b]) == value
    r,o = records["rebuilt"],records["ordinary"]
    def states(rec):
        return [x["state_sha256"] for x in rec["frames"]]
    assert states(r)==states(o) and all(states(r))
    assert r["rgba_sha256"]==o["rgba_sha256"] and r["movie_sha256"]==o["movie_sha256"]
    assert r["frames"][-1]["pixel_sha256"] == get("RENDER")["pixel_sha256"]

    movies = {name:probe(folder/name,n) for name,n in
              [("comparison.mp4",81),("forward-vs-rebuilt.mp4",135),("delivery.mp4",27)]}
    assert movies["delivery.mp4"]["sha256"]==o["movie_sha256"]
    source = get("SOURCE")
    prep = sum(source[k] for k in ("hook_body_s","readback_s","persist_s"))
    pairs = []
    for i,order in enumerate(["RO","OR","OR","RO"]):
        block = {}
        for pos,k in enumerate(order):
            trial = get("trial"+str(i*2+pos+1))
            assert trial["arm"] == dict(R="rebuilt",O="ordinary")[k] and not trial["audit"]
            for field in ("rgba_sha256","movie_sha256"):
                assert trial[field]==o[field]
            assert [(x["frame"],x["pixel_sha256"]) for x in trial["frames"]]==[(x["frame"],x["pixel_sha256"]) for x in o["frames"]]
            assert all(x["dispatches"]>=1 and x["state_sha256"] is None for x in trial["frames"])
            assert abs(sum(trial[x+"_s"] for x in ("setup","prefix","to141","shot","encode"))-trial["total_s"])<1e-6
            block[k]=trial
        a,b = block["R"]["total_s"],block["O"]["total_s"]
        d = b-a
        pairs.append(dict(order=order,rebuilt_s=a,ordinary_s=b,saved_s=d,saved_pct=100*d/b,
                          prefix_saved_s=block["O"]["prefix_s"]-block["R"]["prefix_s"],
                          storage_charged_s=d-prep,storage_charged_pct=100*(d-prep)/b))
    return dict(pairs=pairs,medians={k:median(x[k] for x in pairs) for k in pairs[0] if k!="order"},
                checkpoint_increment_estimate_s=prep,movies=movies,
                same_rendered_state_hashes=27,matched_timed_deliveries=8)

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
