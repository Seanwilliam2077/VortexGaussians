"""Run the independent 7.5 s native reference only after sealing every prediction."""
import argparse
import dataclasses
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

import predict
sys.path.insert(0, str(predict.TASKS / "t154-native-surface-fork"))
import run as fork
from capture_surface import atlas_stats


def run(source, out, private):
    started = time.perf_counter()
    meta = dict(status="starting", pin=fork.PIN, prediction_sha256=predict.file_id(predict.HERE/"forecast/PREDICTIONS.json"))
    receipt = out/"heldout.json"
    fork.save(receipt, meta)
    try:
        card = fork.select(source)
        from blackbody.engine.engine import Engine
        from blackbody.engine.gpu import GPU
        from blackbody.io.simcache import write_entry, read_entry
        scene = fork.settings("default")
        scene.data["spread"]["burn_time"] = 7.5
        fork.save(out/"heldout-scene.json", scene.to_dict())
        meta.update(adapter=card, phase="preparation", scene=fork.json_hash(scene.to_dict()))
        fork.save(receipt, meta)
        gpu = GPU(adapter_name=card["device"],backend=card["backend_type"])
        fork.require(gpu.name==card["device"] and gpu.backend==card["backend_type"], "Unexpected device")
        engine = Engine(gpu)
        fork.prepare(engine, scene)
        s = engine.solver
        meta.update(phase="trajectory", preparation_s=time.perf_counter()-started, features=s.features,
                    dims=list(s.dims), fine_upres=s.upres)
        fork.save(receipt, meta)
        frame = substep = updated = observed = 0
        record_s = 0.
        prior = None
        step,init,uniform = s.step,s._init_burn,s._burn_obj_uniforms
        with (out/"heldout-atlas.zlib").open("xb") as blob, (out/"heldout.jsonl").open("x",encoding="utf8",newline="\n") as ledger:
            def write(kind, **values):
                row=dict(index=updated,frame=frame,substep=substep,kind=kind,**values)
                ledger.write(json.dumps(row,separators=(",",":"),allow_nan=False)+"\n")
                ledger.flush()

            def sample(batch, kind):
                nonlocal prior,record_s
                begin=time.perf_counter()
                batch.submit(restart=True)
                a=np.ascontiguousarray(s.read_burn_obj())
                fork.require(a.dtype==np.float16 and a.shape==(7,129,72,4) and np.isfinite(a).all(),"Unsupported material")
                data=a.view(np.uint8).reshape(-1)
                compressed=zlib.compress(data if prior is None else data ^ prior,4)
                pos=blob.tell()
                blob.write(compressed)
                blob.flush()
                prior=data.copy()
                write(kind,atlas=dict(dtype=a.dtype.str,shape=list(a.shape),sha256=predict.digest(a),
                                      offset=pos,size=len(compressed),**atlas_stats(a)))
                record_s+=time.perf_counter()-begin

            def initialize(batch,prm):
                fork.require(prior is None and updated==0,"Repeated material initialization")
                init(batch,prm)
                sample(batch,"initialized")

            def actual(dt,prm,douse):
                nonlocal observed
                u=uniform(dt,prm,douse)
                if dt>0:
                    native=np.frombuffer(u.tobytes(),dtype="<f4").reshape(-1,4)
                    fork.require(native[2,3]==np.float32(dt) and native[3,3]==predict.RATE and
                                 native[3,1]==np.float32(1/.35),"Effective uniform changed")
                    write("burn_uniform",dt_f32=float(native[2,3]),rate_f32=float(native[3,3]),sha256=predict.digest(native))
                    observed+=1
                return u

            def update(batch,dt,prm,ems,colliders=None):
                nonlocal updated,substep
                args=dataclasses.asdict(prm)
                spread=args["spread"]
                fork.require(spread.pop("catch_time")==.35 and spread["burn_time"]==7.5 and
                             spread["spotting"]==0 and not spread["ground"] and colliders is None
                             and all(e.douse<=0 for e in ems) and s.pieces_step is None, "Effective setup changed")
                spread["burn_time"]=5.
                write("update",dt=dt,dt_f32=float(np.float32(dt)),rate_f32=float(predict.RATE),
                      forcing=fork.json_hash([args,ems,s.colliders,s.features]))
                step(batch,dt,prm,ems,colliders)
                updated+=1
                substep+=1
                fork.require(observed==updated,"Missing material pass")
                sample(batch,"post_update")

            with patch.object(s,"_init_burn",initialize), patch.object(s,"_burn_obj_uniforms",actual), patch.object(s,"step",update):
                for frame in range(1,38):
                    substep=0
                    fork.to_frame(engine,scene,frame)
                    fork.require(substep==engine.last_substeps, "Adaptive step changed")
                    write("frame_end",embers=fork.arrays_and_values(engine.embers.save_state()))
                    if frame<36:
                        continue
                    start=time.perf_counter()
                    packet=fork.state(engine)
                    physical=fork.summary(packet)
                    fork.require(physical["state"]["burn_obj"]["sha256"]==predict.digest(prior), "Final atlas changed")
                    fork.save(out/f"heldout-{frame}.json",physical)
                    meta[f"receipt_{frame}_s"]=time.perf_counter()-start
                    if frame==36:
                        start=time.perf_counter()
                        packet.update(frame=36,arm="heldout",pin=fork.PIN,scene=scene.to_dict(),signature=scene.sim_signature(True))
                        path=private/"heldout-36.bbc"
                        fork.require(fork.raw_bytes(packet)<768*1024**2 and not path.exists(),"Packet capacity or path")
                        write_entry(path,packet)
                        with path.open("rb") as stream:
                            digest=hashlib.file_digest(stream,"sha256").hexdigest()
                        payload=dict(bytes=path.stat().st_size,raw_state_bytes=fork.raw_bytes(packet),
                                     sha256=digest,scene=meta["scene"],signature=packet["signature"])
                        meta["packet_write_s"]=time.perf_counter()-start
                        del packet
                        start=time.perf_counter()
                        decoded=read_entry(path)
                        # The packet format uses JSON for scalar metadata; compare after the same canonical conversion.
                        fork.require(fork.json_hash(fork.summary(decoded))==fork.json_hash(physical) and
                                     decoded["signature"]==payload["signature"] and decoded["frame"]==36 and
                                     decoded["pin"]==fork.PIN and fork.json_hash(decoded["scene"])==meta["scene"],
                                     "Native packet failed independent CPU decode")
                        del decoded
                        meta.update(packet=payload,packet_decoded_equal=True,packet_decode_check_s=time.perf_counter()-start)
                        fork.save(receipt,meta)
        meta.update(status="complete",phase="complete",frames=frame,updates=updated,
                    material_observer_s=record_s,elapsed_s=time.perf_counter()-started)
        fork.save(receipt,meta)
    except Exception as exc:
        meta.update(status="error",error=str(exc).replace(str(Path.home()),"<home>")[:900],
                    elapsed_s=time.perf_counter()-started)
        fork.save(receipt,meta)
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for option in ("source","private","out"):
        parser.add_argument("--"+option,type=Path,required=True)
    parser.add_argument("--worker",action="store_true")
    args=parser.parse_args()
    root,private,out=args.source.resolve(),args.private.resolve(),args.out.resolve()
    if args.worker:
        predict.admission()
        run(root,out,private)
    else:
        predict.predict(False)
        if shutil.disk_usage(private.parent).free<2*1024**3:
            raise ValueError("Insufficient private checkpoint space")
        private.mkdir(exist_ok=False)
        out.mkdir(exist_ok=False)
        t=time.perf_counter()
        with (out/"heldout.log").open("x") as log:
            try:
                process=subprocess.run([sys.executable,"-B",__file__,"--worker","--source",str(root),
                                        "--out",str(out),"--private",str(private)],stdout=log,stderr=log,timeout=420)
                code=process.returncode
            except subprocess.TimeoutExpired:
                code=None
        fork.save(out/"heldout-exit.json",dict(exit=code,expired=code is None,limit_s=420,wall_s=time.perf_counter()-t))
        sys.exit(0 if code==0 else 1)
