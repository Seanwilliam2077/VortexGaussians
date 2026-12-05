"""Matched recovery costs in the same native delivery implementation as T171."""
from pathlib import Path
from multiprocessing.shared_memory import SharedMemory
import sys
import shutil
import time
import hashlib
from unittest.mock import patch

import numpy as np
HERE=Path(__file__).resolve().parent
PREV=HERE.parent/"t171-shot-comparison"
sys.path[:0]=[str(PREV),str(HERE.parent/"t170-endpoint-query-cost")]
from trials import base, fork, deliver, retry, now
import endpoint

def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()

def run(source,work,out,ordinary):
    assert ordinary in ("B","F")
    start=now()
    out.mkdir()
    scratch=work/"scratch"
    scratch.mkdir()
    expected=base.read(PREV/"evidence/SOURCE.json")
    for k,v in expected["files"].items():
        assert base.sha_file(work/k)==v["sha256"]
    assert base.sha_file(work/"ordinary.mp4")==base.sha_file(PREV/"evidence/delivery.mp4")
    shutil.copyfile(PREV/"evidence/ordinary.npz",scratch/"ordinary.npz")
    adapter=fork.select(source)
    from blackbody.engine.engine import Engine
    from blackbody.engine.gpu import GPU
    from blackbody.io.simcache import read_entry
    assert adapter==expected["adapter"]
    engine=Engine(GPU(adapter_name=adapter["device"],backend=adapter["backend_type"]))
    scene=fork.settings("default")
    scene.data["spread"]["burn_time"]=7.5
    target=base.read(base.TARGET/"heldout-36.json")
    event_hash=base.sha_file(HERE.parent/"t161-late-burn-duration/evidence/first-debit.bin")
    traces=[]
    def recover(primary,initial,dt):
        events,stats=endpoint.infer(np.ascontiguousarray(initial[...,0]),primary,dt,route)
        mat=endpoint.material(primary,events,dt,7.5)
        traces.append((events,mat,stats))
        return mat,stats

    def check():
        events,mat,stats=traces.pop()
        assert not traces and sha(events)==event_hash and sha(mat)==target["state"]["burn_obj"]["sha256"]
        return dict(events_sha256=sha(events),material_sha256=sha(mat),stats=stats)

    for route in ("I",ordinary):
        fork.prepare(engine,scene)
        packet=read_entry(work/"source.bbc")
        with np.load(work/"inputs.npz") as f:
            packet["state"]["burn_obj"],_=recover(packet["state"]["burn_obj"],f["initial"],f["dt"])
        check()
        fork.restore(engine,scene,36,packet)
        fork.check_equal(fork.summary(fork.state(engine)),target,"native prefix "+route)
        fork.to_frame(engine,scene,37)
        del packet
    order=["I",ordinary,ordinary,"I",ordinary,"I","I",ordinary]
    startup=now()-start
    while not (work/"READY.json").exists():
        assert now()<start+600
        time.sleep(.2)
    ready=retry(lambda:base.read(work/"READY.json"))
    fork.save(out/"START.json",dict(order=order,solver_startup_s=startup,renderer=ready,
                                  qualified_target=fork.json_hash(target),inputs=expected["files"]))
    shm=SharedMemory(name="vg171",create=True,size=600*1024**2)
    shm.buf[::4096]=bytes(len(shm.buf[::4096]))
    try:
        with patch.object(base,"recover",recover):
            for i,route in enumerate(order,1):
                name=f"trial{i}"
                deliver(engine,"rebuilt",name,shm,work,scratch,start+1450,False)
                report=base.read(scratch/(name+".json"))
                report.update(route=route,recovery=check())
                for ext in ("-xor.npz",".mp4"):
                    path=scratch/(name+ext)
                    if path.exists():
                        shutil.copyfile(path,out/path.name)
                fork.save(out/(name+".json"),report)
    finally:
        shm.close()
        shm.unlink()

if __name__=="__main__":
    source,work,out=map(Path,sys.argv[1:4])
    try:
        run(source,work,out,sys.argv[4])
    finally:
        (work/"STOP").touch()
