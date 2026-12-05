"""Freeze an unseen burn-duration material trajectory and comparable ordinary shortcuts."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import time
import zlib

import numpy as np

HERE=Path(__file__).resolve().parent
TASKS=HERE.parent
SOURCE=TASKS/"t160-burning-plateau"/"evidence"
EVENTS=TASKS/"t161-late-burn-duration"/"evidence"
MODEL=TASKS/"t163-device-fuel-conversion"
RATE=np.float32(1/7.5)
EVENT=np.dtype([("texel","<u4"),("first","<u2"),("fuel","<u2")])


def read(path):
    return json.loads(path.read_bytes())


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a)).hexdigest()


def file_id(path):
    data=path.read_bytes()
    if path.suffix in (".py",".json",".jsonl"):
        data=data.replace(b"\r\n",b"\n")
    return hashlib.sha256(data).hexdigest()


def hashes(a):
    return dict(atlas=digest(a),fuel=digest(a[...,0]))


def admission():
    s=read(MODEL/"evidence/SCORE.json")
    if s["status"]!="pass" or s["selected"]!="rtz" or s["source"]["rne"]["different_words"]<=0:
        raise ValueError("Historical data do not uniquely identify the registered model")
    src,trg=s["source"]["rtz"],s["target"]["rtz"]
    if src["different_words"] or src["fma_ambiguous"] or trg["different_words"] or trg["fma_ambiguous"] or trg["exact_boundaries"]!=49:
        raise ValueError("Historical exactness precondition failed")
    return s["selected"]


def api():
    spec=importlib.util.spec_from_file_location("qualified_fuel_transfer",MODEL/"recover.py")
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.reconstruct_atlas


def material_stream(folder,arm):
    rows=[json.loads(line) for line in (folder/(arm+".jsonl")).read_bytes().splitlines()]
    prev=None
    with (folder/(arm+"-atlas.zlib")).open("rb") as stream:
        for row in rows:
            if "atlas" not in row:
                continue
            a=row["atlas"]
            if a["dtype"]!="<f2" or a["offset"]!=stream.tell():
                raise ValueError("Unsupported native material encoding")
            raw=np.frombuffer(zlib.decompress(stream.read(a["size"])),np.uint8)
            prev=raw if prev is None else prev^raw
            if digest(prev)!=a["sha256"]:
                raise ValueError("Material identity differs")
            yield row,prev.view("<f2").reshape(a["shape"])
        if stream.read(1):
            raise ValueError("Excess compressed material data")


def final_store(value,model):
    value=np.maximum(value,0)
    result=value.astype("<f2")
    if model=="rtz":
        words=result.view("<u2").copy()
        words[result.astype(value.dtype)>value]-=np.uint16(1)
        result=words.view("<f2")
    return result


def shortcuts(main,events,dts,n):
    active=events[events["first"]<n]
    first=active["first"].astype(int)
    idx=active["texel"]
    x0=active["fuel"].view("<f2").astype("<f4")
    t64=np.zeros(len(idx),dtype="<f8")
    t32=np.zeros(len(idx),dtype="<f4")
    for i,dt in enumerate(dts[:n]):
        t64[first<=i]+=float(dt)
        t32[first<=i]+=dt
    fast=main.reshape(-1,4)[idx,0].astype("<f4")
    values={"elapsed64":x0.astype("<f8")-float(RATE)*t64,
            "elapsed32":x0-RATE*t32, "scaled_depletion":x0-(RATE/np.float32(.1))*(x0-fast)}
    for method,value in values.items():
        for mode in ("rne","rtz"):
            a=main.copy()
            a.reshape(-1,4)[idx,0]=final_store(value,mode)
            yield method+"_"+mode,a


def iterate():
    model=api()
    ep,dp=EVENTS/"first-debit.bin",EVENTS/"dt-f32.bin"
    events=np.fromfile(ep,dtype=EVENT)
    dts=np.fromfile(dp,dtype="<f4")
    if len(dts)!=112 or len(events)!=410:
        raise ValueError("Known 10 s packet changed")
    for n,(record,main) in enumerate(material_stream(SOURCE,"extended")):
        if record["index"]!=n:
            raise ValueError("Sparse primary material or wrong boundary")
        candidate=model(main,ep,dp,n,burn_time=7.5)
        result={"event_replay":candidate,**dict(shortcuts(main,events,dts,n))}
        yield n,record,result


def predict(save):
    mode=admission()
    paths=[MODEL/"evidence/SCORE.json", MODEL/"recover.py", EVENTS.parent/"recover.py", EVENTS/"first-debit.bin", EVENTS/"dt-f32.bin",
           SOURCE/"extended.jsonl",SOURCE/"extended-atlas.zlib",SOURCE/"extended-36.json",Path(__file__)]
    inputs={p.relative_to(TASKS).as_posix():file_id(p) for p in paths}
    start=time.perf_counter()
    rows=[]
    term=HERE/"forecast"/"predicted-frame36.npz"
    for n,row,pred in iterate():
        rows.append(dict(index=n,frame=row["frame"],substep=row["substep"], methods={k:hashes(a) for k,a in pred.items()}))
        if n==112:
            a=pred["event_replay"]
            if save:
                np.savez_compressed(term,atlas=a)
            else:
                with np.load(term,allow_pickle=False) as f:
                    if hashes(f["atlas"])!=hashes(a):
                        raise ValueError("Frozen terminal material differs")
    if len(rows)!=113:
        raise ValueError("Missing primary boundaries")
    score=dict(burn_time=7.5,rate_f32=float(RATE),source_burn_time=10.,selected=mode,
               inputs=inputs,terminal_payload_sha256=file_id(term), predictions=rows)
    dest=HERE/"forecast"/"PREDICTIONS.json"
    if save:
        dest.write_bytes((json.dumps(score,indent=2,allow_nan=False)+"\n").encode())
    elif read(dest)!=score:
        raise ValueError("Frozen mathematical predictions changed")
    print(json.dumps(dict(boundaries=len(rows),methods=list(rows[-1]["methods"]),
                          endpoint=rows[-1]["methods"]["event_replay"],elapsed_s=time.perf_counter()-start)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze",action="store_true")
    args=p.parse_args()
    if args.freeze:
        admission()
        (HERE/"forecast").mkdir(exist_ok=False)
    predict(args.freeze)
