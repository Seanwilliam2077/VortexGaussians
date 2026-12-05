"""Rebuild native frame records and compare original, retrospective and forward-only edits."""
import argparse
import json
from pathlib import Path
import zlib

import numpy as np

from acquire import ARMS, CAPACITY, HERE, INVERSE, SAMPLES, SOURCE, TARGET, fork, invert, read, recover, sha_file

need=fork.require
GAS={"state.vel","state.p","state.scal","state.scal_fine","state.aux","state.chem"}


def material(a):
    fuel,eta,flag,smoke=np.moveaxis(a.astype(np.float32),-1,0)
    active=flag>.5
    lit=active & (fuel>0) & (eta>=1)
    smouldering=active & ~lit & (smoke>0)
    key=np.where(lit,np.minimum(fuel,np.float32(.15)),np.where(smouldering,-smoke,0.))
    measures=dict(lit=int(lit.sum()),plateau=int((lit & (fuel>=np.float32(.15))).sum()),
                  exhausted=int((active & (fuel<=0)).sum()),smouldering=int(smouldering.sum()),
                  min_eligible_fuel=float(fuel[active].min()))
    return measures,key


def rows(root,arm):
    rows=[json.loads(s) for s in (root/(arm+".jsonl")).read_bytes().splitlines()]
    need([r["frame"] for r in rows]==list(range(36,169)),"Incomplete frame stream")
    previous=None
    with (root/(arm+"-atlas.zlib")).open("rb") as stream:
        for r in rows:
            x=r["atlas"]
            need(stream.tell()==x["offset"] and x["shape"]==[7,129,72,4] and x["dtype"]=="<f2","Payload index")
            delta=np.frombuffer(zlib.decompress(stream.read(x["size"])),dtype=np.uint8)
            previous=delta if previous is None else previous^delta
            mat=previous.view("<f2").reshape(x["shape"])
            need(invert.sha(mat)==x["sha256"] and np.isfinite(mat).all(),"Atlas bytes differ")
            need(("physical" in r)==(r["frame"] in SAMPLES),"Wrong checkpoint sampling")
            if "physical" in r:
                st=r["physical"]["state"]
                need(st["p"]["sha256"]==r["pressure"] and st["burn_obj"]["sha256"]==x["sha256"] and
                     all(st[k]==r[k] for k in ("steps","max_speed","time")), "Unbound frame receipt")
            measures,signature=material(mat)
            yield r,mat,measures,signature
        need(not stream.read(1),"Extra atlas bytes")


def fields(a,b):
    need(set(a)==set(b)=={"state","thermal","ember_state"},"Missing physical inventory")
    return sorted(f"{grp}.{k}" for grp in a for k in set(a[grp]) | set(b[grp]) if a[grp].get(k)!=b[grp].get(k))


def assess(a,b):
    ra,ma,_,ka=a
    rb,mb,_,kb=b
    changed=(ma.view("<u2")!=mb.view("<u2")).sum(axis=(0,1,2)).tolist()
    comparison=dict(material_words=changed,signature_different=int(np.count_nonzero(ka!=kb)),
                    pressure_different=ra["pressure"]!=rb["pressure"],steps_different=ra["steps"]!=rb["steps"],
                    speed_different=ra["max_speed"]!=rb["max_speed"],clocks_different=ra["time"]!=rb["time"])
    if "physical" in ra:
        delta=fields(ra["physical"],rb["physical"])
        comparison.update(different_fields=delta,gas_different=bool(set(delta)&GAS))
    return comparison


