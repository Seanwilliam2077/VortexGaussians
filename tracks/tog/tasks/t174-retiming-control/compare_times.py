"""Compare original recorded frames only. The default independently verifies the saved results."""
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
from time import perf_counter as now

import numpy as np

HERE=Path(__file__).resolve().parent
DATA=HERE.parent/"t173-site-window"/"evidence"
sys.path.insert(0,str(HERE.parent/"t156-rendered-surface-edits"))
from score_images import display

ARMS=("rebuilt","forward")


def need(ok,text):
    if not ok:
        raise ValueError(text)


def digest(x):
    return hashlib.sha256(x).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def arm(name):
    masks=[]
    sites=None
    with gzip.open(DATA/(name+".jsonl.gz"),"rb") as stream:
        rows=[json.loads(r) for r in stream]
    need([r["frame"] for r in rows]==list(range(36,169)),"Wrong range")
    with gzip.open(DATA/(name+"-atlas.gz"),"rb") as stream:
        current=np.zeros(rows[0]["atlas"]["shape"],"<u2")
        for row in rows:
            current ^= np.frombuffer(stream.read(current.nbytes),"<u2").reshape(current.shape)
            need(digest(current)==row["atlas"]["sha256"],"Wrong material")
            atlas=current.view("<f2").reshape(-1,4)
            eligible=np.flatnonzero(atlas[:,2]>.5)
            if sites is None:
                sites=eligible
            need(np.array_equal(sites,eligible),"Changed eligibility")
            masks.append(atlas[sites,0]<=0)
        need(not stream.read(1),"Unexpected trailer")
    meta=read(DATA/(name+".json"))
    with np.load(DATA/(name+".npz"),allow_pickle=False) as f:
        rgba=f["rgba"]
    need(rgba.shape==(27,180,320,4) and rgba.dtype==np.float16 and np.isfinite(rgba).all()
         and digest(rgba)==meta["rgba_sha256"],"Wrong image series")
    for frame,img,item in zip(range(142,169),rgba,meta["frames"],strict=True):
        need(frame==item["frame"] and item["pixel_sha256"]==digest(img)
             and item["state_sha256"]==rows[frame-36]["physical_sha256"],"Wrong render receipt")
    codes=display(rgba[...,:3].astype(float)).reshape(27,-1)
    masks=np.array(masks)
    return sites,masks,codes,dict(eligible_indices=digest(sites.astype("<u4")),masks=digest(masks),
                                  linear_rgba=digest(rgba),display_rgb=digest(codes))


def matrices(masks,images,alternate):
    a,b=masks
    x,y=images
    if alternate:
        # Independent representation and reductions, including trailing bit padding.
        aa,bb=np.packbits(a,axis=1),np.packbits(b,axis=1)
        hist=np.array([k.bit_count() for k in range(256)],np.uint8)
        distance=np.stack([hist[row ^ bb].sum(axis=1) for row in aa])
        sad=np.stack([(np.maximum(row,y)-np.minimum(row,y)).sum(axis=1) for row in x])
    else:
        distance=np.stack([np.count_nonzero(row!=b,axis=1) for row in a])
        wide=y.astype(np.int16)
        sad=np.stack([np.abs(row-wide).sum(axis=1) for row in x])
    u,v=a.sum(axis=1),b.sum(axis=1)
    gap=np.abs(u[:,None]-v[None,:])
    need((distance>=gap).all() and (distance<=a.shape[1]).all() and (sad<=255*x.shape[1]).all(),
         "Invalid distances")
    return dict(mask_xor=distance.astype("<u2"),count_gap=gap.astype("<u2"),rgb_sad=sad.astype("<u4"),
                target_counts=u.astype("<u2"),forward_counts=v.astype("<u2"))


def analyze(name,arr,start,include):
    picks=np.argmin(arr,axis=1)
    best=np.min(arr,axis=1)
    same=arr.diagonal()
    ties=np.count_nonzero(arr==best[:,None],axis=1)
    table=[[name,i+start,picks[i]+start,ties[i],same[i],best[i]] for i in range(len(picks))]
    def summary(take):
        b,s=best[take],same[take]
        return dict(frames=len(b),same_sum=int(s.sum()),best_sum=int(b.sum()),
                    same_exact=int(np.count_nonzero(s==0)),best_exact=int(np.count_nonzero(b==0)),
                    improved_frames=int(np.count_nonzero(b<s)),fraction_remaining=float(b.sum()/s.sum()))
    data=dict(all=summary(slice(None)),terminal=dict(pick=int(picks[-1])+start,ties=int(ties[-1]),
                                                     same=int(same[-1]),best=int(best[-1])))
    if include is not None:
        data["nonempty"]=summary(include)
    return data,table


def compute(alternate):
    sites,masks,images,receipts=zip(*(arm(name) for name in ARMS))
    need(np.array_equal(*sites) and len(sites[0])==19326,"Different texels")
    mats=matrices(masks,images,alternate)
    report=dict(inputs=dict(zip(ARMS,receipts)),sites=len(sites[0]),target_final=int(mats["target_counts"][-1]),
                forward_final=int(mats["forward_counts"][-1]))
    buf=io.StringIO()
    writer=csv.writer(buf,lineterminator="\n")
    writer.writerow(["metric","target","earliest_best_forward","ties","same_error","best_error"])
    for key in ("mask_xor","count_gap","rgb_sad"):
        metric,table=analyze(key,mats[key],142 if key=="rgb_sad" else 36,
                             None if key=="rgb_sad" else mats["target_counts"]>0)
        writer.writerows(table)
        end=metric["terminal"]
        if key!="rgb_sad":
            j=end["pick"]-36
            end.update(forward_count=int(mats["forward_counts"][j]),
                       site_disagreements=int(mats["mask_xor"][-1,j]))
        else:
            summary=metric["all"]
            for label in ("same","best"):
                summary[label+"_mae"]=summary[label+"_sum"]/images[0].size
        report[key]=metric
    return mats,report,buf.getvalue().encode()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=HERE/"evidence")
    p.add_argument("--save",action="store_true")
    args=p.parse_args()
    out=args.out
    started=now()
    if args.save:
        out.mkdir(exist_ok=False)
    mats,report,rows=compute(alternate=not args.save)
    need(now()-started<=90,"Exceeded budget")
    if args.save:
        np.savez_compressed(out/"matrices.npz",**mats)
        (out/"picks.csv").write_bytes(rows)
        (out/"SCORE.json").write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    else:
        need(rows==(out/"picks.csv").read_bytes() and report==read(out/"SCORE.json"),"Changed score")
        with np.load(out/"matrices.npz",allow_pickle=False) as f:
            need(set(f.files)==set(mats) and all(np.array_equal(f[k],v) for k,v in mats.items()),"Wrong matrix")
    print({k:v for k,v in report.items() if k!="inputs"})
    print("elapsed_s",now()-started)


if __name__=="__main__":
    main()
