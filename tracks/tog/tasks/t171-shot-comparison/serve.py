"""Windows renderer in a dedicated DXC process, with a single trusted local client."""
import hashlib
import json
from multiprocessing.shared_memory import SharedMemory
import os
from pathlib import Path
import pickle
import sys
import time
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "t169-heldout-final-camera"))
import render_final as final

images = final.images
fork, render = images.fork, images.render
now = time.perf_counter


def publish(path, data):
    tmp = path.with_suffix(".writing")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
    retry(lambda:tmp.replace(path))


def retry(call):
    deadline=now()+2.
    while True:
        try:
            return call()
        except PermissionError:
            if now()>=deadline:
                raise
            time.sleep(.005)


def receive(request):
    # Trusted, same-user producer only. Never expose this interface to untrusted writers.
    memory = SharedMemory(name="vg171", create=False)
    try:
        n = request["length"]
        fork.require(isinstance(n,int) and 0<n<=memory.size, "Invalid packet length")
        with memory.buf[:n] as view:
            packet = pickle.loads(view)
    finally:
        memory.close()
    return packet


def draw(engine,scene,frame,out,reference):
    audit_s = 0.
    def check():
        nonlocal audit_s
        start=now()
        fork.require(engine.sim_frame==frame, "Unexpected render frame")
        if reference is not None:
            fork.check_equal(fork.summary(fork.state(engine)),reference,"Changed physical fields")
        audit_s += now()-start
    check()
    log=out/"STAGE.ndjson"
    offset=log.stat().st_size if log.exists() else 0
    start=now()
    engine.render(scene,frame,(320,180),mode="composite",final=True,samples=1,motion_blur=False,seed=0)
    pixels=engine.linear_comp()
    render_s=now()-start
    check()
    fork.require(pixels.shape==(180,320,4) and pixels.dtype==np.float16 and np.isfinite(pixels).all(),"Bad pixels")
    with log.open("rb") as stream:
        stream.seek(offset)
        count=sum(r["action"]=="batch_run_returned" and r["entry"]=="main" for r in map(json.loads,stream))
    fork.require(count>0,"Missing classic dispatch")
    result=dict(frame=frame,audit_s=audit_s,render_s=render_s,dispatches=count,
                state_sha256=None if reference is None else fork.json_hash(reference),
                pixel_sha256=hashlib.sha256(pixels.tobytes()).hexdigest())
    return pixels,result


def serve(source,out,cache):
    import wgpu
    from blackbody.engine.engine import Engine
    from blackbody.engine.gpu import GPU

    start=now()
    sdk=Path(os.environ["ProgramFiles(x86)"])/"Windows Kits/10/bin/10.0.26100.0/x64"
    hashes={name:hashlib.sha256((sdk/name).read_bytes()).hexdigest() for name in render.DLLS}
    compiler=dict(requested="Dxc",sdk="10.0.26100.0/x64",dll_sha256=hashes)
    warnings=render.CompilerWarnings()
    wgpu.logger.addHandler(warnings)
    fork.require(hashes==render.DLLS and render.module_path("dxcompiler.dll") is None,"Bad SDK")
    opts=dict(dx12_compiler="Dxc",dxc_path=str(sdk/"dxcompiler.dll"),dxc_max_shader_model=6.5)
    with os.add_dll_directory(str(sdk)):
        info=fork.select(source,compiler_options=opts)
        gpu=GPU(adapter_name=info["device"],backend=info["backend_type"])
        render.check_compiler(gpu,out,sdk,compiler,warnings)
        engine=Engine(gpu)
        with patch.object(engine,"step_frame",side_effect=RuntimeError("Unexpected physics update")):
            scene,reference,provenance=final.restore(engine,"heldout",None)
            pixels,ready=draw(engine,scene,168,out,reference)
            np.save(out/"warmup.npy",pixels,allow_pickle=False)
            publish(out/"READY.json",dict(ready,elapsed_s=now()-start,provenance=provenance))
            request=out/"request.json"
            idle=now()
            while not (out/"STOP").exists() and now()-idle<45*60:
                if not request.exists():
                    time.sleep(.01)
                    continue
                begin=now()
                req=json.loads(retry(request.read_bytes))
                frame=req["frame"]
                fork.require(1<=frame<=168 and not (out/"reply.json").exists(),"Bad request")
                packet=receive(req)
                loaded=now()
                reference=fork.summary(packet) if req["audit"] else None
                checked=now()
                fork.prepare(engine,scene)
                fork.restore(engine,scene,frame,packet)
                del packet
                restored=now()
                pixels,result=draw(engine,scene,frame,out,reference)
                np.save(out/"pixels.npy",pixels,allow_pickle=False)
                result["audit_s"]+=checked-loaded
                result.update(restore_s=restored-checked,decode_s=loaded-begin,elapsed_s=now()-begin)
                retry(request.unlink)
                publish(out/"reply.json",result)
                idle=now()
        render.check_compiler(gpu,out,sdk,compiler,warnings)
    return 0


if __name__=="__main__":
    images.main(serve,__file__)