def score(root,private=None):
    meta,exit_info=read(root/"RUN.json"),read(root/"EXIT.json")
    need(meta["status"]=="complete" and meta["samples"]==SAMPLES and exit_info["exit"]==0 and
         not exit_info["expired"] and meta["elapsed_s"]<=exit_info["wall_s"]<=600,"Incomplete or overtime run")
    need(meta["pin"]==fork.PIN and meta["adapter"]==read(TARGET/"heldout.json")["adapter"],"Device changed")
    details=[]
    pairs={"rebuilt_vs_ordinary":("rebuilt","ordinary"), "rebuilt_vs_source":("rebuilt","source"),
           "rebuilt_vs_forward":("rebuilt","forward"), "forward_vs_source":("forward","source")}
    checked={}
    for samples in zip(*(rows(root,arm) for arm in ARMS),strict=True):
        arms=dict(zip(ARMS,samples,strict=True))
        frame=arms["ordinary"][0]["frame"]
        if frame==36:
            for arm,v in arms.items():
                oracle=read(SOURCE/"extended-36.json") if arm in ("source","forward") else read(TARGET/"heldout-36.json")
                need(oracle==v[0]["physical"],"Frame 36 reference differs")
            with np.load(INVERSE/"evidence/endpoints.npz",allow_pickle=False) as src:
                need(invert.sha(src["terminal"])==invert.sha(arms["source"][1]),"Wrong captured source")
                expected,info=recover(arms["source"][1],src["initial"],src["dt"])
            need(info==meta["inverse"] and invert.sha(expected)==invert.sha(arms["rebuilt"][1]), "Inverse receipt changed")
        if frame==37:
            need(arms["ordinary"][0]["physical"]==read(TARGET/"heldout-37.json"),"Ordinary prior frame 37 differs")
        summary={a:dict(steps=v[0]["steps"],**v[2]) for a,v in arms.items()}
        comparison={k:assess(arms[a],arms[b]) for k,(a,b) in pairs.items()}
        details.append(dict(frame=frame,arms=summary,comparisons=comparison))
    for pair in pairs:
        measures=[(row["frame"],row["comparisons"][pair]) for row in details]
        def first(test):
            return next((f for f,v in measures if test(v)),None)
        checked[pair]=dict(
            first_fuel=first(lambda x:x["material_words"][0]),
            first_emission_signature=first(lambda x:x["signature_different"]),
            first_pressure=first(lambda x:x["pressure_different"]),
            first_sampled_full_gas=first(lambda x:x.get("gas_different")),
            first_step_count=first(lambda x:x["steps_different"]),
            first_full_inventory_difference=first(lambda x:x.get("different_fields")),
            matched_full_inventories=sum(v.get("different_fields")==[] for _,v in measures),
            matched_pressure_frames=sum(not v["pressure_different"] for _,v in measures),
            terminal=measures[-1][1])
    exact=all(not any(v["comparisons"]["rebuilt_vs_ordinary"]["material_words"]) and
              not any(v["comparisons"]["rebuilt_vs_ordinary"].get(k) for k in
                      ("different_fields","pressure_different","steps_different","speed_different","clocks_different"))
              for v in details)
    packets=meta["packets"]
    for arm,p in packets.items():
        need(p["decoded_equal"] and 0<p["bytes"]<=CAPACITY and 0<p["raw_state_bytes"]<=CAPACITY,
             "Incomplete archive or capacity failure")
        if private:
            path=private/(arm+"-168.bbc")
            need(sha_file(path)==p["sha256"] and path.stat().st_size==p["bytes"], "Packet content differs")
    consequential=all(checked[name]["first_sampled_full_gas"] is not None for name in
                      ("rebuilt_vs_source","rebuilt_vs_forward"))
    success=exact and set(packets)=={"source","rebuilt"}
    return dict(status="pass" if success else "fail",exact_rebuilt_trajectory=exact,
                later_dynamics_distinguish_both_alternatives=consequential,
                dense_boundaries=len(details),full_boundaries=len(SAMPLES),comparisons=checked,
                terminal_arms=details[-1]["arms"],wall_s=exit_info["wall_s"],frames=details)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=HERE/"evidence")
    p.add_argument("--private",type=Path)
    p.add_argument("--write",action="store_true")
    a=p.parse_args()
    result=score(a.out,a.private)
    if a.write:
        fork.save(a.out/"SCORE.json",result)
    else:
        need(result==read(a.out/"SCORE.json"),"Published comparisons differ")
    print(json.dumps({k:v for k,v in result.items() if k!="frames"},indent=2))
