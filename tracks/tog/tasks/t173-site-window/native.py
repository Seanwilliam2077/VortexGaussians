"""One released static scene. Isolated simulation and drawing, wall-limited jointly."""
import argparse
from contextlib import ExitStack
import gzip
import json
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

import predict as p
from predict import require, np

HERE=p.HERE
T171=p.T/"t171-shot-comparison"
sys.path.insert(0,str(T171))
import trials
fork, base = trials.fork, trials.base
now=time.perf_counter
BUDGET=18*60
ARMS=("ordinary","rebuilt","forward")


def arm(engine,name,work,out,shm,deadline,ordinary,forecast,native):
    from blackbody.io.simcache import read_entry
    start=now()
    scene=fork.settings("default")
    scene.data["spread"]["burn_time"]=p.DURATION
    require(fork.json_hash(scene.to_dict())==forecast["scene"] and scene.sim_signature(True)==native["signature"],
            "Wrong target scene")
    fork.prepare(engine,scene)
    s=engine.solver
    require(s.features==native["features"],"Changed features")
    setup=now()
    with np.load(work/"inputs.npz",allow_pickle=False) as f:
        initial,dt=f["initial"],f["dt"]
    original=s._burn_obj_uniforms
    rates=[]
    schedule=[]
    def inspect(step,prm,douse):
        block=original(step,prm,douse)
        if step>0:
            data=np.frombuffer(block.tobytes(),dtype="<f4").reshape(-1,4)
            rate=data[3,3]
            require(rate==p.RATE, "Unexpected uploaded rate "+str(rate))
            rates.append(int(rate.view("<u4")))
            schedule.append(data[2,3])
        return block
    rows,images=[],[]
    with patch.object(s,"_burn_obj_uniforms",inspect):
        if name=="ordinary":
            fork.to_frame(engine,scene,36)
            require(np.array_equal(np.asarray(schedule,dtype="<f4"),dt),"Changed prefix clock")
        else:
            packet=read_entry(work/"source.bbc")
            fork.check_equal(fork.summary(packet),p.read(p.SOURCE/"extended-36.json"),"Wrong source")
            if name=="rebuilt":
                again,atlas=p.forecast(initial,packet["state"]["burn_obj"],dt)
                require(again==forecast,"Forecast from live checkpoint")
                packet["state"]["burn_obj"]=atlas
            fork.restore(engine,scene,36,packet)
            del packet
        prefix=now()
        previous=None
        with gzip.open(out/(name+".jsonl.gz"),"xb") as log, gzip.open(out/(name+"-atlas.gz"),"xb",compresslevel=3) as blob:
            cursor=0
            for frame in range(36,169):
                require(now()<deadline,"Native timeout")
                if frame==142:
                    while not (work/"READY.json").exists():
                        require(now()<deadline,"Renderer unavailable")
                        time.sleep(.02)
                    shot=now()
                a=now()
                if frame>36:
                    fork.to_frame(engine,scene,frame)
                b=now()
                snapshot=fork.state(engine)
                read=now()
                physical=fork.summary(snapshot)
                identity=fork.json_hash(physical)
                words=snapshot["state"]["burn_obj"].view("<u2")
                blob.write((words if previous is None else words^previous).tobytes())
                previous=words
                increments=np.asarray(schedule[cursor:],dtype="<f4")
                row=dict(frame=frame,pressure=physical["state"]["p"]["sha256"],
                         atlas=physical["state"]["burn_obj"],physical=physical,physical_sha256=identity,
                         dt_f32_words=increments.view("<u4").tolist(),rate_f32_words=rates[cursor:])
                log.write((json.dumps(row,separators=(",",":"),allow_nan=False,default=lambda v:v.item())+"\n").encode())
                log.flush()
                cursor=len(schedule)
                if frame==36:
                    reference=p.read(p.SOURCE/"extended-36.json") if name=="forward" else forecast["physical"]
                    fork.check_equal(physical,reference,"Initial physical inventory")
                require(cursor+(0 if name=="ordinary" else 112)==physical["state"]["steps"],"Missing upload")
                if name=="ordinary":
                    ordinary[frame]=identity
                elif name=="rebuilt":
                    require(identity==ordinary[frame],f"Physical mismatch at {frame}")
                if frame>=142:
                    t=now()
                    pixels,item=trials.draw(snapshot,frame,True,shm,work,deadline)
                    require(item["scene_sha256"]==forecast["scene"] and item["state_sha256"]==identity
                            and item["pixel_sha256"]==p.sha(pixels),"Render transfer mismatch")
                    item.update(full_reference=True,advance_s=b-a,readback_s=read-b,transfer_render_s=now()-t)
                    images.append(pixels)
                    rows.append(item)
                del snapshot
                if frame in (36,141,142,168) or frame%24==0:
                    print(name,frame,identity,flush=True)
        end=now()
    arr=np.stack(images)
    np.savez_compressed(out/(name+".npz"),rgba=arr)
    report=dict(arm=name,audit=True,duration=p.DURATION,scene=forecast["scene"],frames=rows,
                rgba_sha256=p.sha(arr),terminal_sha256=identity,uploads=len(rates),
                setup_s=setup-start,prefix_s=prefix-setup,to141_s=shot-prefix,shot_s=end-shot,total_s=now()-start)
    p.save(out/(name+".json"),report)


