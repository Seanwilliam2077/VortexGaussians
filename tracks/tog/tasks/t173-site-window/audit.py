"""CPU audit of all captured material, clocks, render receipts and physical hashes."""
import argparse
import copy
import gzip
import json

import predict as p
from predict import require,np

ARMS=("ordinary","rebuilt","forward")
FRAMES=range(36,169)


def inputs(out):
    prediction,atlas=p.public()
    require(prediction==p.read(p.HERE/"forecast/PREDICTION.json") and prediction["status"]=="sealed",
            "Changed CPU forecast")
    with np.load(p.HERE/"forecast/atlas.npz",allow_pickle=False) as f:
        require(p.sha(f["atlas"])==p.sha(atlas),"Changed forecast pixels")
    meta=p.read(p.HERE/"forecast/NATIVE.json")
    require(meta["scene"]==prediction["scene"] and meta["features"]==p.read(p.SOURCE/"extended.json")["features"],
            "Changed target")
    exit=p.read(out/"EXIT.json")
    require(exit["forecast"]==p.sha((p.HERE/"forecast/PREDICTION.json").read_bytes()) and
            exit["files"]==p.read(p.T/"t171-shot-comparison/evidence/SOURCE.json")["files"] and
            exit["elapsed_s"]<=exit["limit_s"]==1080 and exit["status"]=="complete"
            and exit["exits"]==dict(render=0,simulation=0) and tuple(exit["arms"])==ARMS, "Unqualified run")
    warm=p.read(out/"READY.json")
    baseline=p.read(p.T/"t171-shot-comparison/evidence/RENDER.json")
    require(warm["provenance"]==baseline["provenance"] and warm["dispatches"]>=1,"Changed warmup")
    comp=p.read(out/"COMPILER.json")
    require(comp["expected_compiler_loaded"] and comp["requested"]=="Dxc"
            and not comp["compiler_warnings"],"Compiler fallback")
    return prediction


def rows(name,out):
    with gzip.open(out/(name+".jsonl.gz"),"rb") as log:
        ledger=list(map(json.loads,log))
    require([r["frame"] for r in ledger]==list(FRAMES),"Incomplete ledger")
    return ledger


def validate(r,forecast,steps):
    phys=r["physical"]
    require(r["physical_sha256"]==p.digest(phys)
            and r["pressure"]==phys["state"]["p"]["sha256"]
            and r["atlas"]==phys["state"]["burn_obj"],"Changed inventory")
    clock=np.array(r["dt_f32_words"],dtype="<u4").view("<f4")
    uploaded=r["rate_f32_words"]
    require(len(clock)==len(uploaded) and all(a==int(forecast["rate_word"],16) for a in uploaded)
            and np.all((clock>0)&(clock<=np.float32(1/24)))
            and steps+len(clock)==phys["state"]["steps"],"Rate or clock mismatch")
    if r["frame"]==36 and steps==0:
        require(p.sha(clock)==forecast["schedule"],"Prefix clock mismatch")
    return steps+len(clock)


def arm(name,out,forecast,ledger):
    meta=p.read(out/(name+".json"))
    require(meta["audit"] and meta["arm"]==name and meta["duration"]==1.6 and meta["scene"]==forecast["scene"]
            and len(meta["frames"])==27 and meta["terminal_sha256"]==ledger[-1]["physical_sha256"],"Wrong arm")
    with np.load(out/(name+".npz"),allow_pickle=False) as f:
        pixels=f["rgba"]
    require(pixels.shape==(27,180,320,4) and pixels.dtype==np.float16 and np.isfinite(pixels).all()
            and p.sha(pixels)==meta["rgba_sha256"],"Wrong pixels")
    expected=p.read(p.SOURCE/"extended-36.json") if name=="forward" else forecast["physical"]
    require(ledger[0]["physical"]==expected,"Wrong branch input")
    words=np.zeros(expected["state"]["burn_obj"]["shape"],dtype="<u2")
    steps=0 if name=="ordinary" else 112
    summary=dict(subthreshold_lit_first=None,exhausted_first=None,shot_sha256=meta["rgba_sha256"])
    with gzip.open(out/(name+"-atlas.gz"),"rb") as stream:
        for frame,r in zip(FRAMES,ledger,strict=True):
            steps=validate(r,forecast,steps)
            words ^= np.frombuffer(stream.read(words.nbytes),dtype="<u2").reshape(words.shape)
            require(r["atlas"]==dict(dtype="<f2",shape=list(words.shape),sha256=p.sha(words)),"Bad material")
            arr=words.view("<f2")
            x,y,z=arr[...,0],arr[...,1],arr[...,2]
            eligible=z>.5
            subthreshold=int(np.count_nonzero(eligible & (y>=1) & (x>0) & (x.astype(float)<forecast["threshold"])))
            exhausted=int(np.count_nonzero(eligible & (x<=0)))
            if summary["subthreshold_lit_first"] is None and subthreshold:
                summary["subthreshold_lit_first"]=frame
            if summary["exhausted_first"] is None and exhausted:
                summary["exhausted_first"]=frame
            if frame>=142:
                item=meta["frames"][frame-142]
                require(item["frame"]==frame and item["full_reference"] and item["dispatches"]>=1
                        and item["audit_s"]>0 and item["scene_sha256"]==forecast["scene"]
                        and item["state_sha256"]==r["physical_sha256"]
                        and item["pixel_sha256"]==p.sha(pixels[frame-142]),"Bad render transfer")
        require(not stream.read(1),"Trailing material")
    require(steps-(0 if name=="ordinary" else 112)==meta["uploads"],"Missing uploads")
    summary.update(steps=steps,uploads=meta["uploads"],exhausted_final=exhausted,terminal=meta["terminal_sha256"])
    return summary


def audit(out):
    forecast=inputs(out)
    ledger={name:rows(name,out) for name in ARMS}
    summaries={name:arm(name,out,forecast,ledger[name]) for name in ARMS}
    departures={}
    for ordinary,rebuilt,forward in zip(*(ledger[n] for n in ARMS),strict=True):
        require(ordinary["physical"]==rebuilt["physical"] and
                (ordinary["frame"]==36 or ordinary["dt_f32_words"]==rebuilt["dt_f32_words"]), "Continuation mismatch")
        a,b=ordinary["physical"],forward["physical"]
        for k in ("burn_obj","vel","p","scal","scal_fine","steps","burn","thermal","ember_state"):
            left,right=(a,b) if k in ("thermal","ember_state") else (a["state"],b["state"])
            if left[k]!=right[k]:
                departures.setdefault(k,ordinary["frame"])
    for key in ("rate_f32_words","pressure","physical_sha256"):
        r=copy.deepcopy(ledger["ordinary"][0])
        r[key]=[] if key=="rate_f32_words" else ""
        try:
            validate(r,forecast,0)
        except ValueError:
            pass
        else:
            raise ValueError("Forged record accepted")
    return dict(status="pass",physical_matches=133,verified_atlases=399,verified_composites=81,
                forged_records_rejected=3,ordinary_vs_forward_first_differing_frame=departures,arms=summaries)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save",action="store_true")
    parser.add_argument("--out",type=p.Path,default=p.HERE/"evidence")
    args=parser.parse_args()
    result=audit(args.out)
    path=args.out/"PHYSICAL_SCORE.json"
    if args.save:
        require(not path.exists(),"Score exists")
        p.save(path,result)
    else:
        require(p.read(path)==result,"Changed score")
    print(json.dumps(result,indent=2))
