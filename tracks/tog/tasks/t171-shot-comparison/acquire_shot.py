"""Create the original checkpoint, then serve T171 trials from a warm solver."""
from pathlib import Path
import json
import sys
from time import perf_counter as now
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "t168-native-shot-continuation"))
import acquire as base
fork = base.fork


def prepare_source(source, work):
    start = now()
    card = fork.select(source)
    from blackbody.engine.engine import Engine
    from blackbody.engine.gpu import GPU
    from blackbody.io.simcache import write_entry
    gpu = GPU(adapter_name=card["device"], backend=card["backend_type"])
    assert card == base.read(base.TARGET / "heldout.json")["adapter"]
    engine = Engine(gpu)
    scene = fork.settings("default")
    scene.data["spread"]["burn_time"] = 10.
    fork.prepare(engine, scene)
    t0 = now()
    s = engine.solver
    init, uniform = s._init_burn, s._burn_obj_uniforms
    events, atlas, overhead = [], [], []

    def initialize(batch, prm):
        init(batch, prm)
        t = now()
        batch.submit(restart=True)
        atlas.append(s.read_burn_obj().copy())
        overhead.append(now()-t)

    def observe(dt, prm, douse):
        u = uniform(dt, prm, douse)
        t = now()
        if dt > 0:
            events.append(np.frombuffer(u.tobytes(),dtype="<f4").reshape(-1,4)[2,3])
        overhead.append(now()-t)
        return u

    with patch.object(s, "_init_burn", initialize), patch.object(s, "_burn_obj_uniforms", observe):
        fork.to_frame(engine, scene, 36)
    t1 = now()
    packet = fork.state(engine)
    t2 = now()
    assert len(atlas) == 1
    np.savez(work/"inputs.npz", initial=atlas[0], dt=np.asarray(events))
    write_entry(work/"source.bbc", packet)
    import os
    for name in ("source.bbc","inputs.npz"):
        with (work/name).open("r+b") as f:
            os.fsync(f.fileno())
    t3 = now()
    fork.check_equal(fork.summary(packet),base.read(base.SOURCE/"extended-36.json"), "source")
    with np.load(base.INVERSE/"evidence/endpoints.npz") as f:
        assert np.array_equal(f["dt"],events) and np.array_equal(f["initial"],atlas[0])
    result = dict(adapter=card, pin=fork.PIN, startup_s=t0-start, source_prefix_s=t1-t0,
                  hook_body_s=sum(overhead), readback_s=t2-t1, persist_s=t3-t2,
                  files={k:dict(bytes=(work/k).stat().st_size,sha256=base.sha_file(work/k))
                         for k in ("source.bbc","inputs.npz")})
    return engine, result


if __name__ == "__main__":
    source, work, out = map(Path,sys.argv[1:])
    out.mkdir(exist_ok=False)
    engine, receipt = prepare_source(source,work)
    fork.save(out/"SOURCE.json",receipt)
    print("Source ready", flush=True)
    import time
    deadline = now()+3600
    while not (work/"READY.json").exists() or not (HERE/"trials.py").exists():
        assert now()<deadline
        time.sleep(.25)
    import trials
    trials.run(engine,work,out,deadline)
