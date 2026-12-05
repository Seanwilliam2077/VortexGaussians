"""Infer a dry, uninterrupted native fuel-debit suffix from its two endpoints."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
TASKS = HERE.parent
SOURCE = TASKS/"t160-burning-plateau"/"evidence"
MODEL = TASKS/"t163-device-fuel-conversion"
HELDOUT = TASKS/"t164-heldout-burn-duration"
spec = importlib.util.spec_from_file_location("model",MODEL/"recover.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)
DURATIONS = (5.,7.5)


def sha(data):
    if isinstance(data,np.ndarray):
        data=np.ascontiguousarray(data)
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path,value):
    path.write_bytes((json.dumps(value,indent=2,allow_nan=False)+"\n").encode())


def export_endpoints():
    spans=[]
    dt=[]
    boundary={}
    ledger=SOURCE/"extended.jsonl"
    datafile=SOURCE/"extended-atlas.zlib"
    for line in ledger.read_bytes().splitlines():
        row=json.loads(line)
        if row["kind"]=="update":
            assert row["index"]==len(dt)
            dt.append(row["dt_f32"])
        if "atlas" in row:
            i=row["index"]
            assert i==len(spans)
            a=row["atlas"]
            spans.append((a["offset"],a["size"]))
            if i in (0,112):
                boundary[i]=a
    assert len(dt)==112 and len(spans)==113
    assert boundary[112]["shape"]==boundary[0]["shape"] and boundary[112]["dtype"]==boundary[0]["dtype"]=="<f2"
    shape=boundary[0]["shape"]
    with datafile.open("rb") as stream:
        def read_block(i):
            offset,n=spans[i]
            stream.seek(offset)
            return np.frombuffer(zlib.decompress(stream.read(n)),np.uint8)
        # XOR of all difference blocks telescopes. No absolute intermediate state is needed.
        difference=np.zeros(int(np.prod(shape))*2,dtype=np.uint8)
        for i in reversed(range(1,len(spans))):
            difference ^= read_block(i)
        initial=read_block(0)
        terminal=initial ^ difference
    assert sha(initial)==boundary[0]["sha256"] and sha(terminal)==boundary[112]["sha256"]
    extraction=dict(compressed_atlas_bytes=datafile.stat().st_size,expanded_bytes=initial.nbytes*len(spans),
                    ledger_bytes=ledger.stat().st_size,absolute_states_exported=2,
                    initial_sha256=sha(initial),endpoint_sha256=sha(terminal))
    return (initial.view("<f2").reshape(shape),terminal.view("<f2").reshape(shape),np.array(dt,"<f4")),extraction


def inverse_tables(dt):
    universe=np.arange(0x7c00,dtype="<u2")
    real=universe.view("<f2").astype(np.float64)
    x=universe[(real>=.34)&(real<=1.25)]
    records=[]
    tables={}
    for step in np.unique(dt):
        y,ambiguous=model.debit(x,np.float32(.1),step,"rtz")
        repeated=np.flatnonzero(y[1:]<=y[:-1])
        unchanged=np.flatnonzero(y>=x)
        uncertain=np.flatnonzero(ambiguous)
        violations={}
        for label,indices in (("not_strictly_increasing",repeated),("not_decreased",unchanged),
                              ("contraction_ambiguous",uncertain)):
            example=None
            if len(indices):
                i=int(indices[0])
                size=2 if label=="not_strictly_increasing" else 1
                example=dict(input=x[i:i+size].tolist(),output=y[i:i+size].tolist())
            violations[label]=dict(count=len(indices),first=example)
        row=dict(dt_f32=float(step),dt_word=int(step.view("<u4")),steps=int(np.count_nonzero(dt==step)),
                 input_words=len(x),first_input_word=int(x[0]),last_input_word=int(x[-1]),checks=violations)
        records.append(row)
        if len(repeated) or len(unchanged) or len(uncertain):
            continue
        base=int(y[0])
        values=np.full(int(y[-1])-base+1,65535,dtype="<u2")
        values[y.astype(int)-base]=x
        tables[float(step)]=(base,values)
        row.update(first_output_word=base,last_output_word=int(y[-1]),inverse_bytes=values.nbytes,
                   missing_interior_words=int(np.count_nonzero(values==65535)),inverse_sha256=sha(values))
    return records,tables


def predict(initial, terminal, dt):
    """Only source endpoints and time steps are admissible. No historical trajectory access."""
    assert initial.shape==terminal.shape and initial.dtype==terminal.dtype==np.float16 and dt.dtype==np.float32
    assert np.isfinite(initial).all() and np.isfinite(terminal).all()
    assert not initial[...,1].any() and not initial[...,3].any() and not terminal[...,3].any()
    lower=.75
    for step in dt:
        assert 0<step<=np.float32(1/24)
        lower=float(np.nextafter(lower-float(np.float32(.2))*float(step)-2**-10-2**-20,-np.inf))
    assert lower>=.34
    records,tables=inverse_tables(dt)
    status=dict(common_fuel_lower_bound=lower,schedule_sha256=sha(dt),table_checks=records,
                status="table_abstention")
    if len(tables)!=len(records):
        return status,None
    a=initial.reshape(-1,4)
    b=terminal.reshape(-1,4)
    eligible=a[:,2]>.5
    assert np.array_equal(eligible,b[:,2]>.5)
    assert np.all((a[eligible,0]>=.75)&(a[eligible,0]<=1.25))
    assert np.all(b[eligible,0].astype(np.float64)>=lower) and np.all(b[eligible,0]<=a[eligible,0])
    x,y=a[:,0].view("<u2"),b[:,0].view("<u2")
    changed=np.flatnonzero(x!=y)
    lit=eligible & (b[:,1]>=1)
    assert lit[changed].all()
    keys=(x[changed].astype("<u4")<<16) | y[changed].astype("<u4")
    groups,member=np.unique(keys,return_inverse=True)
    start=(groups>>16).astype("<u2")
    words=(groups&65535).astype("<u2")
    first=np.full(len(groups),len(dt),dtype="<u2")
    probes=0
    for n in reversed(range(len(dt))):
        active=np.flatnonzero(words!=start)
        if not len(active):
            break
        base,inverse=tables[float(dt[n])]
        offsets=words[active].astype(int)-base
        if np.any((offsets<0)|(offsets>=len(inverse))):
            status.update(status="outside_inverse",step=n)
            return status,None
        prior=inverse[offsets]
        if np.any(prior>start[active]):
            status.update(status="missing_or_skipped_initial",step=n)
            return status,None
        words[active]=prior
        first[active]=n
        probes+=len(active)
    if not np.array_equal(words,start):
        status.update(status="insufficient_steps")
        return status,None
    events=np.empty(len(changed),dtype=model.EVENT)
    events["texel"],events["first"],events["fuel"]=changed,first[member],x[changed]
    events.sort(order=["first","texel"])
    ungrouped=int((len(dt)-first[member].astype(int)).sum())
    grouped=int((len(dt)-first.astype(int)).sum())
    assert grouped==probes
    work=dict(texels=len(a),eligible=int(eligible.sum()),endpoint_lit=int(lit.sum()),
              changed=len(changed),groups=len(groups),table_model_transitions=sum(r["input_words"] for r in records),
              grouped_inverse_lookups=probes,ungrouped_inverse_lookups=ungrouped,
              grouped_forward_debits_per_target=grouped,ungrouped_forward_debits_per_target=ungrouped)
    storage=dict(primary_atlas_bytes=terminal.nbytes,static_dense_fuel_bytes=x.nbytes,
                 static_eligible_fuel_bytes=2*int(eligible.sum()),clock_bytes=dt.nbytes,
                 inverse_table_bytes=sum(v.nbytes for _,v in tables.values()),temporary_events_bytes=events.nbytes)
    hashes={}
    for seconds in DURATIONS:
        candidate,ambiguity=model.materialize(terminal,events,dt,len(dt),np.float32(1/seconds),"rtz")
        hashes[str(seconds)]=dict(atlas_sha256=sha(candidate),fuel_sha256=sha(candidate[...,0]),
                                  ambiguous_group_debits=ambiguity)
    status.update(status="prediction",work=work,storage=storage,predictions=hashes,first_debit_sha256=sha(events))
    return status,events


def heldout_binding(prediction):
    path=HELDOUT/"evidence"/"heldout-36.json"
    if not path.exists():
        return {"status":"native_endpoint_pending"}
    heldout=load(path)["state"]["burn_obj"]["sha256"]
    return {"status":"checked_native_endpoint","native_sha256":heldout,
            "match":prediction["predictions"]["7.5"]["atlas_sha256"]==heldout}


def trial(out):
    trio,extraction=export_endpoints()
    np.savez_compressed(out/"endpoints.npz",initial=trio[0],terminal=trio[1],dt=trio[2])
    with np.load(out/"endpoints.npz",allow_pickle=False) as source:
        prediction, events=predict(source["initial"],source["terminal"],source["dt"])
    prediction["source_export"]=extraction
    save(out/"PREDICTION.json",prediction)
    if events is None:
        return
    (out/"inferred-events.bin").write_bytes(events.tobytes())
    # All predictions have been sealed. Only now consult the event and target data.
    raw=(TASKS/"t161-late-burn-duration"/"evidence"/"first-debit.bin").read_bytes()
    reference=np.frombuffer(raw,dtype=model.EVENT)
    different=events.tobytes()!=raw
    native=load(MODEL/"evidence"/"SCORE.json")["last_request"]["oracle_sha256"]
    forecast=load(HELDOUT/"forecast"/"PREDICTIONS.json")["predictions"][-1]["methods"]["event_replay"]
    h=prediction["predictions"]
    mismatches=None
    if len(events)==len(reference):
        mismatches=int(np.count_nonzero(events!=reference))
    report=dict(sealed_prediction_sha256=sha((out/"PREDICTION.json").read_bytes()),
                source_event_sha256=sha(raw),event_bytes_match=not different,different_event_rows=mismatches,
                five_native_sha256=native,five_native_match=h["5.0"]["atlas_sha256"]==native,
                seven_half_forecast_sha256=forecast["atlas"],
                seven_half_forecast_match=all(h["7.5"][k+"_sha256"]==forecast[k] for k in ("atlas","fuel")),
                seven_half_native=heldout_binding(prediction))
    save(out/"RESULT.json",report)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=HERE/"evidence")
    p.add_argument("--worker",action="store_true")
    p.add_argument("--bind",action="store_true",help="Bind a later native endpoint to the unchanged forecast")
    args=p.parse_args()
    out=args.out.resolve()
    if args.bind:
        data=heldout_binding(load(out/"PREDICTION.json"))
        assert data["status"]=="checked_native_endpoint" and not (out/"HELDOUT.json").exists()
        save(out/"HELDOUT.json",data)
        return 0
    if args.worker:
        trial(out)
        return 0
    out.mkdir(exist_ok=False)
    t=time.perf_counter()
    with (out/"worker.log").open("x",encoding="utf8") as log:
        try:
            ret=subprocess.run([sys.executable,"-B",__file__,"--worker","--out",str(out)],timeout=90,
                               stdout=log,stderr=log)
            result={"exit":ret.returncode,"timeout":False}
        except subprocess.TimeoutExpired:
            result={"exit":None,"timeout":True}
    save(out/"EXIT.json",dict(result,limit_s=90,elapsed_s=time.perf_counter()-t))
    return int(result["exit"]!=0)


if __name__=="__main__":
    sys.exit(main())