def simulate(src,work,out,deadline):
    card=fork.select(src)
    from blackbody.engine.engine import Engine
    from blackbody.engine.gpu import GPU
    gpu=GPU(adapter_name=card["device"],backend=card["backend_type"])
    require(card==p.read(p.SOURCE/"extended.json")["adapter"] and gpu.name==card["device"]
            and gpu.backend==card["backend_type"],"Device fallback")
    engine=Engine(gpu)
    forecast=p.read(HERE/"forecast/PREDICTION.json")
    native=p.read(HERE/"forecast/NATIVE.json")
    require(forecast["status"]=="sealed" and native==p.check_native(src),"Changed native admission")
    ordinary={}
    shm=SharedMemory(name="vg171",create=True,size=600*1024**2)
    try:
        for name in ARMS:
            arm(engine,name,work,out,shm,deadline,ordinary,forecast,native)
    finally:
        shm.close()
        shm.unlink()


def supervise(src,work,private,out):
    work.mkdir(exist_ok=False)
    out.mkdir(exist_ok=False)
    (work/"cache").mkdir()
    procs={}
    started=now()
    limit=started+BUDGET
    report=dict(status="starting",limit_s=BUDGET,arms=list(ARMS))
    try:
        require(p.read(HERE/"forecast/PREDICTION.json")==p.public()[0]
                and p.read(HERE/"forecast/PREDICTION.json")["status"]=="sealed","Missing forecast")
        report["forecast"]=base.sha_file(HERE/"forecast/PREDICTION.json")
        report["files"]=p.read(T171/"evidence/SOURCE.json")["files"]
        for name,info in report["files"].items():
            dest=work/name
            shutil.copyfile(private/name,dest)
            require(dest.stat().st_size==info["bytes"] and base.sha_file(dest)==info["sha256"],"Checkpoint mismatch")
        p.save(out/"EXIT.json",report)
        commands=dict(render=[HERE/"render.py","--source",src,"--out",work,"--worker-cache",work/"cache"],
                      simulation=[HERE/"native.py","--source",src,"--out",out,"--work",work,"--deadline",str(limit)])
        with ExitStack() as stack:
            for name,cmd in commands.items():
                log=stack.enter_context((work/(name+".log")).open("xb"))
                procs[name]=subprocess.Popen([sys.executable,"-B",*cmd],stdout=log,stderr=subprocess.STDOUT)
            render,simulation=procs.values()
            while simulation.poll() is None:
                require(render.poll() is None and now()<limit, "Early renderer exit or timeout")
                time.sleep(.2)
            require(simulation.returncode==0, "Simulation failed")
            (work/"STOP").touch()
            require(render.wait(timeout=max(0,limit-now()))==0 and now()<limit,"Renderer exit or timeout")
        report["status"]="complete"
    except Exception as error:
        report.update(status="failed",reason=type(error).__name__+": "+str(error).split("\n")[0])
        raise
    finally:
        for process in procs.values():
            if process.poll() is None:
                process.kill()
                process.wait()
        report.update(elapsed_s=now()-started,exits={k:v.returncode for k,v in procs.items()})
        p.save(out/"EXIT.json",report)
        for name in ("READY.json","COMPILER.json"):
            if (work/name).exists():
                p.save(out/name,p.read(work/name))


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--source",type=Path,required=True)
    args.add_argument("--work",type=Path,required=True)
    args.add_argument("--private",type=Path)
    args.add_argument("--out",type=Path,default=HERE/"evidence")
    args.add_argument("--deadline",type=float)
    a=args.parse_args()
    if a.deadline is not None:
        simulate(a.source.resolve(),a.work.resolve(),a.out.resolve(),a.deadline)
    else:
        supervise(a.source.resolve(),a.work.resolve(),a.private.resolve(),a.out.resolve())
