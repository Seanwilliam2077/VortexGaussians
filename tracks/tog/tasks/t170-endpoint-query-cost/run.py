"""Registered CPU measurement. Requires the private T154 packet and pinned simulator."""
from time import perf_counter_ns as clock
ENTRY = clock()
import argparse
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import traceback

import numpy as np
import endpoint

HERE = Path(__file__).resolve().parent
T = HERE.parent
CACHE = T/"t154-native-surface-fork"
SOURCE = T/"t160-burning-plateau/evidence"
HELD = T/"t164-heldout-burn-duration/evidence"
DATA = T/"t166-first-debit-inversion/evidence"
T168 = T/"t168-native-shot-continuation/evidence"
forkspec = endpoint.util.spec_from_file_location("host_fork", CACHE/"run.py")
fork = endpoint.util.module_from_spec(forkspec)
forkspec.loader.exec_module(fork)
require = endpoint.require
ORDER = ["".join(p) for p in permutations("BFI")]
PARTS = ("state","ember_state","thermal")


def read(path):
    return json.loads(path.read_bytes())


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def expected():
    """Only used by the external validator."""
    history = read(CACHE/"evidence/generate.json")
    last = read(T168/"RUN.json")["packets"]
    targets = ((10.,read(SOURCE/"extended-36.json"),last["source"]),
               (7.5,read(HELD/"heldout-36.json"),last["rebuilt"]),
               (5.,history["ordinary"]["default"]["36"],history["packets"]["default"]))
    out = {}
    for duration,physical,meta in targets:
        out[duration] = dict(physical=fork.json_hash(physical),atlas=physical["state"]["burn_obj"]["sha256"],
                             scene=meta["scene"],signature=meta["signature"])
    require(out[7.5]["scene"] == fork.json_hash(read(HELD/"heldout-scene.json")), "T164 scene")
    return out


def metadata(duration):
    from blackbody.scene.presets import make
    scene = make("curtain_fire",fps=24)
    scene.data["spread"].update(catch_time=.35,burn_time=duration)
    # Use the actual captured resolution. Avoid probing GPU memory to choose a new layout.
    return dict(scene=scene.to_dict(),signature=scene.sim_signature(True,fit=(176,3)),
                frame=36,pin=fork.PIN,arm="duration"+str(duration))


def identity(packet, summary):
    return dict(physical=fork.json_hash(summary),atlas=summary["state"]["burn_obj"]["sha256"],
                scene=fork.json_hash(packet["scene"]),signature=packet["signature"])


def admit(source):
    head = subprocess.check_output(["git","-C",str(source),"rev-parse","HEAD"],text=True).strip()
    require(head == fork.PIN and not subprocess.check_output(["git","-C",str(source),"status","--porcelain"]),
            "Unpinned or changed native source")
    sys.path.insert(0,str(source))
    from blackbody.io.simcache import read_entry
    from blackbody.scene import presets
    require(Path(presets.__file__).is_relative_to(source),"Wrong native import")
    t0 = clock()
    filename = CACHE/"private/default-36.bbc"
    original = read_entry(filename)
    packet = {key:original[key] for key in PARTS}
    del packet["state"]["burn_obj"]
    with np.load(DATA/"endpoints.npz", allow_pickle=False) as data:
        initial = data["initial"]
        packet["state"]["burn_obj"] = data["terminal"]
        dt = data["dt"]
    fuel = np.ascontiguousarray(initial[...,0])
    packet.update(metadata(10.))
    for part in PARTS:
        for v in packet[part].values():
            if isinstance(v,np.ndarray):
                v.flags.writeable = False
    dt.flags.writeable = fuel.flags.writeable = False
    t1 = clock()
    ref = expected()
    summary = fork.summary(packet)
    inputs = read(DATA/"PREDICTION.json")
    actual = identity(packet,summary)
    filehash = file_sha(filename)
    require(filehash == read(CACHE/"evidence/generate.json")["packets"]["default"]["sha256"]
            and (original["pin"],original["frame"],original["signature"]) == (fork.PIN,36,ref[5.]["signature"])
            and actual == ref[10.] and actual["scene"] == fork.json_hash(read(SOURCE/"extended-scene.json"))
            and sha(initial) == inputs["source_export"]["initial_sha256"]
            and sha(dt) == inputs["schedule_sha256"],"Fixture mismatch")
    t2 = clock()
    return (packet,summary,fuel,dt,ref,
            dict(import_and_pin_ns=t0-ENTRY,load_ns=t1-t0,validation_ns=t2-t1,total_ns=t2-ENTRY,
                 packet_file_sha256=filehash,source=actual,physical_array_bytes=fork.raw_bytes(packet),
                 fuel_bytes=fuel.nbytes,clock_bytes=dt.nbytes,initial_fuel_sha256=sha(fuel),clock_sha256=sha(dt)))


