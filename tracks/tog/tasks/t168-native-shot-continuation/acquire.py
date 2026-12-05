"""Four fixed native trajectories through the existing end of the authored shot."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
TASKS = HERE.parent
INVERSE = TASKS / "t166-first-debit-inversion"
SOURCE = TASKS / "t160-burning-plateau" / "evidence"
TARGET = TASKS / "t164-heldout-burn-duration" / "evidence"
sys.path.insert(0,str(INVERSE))
import invert
sys.path.insert(0,str(TASKS / "t154-native-surface-fork"))
import run as fork

SAMPLES = [36,37,48,60,72,84,96,108,120,126,132,144,156,168]
ARMS = ("ordinary","source","rebuilt","forward")
CAPACITY = 768 * 1024**2


def read(path):
    return json.loads(path.read_bytes())


def sha_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def recover(primary, initial, dt):
    receipt,events=invert.predict(initial,primary,dt)
    fork.require(receipt["status"]=="prediction" and events is not None, "Endpoint inverse abstained")
    material,ambiguous=invert.model.materialize(primary,events,dt,len(dt),np.float32(1/7.5),"rtz")
    fork.require(not ambiguous and invert.sha(material)==receipt["predictions"]["7.5"]["atlas_sha256"], "Ambiguous fuel")
    return material,receipt


def persist(cache,arm,scene,raw,physical):
    from blackbody.io.simcache import read_entry, write_entry
    path=cache/(arm+"-168.bbc")
    nbytes=fork.raw_bytes(raw)
    fork.require(nbytes<=CAPACITY and not path.exists(),"Private raw capacity or destination")
    raw.update(frame=168,arm=arm,pin=fork.PIN,scene=scene.to_dict(),signature=scene.sim_signature(True))
    t=time.perf_counter()
    write_entry(path,raw)
    fork.require(path.stat().st_size<=CAPACITY,"Private packed capacity")
    info=dict(bytes=path.stat().st_size,raw_state_bytes=nbytes,sha256=sha_file(path),
              scene=fork.json_hash(raw["scene"]),signature=raw["signature"],write_hash_s=time.perf_counter()-t)
    t=time.perf_counter()
    reopened=read_entry(path)
    fork.require(fork.json_hash(fork.summary(reopened))==fork.json_hash(physical) and
                 reopened["frame"]==168 and reopened["pin"]==fork.PIN and reopened["arm"]==arm and
                 fork.json_hash(reopened["scene"])==info["scene"] and reopened["signature"]==info["signature"],
                 "Private terminal packet failed CPU readback")
    info.update(decoded_equal=True,decode_check_s=time.perf_counter()-t)
    return info


def measure(source,out,cache):
    begin=time.perf_counter()
    meta=dict(status="starting",pin=fork.PIN,paths={},packets={},samples=SAMPLES)
    report=out/"RUN.json"
    fork.save(report,meta)
    try:
        card=fork.select(source)
        from blackbody.engine.engine import Engine
        from blackbody.engine.gpu import GPU
        gpu=GPU(adapter_name=card["device"],backend=card["backend_type"])
        fork.require(card==read(TARGET/"heldout.json")["adapter"] and gpu.name==card["device"] and
                     gpu.backend==card["backend_type"], "Native device changed")
        engine=Engine(gpu)
        scene7,scene10=fork.settings("default"),fork.settings("default")
        scene7.data["spread"]["burn_time"]=7.5
        scene10.data["spread"]["burn_time"]=10.
        fork.require(fork.json_hash(scene7.to_dict())==fork.json_hash(read(TARGET/"heldout-scene.json")) and
                     fork.json_hash(scene10.to_dict())==fork.json_hash(read(SOURCE/"extended-scene.json")) and
                     scene7.data["render"]["end"]==168,"Unexpected scene or authored shot")
        with np.load(INVERSE/"evidence/endpoints.npz",allow_pickle=False) as inp:
            initial,primary,clock=[inp[name] for name in ("initial","terminal","dt")]
        meta.update(status="running",adapter=card,device_s=time.perf_counter()-begin)
        common=None
        ordinary={}
        reconstructed_matches=True
        for arm in ARMS:
            start=time.perf_counter()
            scene=scene10 if arm=="source" else scene7
            meta.update(phase=arm)
            fork.save(report,meta)
            fork.prepare(engine,scene)
            s=engine.solver
            path=dict(prepare_s=time.perf_counter()-start,advance_s=0.,observe_s=0.)
            meta["paths"][arm]=path
            if arm in ("rebuilt","forward"):
                inputs=common
                if arm=="rebuilt":
                    t=time.perf_counter()
                    mat,meta["inverse"]=recover(common["state"]["burn_obj"],initial,clock)
                    inputs={**common,"state":{**common["state"],"burn_obj":mat}}
                    path["invert_and_materialize_s"]=time.perf_counter()-t
                t=time.perf_counter()
                fork.restore(engine,scene,36,inputs)
                path["restore_s"]=time.perf_counter()-t
            else:
                t=time.perf_counter()
                native=s._burn_obj_uniforms
                schedule=[]
                def inspect(dt,prm,douse):
                    block=native(dt,prm,douse)
                    if dt>0:
                        data=np.frombuffer(block.tobytes(),dtype="<f4").reshape(-1,4)
                        fork.require(data[3,3]==np.float32(1/scene.data["spread"]["burn_time"]),"Wrong effective rate")
                        schedule.append(data[2,3])
                    return block
                with patch.object(s,"_burn_obj_uniforms",inspect):
                    fork.to_frame(engine,scene,36)
                fork.require(np.array_equal(np.asarray(schedule,dtype="<f4"),clock),"Prefix schedule changed")
                path.update(prefix_s=time.perf_counter()-t,prefix_clock_sha256=invert.sha(clock))
            previous=None
            with (out/(arm+".jsonl")).open("x",encoding="utf-8",newline="\n") as rows, (out/(arm+"-atlas.zlib")).open("xb") as blob:
                for frame in range(36,169):
                    t=time.perf_counter()
                    if frame>36:
                        fork.to_frame(engine,scene,frame)
                    path["advance_s"]+=time.perf_counter()-t
                    t=time.perf_counter()
                    row=dict(frame=frame,time=s.time,steps=s.steps,max_speed=s.max_speed)
                    if frame in SAMPLES:
                        packet=fork.state(engine)
                        row["physical"]=fork.summary(packet)
                        mat=packet["state"]["burn_obj"]
                        pressure=row["physical"]["state"]["p"]["sha256"]
                        if frame==36:
                            ref=read((SOURCE/"extended-36.json") if arm in ("source","forward") else (TARGET/"heldout-36.json"))
                            fork.require(fork.json_hash(row["physical"])==fork.json_hash(ref), "Initial branch input failed")
                            if arm=="source":
                                fork.require(invert.sha(mat)==invert.sha(primary), "Primary endpoint changed")
                                common=packet
                    else:
                        mat=s.read_burn_obj()
                        pressure=invert.sha(gpu.read(s.P[0]))
                    a=np.ascontiguousarray(mat)
                    fork.require(a.shape==(7,129,72,4) and a.dtype==np.float16 and np.isfinite(a).all(), "Material format")
                    words=a.view(np.uint8).reshape(-1)
                    payload=zlib.compress(words if previous is None else words^previous,4)
                    pos=blob.tell()
                    blob.write(payload)
                    blob.flush()
                    previous=words.copy()
                    row.update(pressure=pressure,atlas=dict(dtype=a.dtype.str,shape=list(a.shape),sha256=invert.sha(a),
                                                           offset=pos,size=len(payload)))
                    rows.write(json.dumps(row,allow_nan=False,separators=(",",":"))+"\n")
                    rows.flush()
                    if arm=="ordinary":
                        ordinary[frame]=row
                    if arm=="rebuilt" and fork.json_hash(row)!=fork.json_hash(ordinary[frame]):
                        reconstructed_matches=False
                    path["observe_s"]+=time.perf_counter()-t
                    if frame==168 and (arm=="source" or (arm=="rebuilt" and reconstructed_matches)):
                        meta["packets"][arm]=persist(cache,arm,scene,packet,row["physical"])
                    if frame in SAMPLES:
                        del packet
            path["total_s"]=time.perf_counter()-start
            fork.save(report,meta)
        meta.update(status="complete",phase="complete",elapsed_s=time.perf_counter()-begin)
        fork.save(report,meta)
    except Exception as error:
        message=str(error)
        for directory in (cache,source,Path.home()):
            message=message.replace(str(directory),"<local>")
        meta.update(status="error",error=message[:800],elapsed_s=time.perf_counter()-begin)
        fork.save(report,meta)
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","private","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--worker",action="store_true")
    args=parser.parse_args()
    out,source,cache=args.out.resolve(),args.source.resolve(),args.private.resolve()
    if args.worker:
        measure(source,out,cache)
    else:
        fork.require(shutil.disk_usage(cache.parent).free>=3*1024**3,"Not enough storage")
        cache.mkdir(exist_ok=False)
        out.mkdir(exist_ok=False)
        t=time.perf_counter()
        with (out/"worker.log").open("x") as log:
            try:
                child=subprocess.run([sys.executable,"-B",__file__,"--worker","--out",str(out),"--private",str(cache),
                                      "--source",str(source)],timeout=600,stdout=log,stderr=log)
                code=child.returncode
            except subprocess.TimeoutExpired:
                code=None
        fork.save(out/"EXIT.json",dict(exit=code,expired=code is None,limit_s=600,wall_s=time.perf_counter()-t))
        sys.exit(0 if code==0 else 1)
