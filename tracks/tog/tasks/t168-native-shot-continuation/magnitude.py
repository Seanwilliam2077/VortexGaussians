"""Descriptive frame-168 field differences from the two validated private native packets."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from acquire import HERE, fork, read, sha_file


def describe(source,target):
    fork.require(source.shape==target.shape and source.dtype==target.dtype,"Incompatible native fields")
    channels=source.shape[-1]
    source=source.reshape(-1,channels)
    target=target.reshape(-1,channels)
    count=len(source)
    changed=np.zeros(channels,dtype=np.int64)
    total=np.zeros(channels,dtype=np.float64)
    energy=total.copy()
    ref_energy=total.copy()
    peak=total.copy()
    for at in range(0,count,65536):
        x=source[at:at+65536].astype(np.float64)
        y=target[at:at+65536].astype(np.float64)
        delta=np.abs(x-y)
        changed+=np.count_nonzero(delta,axis=0)
        total+=delta.sum(axis=0)
        energy+=(delta*delta).sum(axis=0)
        ref_energy+=(x*x).sum(axis=0)
        peak=np.maximum(peak,delta.max(axis=0))
    return dict(per_channel_values=count,numerically_changed=changed.tolist(),max_abs=peak.tolist(),
                mean_abs=(total/count).tolist(),rms_difference=np.sqrt(energy/count).tolist(),
                source_rms=np.sqrt(ref_energy/count).tolist(),
                relative_l2=[float(np.sqrt(num/den)) if den else None for num,den in zip(energy,ref_energy)])


def measure(source_dir,private):
    sys.path.insert(0,str(source_dir))
    from blackbody.io.simcache import read_entry
    root=HERE/"evidence"
    run=read(root/"RUN.json")
    fork.require(read(root/"SCORE.json")["status"]=="pass","Missing complete matched trajectory")
    fields=[]
    for arm in ("source","rebuilt"):
        name=private/(arm+"-168.bbc")
        fork.require(sha_file(name)==run["packets"][arm]["sha256"],"Unbound native packet")
        packet=read_entry(name)
        final=json.loads((root/(arm+".jsonl")).read_bytes().splitlines()[-1])
        fork.require(fork.json_hash(fork.summary(packet))==fork.json_hash(final["physical"]),"Wrong terminal physical state")
        item={k:packet["state"][k] for k in ("p","vel","scal","scal_fine")}
        item["thermal"]=packet["thermal"]["temperatures"]
        fields.append(item)
    a,b=fields
    return {k:describe(a[k],b[k]) for k in a}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--private",type=Path,required=True)
    parser.add_argument("--write",action="store_true")
    options=parser.parse_args()
    result=measure(options.source,options.private)
    dest=HERE/"evidence"/"TERMINAL_MAGNITUDES.json"
    if options.write:
        fork.save(dest,result)
    else:
        fork.require(read(dest)==result,"Terminal difference record changed")
    print(json.dumps({k:v["relative_l2"] for k,v in result.items()}))
