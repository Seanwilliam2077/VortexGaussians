"""Independent replay of every candidate start. No simulation or author code required."""
import hashlib
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parent

def sha(array):
    return hashlib.sha256(array.tobytes()).hexdigest()

def store(v):
    y=np.maximum(v,0).astype("<f2")
    return np.where(y.astype("<f4") > v,np.nextafter(y,np.float16(0)),y).astype("<f2")

def debit(x,rate,dt):
    separate=store(x.astype("<f4")-rate*dt)
    exact=x.astype("<f8")-float(rate)*float(dt)
    for side in [-np.inf,np.inf]:
        assert np.array_equal(store(np.nextafter(exact,side).astype("<f4")),separate)
    return separate

def check():
    with np.load(ROOT/"inputs.npz",allow_pickle=False) as f:
        x0=f["initial"][...,0].flatten()
        initial=sha(f["initial"])
        source=f["terminal"]
        dt=f["dt"]
    truth=json.loads((ROOT/"reference.json").read_bytes())
    assert initial==truth["initial"] and sha(source)==truth["source"] and sha(dt)==truth["schedule"]
    assert len(dt)==112 and dt.dtype==np.dtype("<f4")
    assert np.all((dt>0)&(dt<=np.float32(1/24)))
    y=source[...,0].flatten()
    idx=np.flatnonzero(x0!=y)
    x=x0[idx]
    r=np.float32(.1)
    half=np.arange(13681,15617,dtype="<u2").view("<f2")
    for d in np.unique(dt):
        z=debit(half,r,d)
        assert np.all(z<half) and np.all(z[1:]>z[:-1])
    # At step k, rows 0..k are burning. The last row never loses fuel.
    candidates=np.tile(x,(len(dt)+1,1))
    for k,d in enumerate(dt):
        candidates[:k+1]=debit(candidates[:k+1],r,d)
    assert np.all(candidates[1:]>candidates[:-1])
    hits=candidates==y[idx]
    assert np.all(hits.sum(axis=0)==1)
    first=hits.argmax(axis=0)
    events=np.empty(len(idx),dtype=[("site","<u4"),("step","<u2"),("fuel","<f2")])
    events["site"],events["step"],events["fuel"]=idx,first,x
    events.sort(order=["step","site"])
    assert sha(events)==truth["events"]
    for duration,digest in truth["targets"].items():
        target=source.copy().reshape(-1,4)
        fuel=x.copy()
        bound=x.astype(float)
        rate=np.float32(1/float(duration))
        for k,d in enumerate(dt):
            hot=first<=k
            bound[hot]=np.nextafter(bound[hot]-float(max(rate,r))*float(d)-2**-10-2**-20,-np.inf)
            assert np.all(bound>np.float32(.15))
            fuel[hot]=debit(fuel[hot],rate,d)
        target[idx,0]=fuel
        assert sha(target)==digest
        print(duration, len(events), float(bound.min()), digest)

if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Run Python without -O to enable checks")
    check()
