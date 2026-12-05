"""Re-evaluate all eight outcomes using archived lossless residuals."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

import numpy as np
import visuals

here=Path(__file__).resolve().parent
folder=here/"evidence"
tasks=here.parent
ref=tasks/"t171-shot-comparison/evidence"
sys.path.insert(0,str(ref.parent))
from verify import probe
def read(path):
    return json.loads(path.read_bytes())
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def stats(values):
    return dict(samples=values,median=median(values),minimum=min(values),maximum=max(values),
                wins_inverse=sum(x>0 for x in values))

def run():
    rows,opt=visuals.records(folder)
    cpu=read(tasks/"t170-endpoint-query-cost/evidence/SCORE.json")
    assert cpu["status"]=="pass" and cpu["outputs"]==216
    assert opt==min(("B","F"),key=lambda k:cpu["first"]["routes"][k]["total"]["median"])
    start=read(folder/"START.json")
    assert start["inputs"]==read(ref/"SOURCE.json")["files"]
    assert start["order"]==[v["route"] for v in rows]
    events=digest(tasks/"t161-late-burn-duration/evidence/first-debit.bin")
    mat=read(tasks/"t164-heldout-burn-duration/evidence/heldout-36.json")["state"]["burn_obj"]["sha256"]
    replay=read(ref/"ordinary.json")
    end=replay["frames"][-1]["state_sha256"]
    assert digest(ref/"delivery.mp4")==replay["movie_sha256"]
    with np.load(ref/"ordinary.npz") as f:
        raw=f["rgba"]
    base=visuals.checked(raw,replay)
    checks=[]
    for i,row in enumerate(rows,1):
        assert not row["audit"] and row["arm"]=="rebuilt"
        assert row["terminal_sha256"]==end
        assert row["recovery"]["events_sha256"]==events and row["recovery"]["material_sha256"]==mat
        assert abs(sum(row[k+"_s"] for k in ("setup","prefix","to141","shot","encode"))-row["total_s"])<1e-6
        assert all(f["dispatches"]>=1 and f["state_sha256"] is None for f in row["frames"])
        pixels=raw
        path=folder/f"trial{i}-xor.npz"
        if path.exists():
            with np.load(path) as f:
                pixels=(raw.view("<u2") ^ f["xor"]).view("<f2")
        rgb=visuals.checked(pixels,row)
        gap=np.abs(rgb.astype(np.int16)-base).max(axis=-1)
        identical=row["movie_sha256"]==replay["movie_sha256"]
        if not identical:
            assert digest(folder/f"trial{i}.mp4")==row["movie_sha256"]
        checks.append(dict(route=row["route"],total_s=row["total_s"],recovery_ms=1000*row["invert_s"],
                           same_mp4=identical,raw_changed=int(np.any(pixels!=raw,axis=-1).sum()),
                           display_changed=int((gap>0).sum()),max_code=int(gap.max())))
    elapsed=visuals.paired_savings(rows,"total_s",1)
    rec=visuals.paired_savings(rows,"invert_s",1000)
    return dict(ordinary=opt,checks=checks,ordinary_minus_inverse_s=stats(elapsed),
                ordinary_minus_inverse_recovery_ms=stats(rec),
                ordinary_minus_inverse_rest_s=stats([a-b/1000 for a,b in zip(elapsed,rec)]),
                exact_mp4=sum(k["same_mp4"] for k in checks),
                comparison=probe(folder/"matched-recovery.mp4",81))

if __name__=="__main__":
    score=run()
    name=folder/"SCORE.json"
    if "--write" in sys.argv:
        with name.open("x") as f:
            json.dump(score,f,indent=2)
    else:
        assert score==read(name)
    print(json.dumps(score,indent=2))
