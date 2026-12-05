"""Start the non-aborting timer client if audit images fluctuate. Same target solver."""
from pathlib import Path
from multiprocessing.shared_memory import SharedMemory
import sys
from trials import base, fork, now, ORDER, deliver

if __name__=="__main__":
    source,work,out=map(Path,sys.argv[1:])
    start=now()
    adapter=fork.select(source)
    from blackbody.engine.engine import Engine
    from blackbody.engine.gpu import GPU
    from blackbody.io.simcache import read_entry
    assert adapter==base.read(out/"SOURCE.json")["adapter"]
    engine=Engine(GPU(adapter_name=adapter["device"],backend=adapter["backend_type"]))
    # Exercise both initialization paths before taking requests.
    scene=fork.settings("default")
    scene.data["spread"]["burn_time"]=10.
    fork.prepare(engine,scene)
    fork.to_frame(engine,scene,36)
    fork.check_equal(fork.summary(fork.state(engine)),base.read(base.SOURCE/"extended-36.json"),"warm")
    fork.prepare(engine,scene)
    fork.restore(engine,scene,36,read_entry(work/"source.bbc"))
    fork.to_frame(engine,scene,37)
    shm=SharedMemory(name="vg171",create=True,size=600*1024**2)
    shm.buf[::4096]=bytes(len(shm.buf[::4096]))
    fork.save(out/"TIMING-STARTUP.json",dict(startup_s=now()-start,order=ORDER))
    try:
        for i,arm in enumerate(ORDER):
            deliver(engine,arm,f"trial{i+1}",shm,work,out,start+2250,False)
    finally:
        shm.close()
        shm.unlink()
