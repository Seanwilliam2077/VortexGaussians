"""Rebuild events and atlas bytes, check receipts and recalculate the CPU comparison."""
import argparse
import copy
import json
from statistics import median

import run as r

require = r.require
METHODS = "BFI"


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def replay():
    refs = r.expected()
    with r.np.load(r.DATA/"endpoints.npz",allow_pickle=False) as f:
        fuel = r.np.ascontiguousarray(f["initial"][...,0])
        primary,dt = f["terminal"],f["dt"]
    blob = (r.T/"t161-late-burn-duration/evidence/first-debit.bin").read_bytes()
    require(r.sha(primary)==refs[10.]["atlas"], "Wrong 10 s atlas")
    payload = {}
    common = r.read(r.SOURCE/"extended-36.json")
    for m in METHODS:
        events,info = r.endpoint.infer(fuel,primary,dt,m)
        require(blob==events.tobytes(), "Inferred history")
        for d in (7.5,5.):
            material = r.endpoint.material(primary,events,dt,d)
            summary = dict(common,state=dict(common["state"],**r.fork.arrays_and_values({"burn_obj":material})))
            require(r.sha(material)==refs[d]["atlas"] and r.fork.json_hash(summary)==refs[d]["physical"],
                    "Rebuilt target")
        payload[m] = {k:v for k,v in info.items() if not k.endswith("_ns")}
        # Negative numerical control. Impossible endpoint one word below origin:
        # every suffix includes the last step, whose decrement can exceed one word.
        a = fuel.ravel().view("<u2")
        y,_ = r.endpoint.debits.debit(a,r.np.float32(.1),dt[-1],"rtz")
        bad = primary.copy()
        words = bad.reshape(-1,4).view("<u2")
        i = r.np.flatnonzero((a > y+1) & (words[:,0] != a))[0]
        words[i,0] = a[i]-1
        try:
            r.endpoint.infer(fuel,bad,dt,m)
        except (ValueError, IndexError):
            pass
        else:
            raise ValueError("Impossible endpoint accepted")
    file = r.read(r.CACHE/"evidence/generate.json")["packets"]["default"]
    prep = dict(packet_file_sha256=file["sha256"],physical_array_bytes=file["raw_state_bytes"],
                initial_fuel_sha256=r.sha(fuel),clock_sha256=r.sha(dt),source=refs[10.],
                fuel_bytes=fuel.nbytes,clock_bytes=dt.nbytes)
    return refs,r.sha(blob),payload,prep


def total(obj,fields):
    return sum(obj[k+"_ns"] for k in fields.split())


def stats(values):
    return dict(median=median(values)/1e6,min=min(values)/1e6,max=max(values)/1e6)


def validate(supervisor,records,ground):
    refs,event,payload,prep = ground
    require(len(supervisor)==len(records)==6 and len({w[0]["pid"] for w in records})==6,"Worker count")
    for w,(process,worker) in enumerate(zip(supervisor,records)):
        require(process["exit"]==0 and process["worker"]==w and process["output"]==""
                and process["elapsed_ns"]<=45*10**9 and process["limit_s"]==45,"Process error")
        require(len(worker)==20,"Worker truncated")
        head,foot=worker[0],worker[-1]
        setup=head["prep"]
        require(head["pin"]==r.fork.PIN and head["worker"]==w and foot["status"]=="pass"
                and foot["source"]==refs[10.] and all(setup[k]==v for k,v in prep.items()),"Wrong source")
        require(setup["total_ns"]==total(setup,"import_and_pin load validation"),"Setup subtotal")
        elapsed=setup["total_ns"]+foot["rehash_ns"]
        for j,pair in enumerate(worker[1:-1]):
            block,pos = divmod(j,3)
            m = r.ORDER[(w+block)%6][pos]
            require((pair["block"],pair["position"],pair["route"])==(block,pos,m),"Wrong order")
            require(pair["checks"]==[refs[7.5],refs[5.]] and event==pair["event_sha256"],"Wrong answer")
            require(all(pair["first"][k]==v for k,v in payload[m].items()),"Wrong tables")
            require(pair["first"]["infer_ns"]>=total(pair["first"],"qualify table query pack")
                    and pair["check_ns"]>0,"Invalid algorithm subtotal")
            elapsed+=pair["check_ns"]
            for task in ("first","cached"):
                data=pair[task]
                require(all(v>=0 for v in data.values()) and total(data,"infer material metadata")==data["total_ns"],
                        "Invalid request subtotal")
                elapsed+=data["total_ns"]
        require(elapsed<=foot["worker_ns"]<=process["elapsed_ns"],"Invalid elapsed time")


def score(path):
    ground=replay()
    processes=rows(path/"supervisor.jsonl")
    workers=[rows(path/f"worker{i}.jsonl") for i in range(6)]
    validate(processes,workers,ground)
    for field in ("event_sha256","total_ns","route"):
        bad=copy.deepcopy(workers)
        if field=="total_ns":
            bad[0][1]["first"][field]+=1
        else:
            bad[0][1][field]="wrong"
        try:
            validate(processes,bad,ground)
        except ValueError:
            pass
        else:
            raise ValueError("Forged receipt accepted")

    results = dict(status="pass",workers=6,outputs=216,table_payloads=ground[2],unit="ms",
                   checks=dict(numeric_replays=6,impossible_endpoints_rejected=3,forged_receipts_rejected=3),
                   process_first=[dict(route=w[1]["route"],first=w[1]["first"]["total_ns"]/1e6,
                       admission_and_request=(w[0]["prep"]["total_ns"]+w[1]["first"]["total_ns"])/1e6)
                                  for w in workers])
    pairs=[a for w in workers for a in w[1:-1]]
    results["setup"]={k:stats([w[0]["prep"][k+"_ns"] for w in workers])
                       for k in ("import_and_pin","load","validation","total")}
    results["setup"].update(final_source_rehash=stats([w[-1]["rehash_ns"] for w in workers]),
                             pair_validation=stats([x["check_ns"] for x in pairs]),
                             entire_worker=stats([w["elapsed_ns"] for w in processes]))
    for task in ("first","cached"):
        group={}
        fields=["infer","material","metadata","total"]
        if task=="first":
            fields+=["qualify","table","query","pack"]
        for m in METHODS:
            group[m]={k:stats([x[task][k+"_ns"] for x in pairs if x["route"]==m]) for k in fields}
            group[m]["worker_medians"]=[median(x[task]["total_ns"] for x in w[1:-1] if x["route"]==m)/1e6
                                         for w in workers]
        inverse=group["I"]["worker_medians"]
        savings={}
        for against in ("B","F","BF"):
            ordinary=[min(group[k]["worker_medians"][i] for k in against) for i in range(6)]
            delta=[o-a for o,a in zip(ordinary,inverse)]
            savings[against]=dict(wins=sum(d>0 for d in delta),signed_saving_ms=delta,
                                  median_ms=median(delta),median_pct=median(100*d/o for d,o in zip(delta,ordinary)))
        results[task]=dict(routes=group,inverse_savings=savings)
    results["consistent_inverse_advantage"]=results["first"]["inverse_savings"]["BF"]["wins"]==6
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=r.Path,default=r.HERE/"evidence")
    p.add_argument("--save",action="store_true")
    args=p.parse_args()
    report=score(args.out)
    path=args.out/"SCORE.json"
    if args.save:
        with path.open("x",encoding="utf8",newline="\n") as stream:
            stream.write(json.dumps(report,indent=2,allow_nan=False)+"\n")
    else:
        require(report==r.read(path),"Changed score")
    print(report["status"], report["outputs"],report["first"]["inverse_savings"])