def request(source, fuel, dt, route, duration, events=None):
    t0 = clock()
    primary = source["state"]["burn_obj"]
    metrics = {}
    if events is None:
        events,metrics = endpoint.infer(fuel,primary,dt,route)
    t1 = clock()
    atlas = endpoint.material(primary,events,dt,duration)
    t2 = clock()
    packet = dict(source,**metadata(duration))
    packet["state"] = dict(source["state"],burn_obj=atlas)
    t3 = clock()
    metrics.update(infer_ns=t1-t0,material_ns=t2-t1,metadata_ns=t3-t2,total_ns=t3-t0)
    return packet,events,metrics


def check(packet,source,summary,ref):
    require(packet["frame"]==36 and packet["pin"]==fork.PIN, "Wrong native packet")
    for part in PARTS:
        require(packet[part].keys() == source[part].keys(),"Changed physical fields")
        for key,v in source[part].items():
            if (part,key) == ("state","burn_obj"):
                continue
            require(packet[part][key] is v and (not isinstance(v,np.ndarray) or not v.flags.writeable),
                    "Unshared or writable state")
    atlas = packet["state"]["burn_obj"]
    require(not np.shares_memory(atlas,source["state"]["burn_obj"]), "Aliased material")
    after = dict(summary,state=dict(summary["state"],**fork.arrays_and_values({"burn_obj":atlas})))
    result = identity(packet,after)
    require(result == ref, "Output mismatch "+str(result))
    return result


def emit(stream,row):
    stream.write(json.dumps(row,allow_nan=False)+"\n")
    stream.flush()


def worker(source,out,w):
    with (out/f"worker{w}.jsonl").open("x",encoding="utf8",newline="\n") as log:
        primary,summary,fuel,dt,ref,prep = admit(source)
        emit(log,dict(worker=w,pid=os.getpid(),pin=fork.PIN,python=platform.python_version(),
                      machine=platform.machine(),cpu=platform.processor(),numpy=np.__version__,prep=prep))
        for block in range(6):
            for position,route in enumerate(ORDER[(w+block)%6]):
                a,events,t1 = request(primary,fuel,dt,route,7.5)
                b,_,t2 = request(primary,fuel,dt,route,5.,events)
                start = clock()
                checks = [check(x,primary,summary,ref[d]) for x,d in ((a,7.5),(b,5.))]
                blob = (T/"t161-late-burn-duration/evidence/first-debit.bin").read_bytes()
                require(events.tobytes() == blob, "Different event history")
                row = dict(block=block,route=route,position=position,first=t1,cached=t2,
                           checks=checks,event_sha256=sha(events),check_ns=clock()-start)
                emit(log,row)
                del a,b,events,_
        start = clock()
        final = identity(primary,fork.summary(primary))
        require(final==ref[10.] and sha(fuel)==prep["initial_fuel_sha256"] and sha(dt)==prep["clock_sha256"],
                "Changed inputs")
        emit(log,dict(status="pass",source=final,rehash_ns=clock()-start,worker_ns=clock()-ENTRY))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--out",type=Path,default=HERE/"evidence")
    p.add_argument("--worker",type=int)
    args=p.parse_args()
    source, out = args.source.resolve(), args.out.resolve()
    if args.worker is not None:
        worker(source,out,args.worker)
        return
    out.mkdir(exist_ok=False)
    with (out/"supervisor.jsonl").open("x",encoding="utf8",newline="\n") as log:
        for w in range(6):
            start=clock()
            try:
                r=subprocess.run([sys.executable,"-B",__file__,"--source",str(source),"--out",str(out),
                                  "--worker",str(w)],timeout=45,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                code,raw = r.returncode,r.stdout
            except subprocess.TimeoutExpired as exc:
                code,raw = None,exc.stdout or b""
            elapsed=clock()-start
            msg=raw.decode("utf8",errors="replace")
            for path in (HERE.parents[3],source,Path.home()):
                msg=msg.replace(str(path),"<local>")
            emit(log,dict(worker=w,elapsed_ns=elapsed,limit_s=45,exit=code,output=msg))
            require(code==0 and elapsed<=45*10**9, "Worker failed or timed out")


if __name__=="__main__":
    main()
