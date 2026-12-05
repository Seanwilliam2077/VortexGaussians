"""Audit the precommitted 7.5 s prediction against an independent native trajectory."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
from predict import HERE, SOURCE, TASKS, RATE, admission, digest, file_id, hashes, iterate, material_stream, read


def need(condition, msg):
    if not condition:
        raise ValueError(msg)


def load(folder, arm):
    rows=[json.loads(line) for line in (folder/(arm+".jsonl")).read_bytes().splitlines()]
    return tuple([r for r in rows if r["kind"]==kind] for kind in ("update","burn_uniform","frame_end"))


def different(left, right):
    return [group+"."+key for group in sorted(set(left)|set(right))
            for key in sorted(set(left[group])|set(right[group]))
            if left[group].get(key)!=right[group].get(key)]


def compare_trajectory(folder, pred, actual):
    names=list(pred["predictions"][0]["methods"])
    scores={m:dict(exact=0,first_mismatch=None,total_wrong_words=0,terminal_wrong_words=None) for m in names}
    records=[]
    historical=read(TASKS/"t160-burning-plateau/evidence/SCORE.json")["observed"]
    recorded_indices={r["index"] for r in historical}
    for n,src,methods in iterate():
        native,mat=next(actual)
        frozen=pred["predictions"][n]
        need(all(native[k]==src[k]==frozen[k] for k in ("index","frame","substep")),"Unaligned target material")
        wrong={}
        for method,a in methods.items():
            need(hashes(a)==frozen["methods"][method], "Frozen prediction changed")
            bits=a.view("<u2")
            native_bits=mat.view("<u2")
            mask=bits!=native_bits
            count=int(mask.sum())
            result=scores[method]
            wrong[method]=count
            if count and result["first_mismatch"] is None:
                pos=np.unravel_index(np.argmax(mask),mask.shape)
                result["first_mismatch"]=dict(boundary=n,zyxc=list(map(int,pos)),
                                              predicted=int(bits[pos]),actual=int(native_bits[pos]))
            result["total_wrong_words"]+=count
            result["exact"]+=int(count==0)
            result["terminal_wrong_words"]=count
        records.append(dict(index=n,original_common_boundary=n in recorded_indices,wrong=wrong))
    need(len(records)==113 and sum(r["original_common_boundary"] for r in records)==49, "Unexpected observation count")
    with np.load(HERE/"forecast/predicted-frame36.npz",allow_pickle=False) as forecast:
        need(hashes(forecast["atlas"])==pred["predictions"][-1]["methods"]["event_replay"], "Terminal forecast payload changed")
    return scores, records, mat


def score(folder, private=None):
    admission()
    path=HERE/"forecast/PREDICTIONS.json"
    pred=read(path)
    need(all(file_id(TASKS/key)==value for key,value in pred["inputs"].items()), "Forecast input identity changed")
    need(file_id(HERE/"forecast/predicted-frame36.npz")==pred["terminal_payload_sha256"],"Forecast payload changed")
    meta, primary=read(folder/"heldout.json"),read(SOURCE/"extended.json")
    exit_info=read(folder/"heldout-exit.json")
    need(exit_info["exit"]==0 and not exit_info["expired"] and meta["elapsed_s"]<=exit_info["wall_s"]<=420 and
         meta["status"]=="complete" and meta["prediction_sha256"]==file_id(path), "Missing qualified native process")
    need(all(meta[k]==primary[k] for k in ("pin","adapter","features","dims","fine_upres")),"Setup changed")
    scene=read(folder/"heldout-scene.json")
    need(hashlib.sha256(json.dumps(scene,sort_keys=True,separators=(",",":")).encode()).hexdigest()==
         meta["scene"]==meta["packet"]["scene"], "Unbound native scene")
    need(scene["sections"]["spread"]["burn_time"]==7.5 and meta["packet_decoded_equal"],"Native duration or packet changed")
    scene["sections"]["spread"]["burn_time"]=10.
    need(scene==read(SOURCE/"extended-scene.json"),"More than the duration changed")
    steps,uniforms,frames=load(folder,"heldout")
    source,_,sf=load(SOURCE,"extended")
    need(len(steps)==len(uniforms)==meta["updates"] and [f["frame"] for f in frames]==list(range(1,38)) and
         all(sum(u["frame"]==f["frame"] for u in steps)==f["substep"] for f in frames),"Incomplete substep ledger")
    need(all(a["index"]==i and b["index"]==i and a["rate_f32"]==b["rate_f32"]==RATE and
             a["dt_f32"]==b["dt_f32"]==np.float32(a["dt"]) for i,(a,b) in enumerate(zip(steps,uniforms))),
         "Native material uniforms differ")
    need(len(source)==112 and frames[35]["index"]==112 and
         all(all(r[k]==s[k] for k in ("index","dt","dt_f32","frame","substep","forcing"))
             for r,s in zip(steps[:112],source,strict=True)), "Non-edit forcing or schedule differs")
    ember_frames=[r["frame"] for r,s in zip(frames[:36],sf,strict=True) if r["embers"]!=s["embers"]]
    lower=.75
    for i,u in enumerate(steps):
        need(0<u["dt_f32"]<=float(np.float32(1/24)), "Invalid native dt")
        # Use the 5 s original's maximum reciprocal across all three runs, including the frame-37 comparison.
        lower=np.nextafter(lower-float(np.float32(.2))*u["dt_f32"]-2**-10-2**-20,-np.inf)
        if i==111:
            lower36=float(lower)
    need(lower>np.float32(.15),"The prior plateau guard expired")
    actual=material_stream(folder,"heldout")
    methods,rows,mat=compare_trajectory(folder,pred,actual)
    state36=read(folder/"heldout-36.json")
    state37=read(folder/"heldout-37.json")
    suffix=list(actual)
    need(len(suffix)==len(steps)-112 and digest(suffix[-1][1])==state37["state"]["burn_obj"]["sha256"] and
         digest(mat)==state36["state"]["burn_obj"]["sha256"], "Unbound complete-frame observations")
    end=copy.deepcopy(read(SOURCE/"extended-36.json"))
    source_diffs=different(end,state36)
    end["state"]["burn_obj"]["sha256"]=pred["predictions"][-1]["methods"]["event_replay"]["atlas"]
    mismatch36=different(end,state36)
    historical=read(TASKS/"t154-native-surface-fork/evidence/generate.json")["ordinary"]["default"]["37"]
    mismatch37=different(historical,state37)
    source_final=list(material_stream(SOURCE,"extended"))[-1][1]
    source_words=(source_final.view("<u2")!=mat.view("<u2")).sum(axis=(0,1,2)).tolist()
    if private is not None:
        need(private.stat().st_size==meta["packet"]["bytes"] and file_id(private)==meta["packet"]["sha256"],
             "Private packet changed")
    passed=(methods["event_replay"]["exact"]==113 and not ember_frames and not mismatch36 and
            source_diffs==mismatch37==["state.burn_obj"] and source_words[0]>0 and not any(source_words[1:]))
    return dict(status="pass" if passed else "fail",prediction_sha256=meta["prediction_sha256"],
                updates36=112,updates37=len(steps),fuel_lower_bound36=lower36,fuel_lower_bound37=float(lower),
                frame_end_ember_mismatches=ember_frames,source36_changed=source_diffs,changed_source_material_words=source_words,
                reconstructed36_mismatches=mismatch36,ordinary5s_vs_heldout37_changed=mismatch37,
                packet=meta["packet"],methods=methods,wall_s=exit_info["wall_s"],boundaries=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence",type=Path,default=HERE/"evidence")
    p.add_argument("--private",type=Path)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    result=score(args.evidence,args.private)
    dest=args.evidence/"SCORE.json"
    if args.write:
        dest.write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    else:
        need(read(dest)==result,"Saved score differs")
    print(json.dumps({k:v for k,v in result.items() if k!="boundaries"},indent=2))
