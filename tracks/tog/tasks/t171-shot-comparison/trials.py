"""Independent warm requests. A local TIME marker enables the paired trials."""
import hashlib
import json
from multiprocessing.shared_memory import SharedMemory
import os
import pickle
import subprocess
import sys
import time

import numpy as np

from acquire_shot import HERE, base, fork, now
sys.path.insert(0, str(HERE.parent/"t156-rendered-surface-edits"))
from score_images import display

ARMS = ("forward", "rebuilt", "ordinary")
ORDER = ("rebuilt","ordinary","ordinary","rebuilt","ordinary","rebuilt","rebuilt","ordinary")


def retry(call):
    stop = now()+2
    while True:
        try:
            return call()
        except PermissionError:
            if now() >= stop:
                raise
            time.sleep(.005)


def draw(packet,frame,audit,shm,work,deadline):
    message = pickle.dumps(packet,protocol=5)
    n = len(message)
    shm.buf[:n] = message
    del message
    tmp = work/"call.tmp"
    tmp.write_text(json.dumps(dict(length=n,frame=frame,audit=audit)))
    retry(lambda:tmp.replace(work/"request.json"))
    reply = work/"reply.json"
    stop = min(deadline, now()+90)
    while not reply.exists():
        assert now()<stop, "Renderer timeout"
        time.sleep(.01)
    item = retry(lambda:base.read(reply))
    retry(reply.unlink)
    pixels = np.load(work/"pixels.npy")
    assert item["frame"]==frame and item["dispatches"]>=1
    return pixels,item


def encode(pixels,path):
    rgb = display(pixels[..., :3].astype(np.float64))
    subprocess.run(["ffmpeg","-v","error","-n","-f","rawvideo","-pix_fmt","rgb24",
                    "-s","320x180","-r","24","-i","pipe:0","-c:v","libx264",
                    "-threads","1","-crf","11","-pix_fmt","yuv420p",
                    "-movflags","+faststart",str(path)],input=rgb.tobytes(),check=True,timeout=25)
    with path.open("r+b") as f:
        os.fsync(f.fileno())


def deliver(engine,arm,name,shm,work,out,deadline,audit):
    from blackbody.io.simcache import read_entry
    refs = {r["frame"]:r for r in map(json.loads,(base.HERE/"evidence"/(arm+".jsonl")).read_text().splitlines())}
    rows, images = [], []
    print(name, flush=True)
    t0 = now()
    scene = fork.settings("default")
    scene.data["spread"]["burn_time"] = 7.5
    fork.prepare(engine,scene)
    t1 = now()
    loaded = inverted = t1
    if arm=="ordinary":
        fork.to_frame(engine,scene,36)
    else:
        packet = read_entry(work/"source.bbc")
        loaded = now()
        if arm=="rebuilt":
            with np.load(work/"inputs.npz") as data:
                packet["state"]["burn_obj"],_ = base.recover(packet["state"]["burn_obj"],data["initial"],data["dt"])
        inverted = now()
        fork.restore(engine,scene,36,packet)
        del packet
    t2 = now()
    if audit:
        fork.check_equal(fork.summary(fork.state(engine)),refs[36]["physical"],name+" prefix")
    fork.to_frame(engine,scene,141)
    t3 = now()
    for frame in range(142,169):
        assert now()<deadline
        a = now()
        fork.to_frame(engine,scene,frame)
        b = now()
        packet = fork.state(engine)
        c = now()
        pixels,item = draw(packet,frame,audit,shm,work,deadline)
        if audit:
            ref = refs[frame]
            physical = fork.summary(packet)
            assert fork.json_hash(physical)==item["state_sha256"]
            assert physical["state"]["p"]["sha256"]==ref["pressure"]
            assert physical["state"]["burn_obj"]["sha256"]==ref["atlas"]["sha256"]
            if "physical" in ref:
                fork.check_equal(physical,ref["physical"],name+str(frame))
            item["full_reference"] = "physical" in ref
        if frame==168:
            terminal=packet
        del packet
        item.update(advance_s=b-a,readback_s=c-b,transfer_render_s=now()-c)
        rows.append(item)
        images.append(pixels)
    t4 = now()
    arr = np.stack(images)
    file = work/(name+".mp4")
    encode(arr,file)
    end = now()
    inventory=fork.summary(terminal)
    fork.check_equal(inventory,refs[168]["physical"],name+" terminal")
    result = dict(arm=arm,audit=audit,total_s=end-t0,setup_s=t1-t0,prefix_s=t2-t1,
                  terminal_sha256=fork.json_hash(inventory),
                  load_s=loaded-t1,invert_s=inverted-loaded,to141_s=t3-t2,
                  shot_s=t4-t3,encode_s=end-t4,frames=rows,
                  rgba_sha256=hashlib.sha256(arr.tobytes()).hexdigest(),
                  movie_sha256=base.sha_file(file))
    fork.save(out/(name+".json"),result)
    for frame,item in zip(arr,rows):
        assert hashlib.sha256(frame.tobytes()).hexdigest()==item["pixel_sha256"]
    if audit:
        np.savez_compressed(out/(arm+".npz"),rgba=arr)
    else:
        with np.load(out/"ordinary.npz") as f:
            original=f["rgba"]
        delta=original.view("<u2") ^ arr.view("<u2")
        if delta.any():
            np.savez_compressed(out/(name+"-xor.npz"),xor=delta)
        # Keep distinct encoded outcomes. Equality is scored independently.
        if base.sha_file(work/"ordinary.mp4") != result["movie_sha256"]:
            import shutil
            shutil.copyfile(file,out/(name+".mp4"))
    print(name,result["total_s"], result["rgba_sha256"],flush=True)


def run(engine,work,out,deadline):
    fork.save(out/"RENDER.json",retry(lambda:base.read(work/"READY.json")))
    shm = SharedMemory(name="vg171",create=True,size=600*1024**2)
    try:
        for arm in ARMS:
            deliver(engine,arm,arm,shm,work,out,deadline,True)
        while not (work/"TIME").exists():
            if (work/"STOP").exists() or (work/"END_AUDIT").exists() or now()>deadline:
                return
            time.sleep(.25)
        for i,arm in enumerate(ORDER):
            deliver(engine,arm,f"trial{i+1}",shm,work,out,deadline,False)
    finally:
        shm.close()
        shm.unlink()
