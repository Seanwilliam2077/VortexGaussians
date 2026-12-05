"""CPU prediction from 10-second endpoints, before any new native simulation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
T = HERE.parent
SOURCE = T/"t160-burning-plateau/evidence"
DATA = T/"t166-first-debit-inversion/evidence"
sys.path.insert(0,str(T/"t170-endpoint-query-cost"))
import endpoint
sys.path.insert(0,str(T/"t167-duration-window"))
import rates

DURATION = 1.6
RATE = np.float32(1/DURATION)
require = endpoint.require


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def digest(obj):
    return sha(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode())


def read(path):
    return json.loads(path.read_bytes())


def save(path,obj):
    path.write_bytes((json.dumps(obj,indent=2,allow_nan=False)+"\n").encode())


def target():
    scene = read(SOURCE/"extended-scene.json")
    scene["sections"]["spread"]["burn_time"] = DURATION
    return scene


def check_native(src):
    meta=read(SOURCE/"extended.json")
    pin=subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip()
    require(pin==meta["pin"] and not subprocess.check_output(["git","-C",str(src),"status","--porcelain"]),
            "Changed native source")
    lines = (src/"blackbody/scene/params.py").read_text(encoding="utf8").splitlines()
    solver = (src/"blackbody/engine/solver.py").read_text(encoding="utf8")
    require(any("'burn_time', 'Burn time', 3.0, 0.1, 60.0" in line for line in lines)
            and 0.1<=DURATION<=60 and "1.0 / max(sp.burn_time, 1e-3)" in solver, "Changed rate")
    sys.path.insert(0,str(src))
    from blackbody.scene.presets import make
    scene=make("curtain_fire",fps=24)
    scene.data["spread"].update(catch_time=.35,burn_time=10.)
    require(digest(scene.to_dict())==meta["edited_scene"], "Wrong source scene")
    features=scene.features()
    scene.data["spread"]["burn_time"]=DURATION
    require(features==scene.features() and digest(scene.to_dict())==digest(target())
            and not scene.colliders_animated(), "Changed coupling")
    for i in range(1,169):
        require(np.float32(1/max(scene.solver_params(i).spread.burn_time,1e-3))==RATE, "Unexpected rate")
    return dict(pin=pin,signature=scene.sim_signature(True,fit=(176,3)),scene=digest(target()),
                duration_range=[.1,60.],features=features)


def forecast(initial,terminal,dt):
    exported = read(DATA/"PREDICTION.json")
    require(sha(initial)==exported["source_export"]["initial_sha256"]
            and sha(terminal)==exported["source_export"]["endpoint_sha256"]
            and sha(dt)==exported["schedule_sha256"],"Source input mismatch")
    events,_ = endpoint.infer(np.ascontiguousarray(initial[...,0]),terminal,dt,"B")
    first = events["first"].astype(int)
    sites = events["texel"]
    x = events["fuel"].view("<f2").astype(float)
    clock = dt.astype(float)
    window = rates.window(clock,x,first,sites)
    saved = read(T/"t167-duration-window/SCORE.json")
    require(sha(events)==saved["source_event_sha256"] and window==saved["per_site"],"Wrong window")
    limit=window["last_admitted"]["uploaded_rate"]
    require(float(RATE)<=limit<float(np.float32(1/(DURATION-.1))), "Wrong tenth")
    def reserve(values, deplete):
        lower = values.copy()
        for k,h in enumerate(clock):
            debit = np.nextafter(lower-max(float(RATE),rates.SOURCE_RATE)*h-2**-10-2**-20,-np.inf)
            lower = np.where(deplete<=k,debit,lower)
        return lower
    lower = reserve(x,first)
    uniform = reserve(np.array([.75]),np.array([0]))[0]
    i = np.argmin(lower)
    result=dict(status="bound_failed",duration=DURATION,rate=float(RATE),rate_word=f"{RATE.view('<u4'):08x}",
                scene=digest(target()),window=window,per_site_minimum=float(lower[i]),uniform_lower=float(uniform),
                threshold=rates.THRESHOLD,limiting_site=int(sites[i]),events=sha(events),schedule=sha(dt))
    if not uniform<=rates.THRESHOLD<lower[i]:
        return result,None
    atlas,ambiguous = endpoint.debits.materialize(terminal,events,dt,len(dt),RATE,"rtz")
    observed=atlas.reshape(-1,4)[sites,0].astype(float)
    result.update(ambiguous_group_debits=ambiguous,min_active_fuel=float(observed.min()),
                  bound_violations=int(np.count_nonzero(observed<lower)),status="replay_failed")
    if ambiguous or result["bound_violations"]:
        return result,None
    physical=read(SOURCE/"extended-36.json")
    physical["state"]["burn_obj"]["sha256"]=sha(atlas)
    result.update(status="sealed",physical=physical,physical_sha256=digest(physical),atlas_sha256=sha(atlas))
    return result,atlas


def public():
    with np.load(DATA/"endpoints.npz",allow_pickle=False) as f:
        return forecast(f["initial"],f["terminal"],f["dt"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seal",type=Path,metavar="NATIVE")
    args=p.parse_args()
    folder=HERE/"forecast"
    if args.seal:
        folder.mkdir(exist_ok=False)
        save(folder/"NATIVE.json",check_native(args.seal.resolve()))
    result,atlas=public()
    if args.seal:
        save(folder/"PREDICTION.json",result)
        if atlas is not None:
            np.savez_compressed(folder/"atlas.npz",atlas=atlas)
    else:
        require(read(folder/"PREDICTION.json")==result,"Changed forecast")
        if atlas is not None:
            with np.load(folder/"atlas.npz",allow_pickle=False) as f:
                require(sha(f["atlas"])==sha(atlas),"Changed material")
    print({k:v for k,v in result.items() if k not in ("physical","window")})
