"""Pack small anonymous, read-only endpoint evidence. No native packets or simulator code."""
from pathlib import Path
import json
import hashlib
import zipfile
import numpy as np

root=Path(__file__).resolve().parent
tasks=root.parents[1]/"tasks"
src=tasks/"t166-first-debit-inversion/evidence"
def read(path):
    return json.loads(path.read_bytes())
def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()

def build(aggressive):
    record=read(src/"RESULT.json")
    data=src/"endpoints.npz"
    with np.load(data) as f:
        assert set(f.files)=={"initial","terminal","dt"}
        info=dict(initial=sha(f["initial"]),source=sha(f["terminal"]),schedule=sha(f["dt"]))
    targets={"5":record["five_native_sha256"], "7.5":record["seven_half_native"]["native_sha256"]}
    if aggressive:
        pred=read(tasks/"t173-site-window/forecast/PREDICTION.json")
        import gzip
        folder=tasks/"t173-site-window/evidence"
        assert read(folder/"PHYSICAL_SCORE.json")["status"]=="pass"
        with gzip.open(folder/"ordinary.jsonl.gz","rb") as stream:
            boundary=json.loads(stream.readline())
        assert boundary["frame"]==36 and boundary["atlas"]["sha256"]==pred["atlas_sha256"]
        targets["1.6"]=boundary["atlas"]["sha256"]
    info.update(events=record["source_event_sha256"],targets=targets)
    payload={"inputs.npz":data.read_bytes(),"reference.json":json.dumps(info,indent=2).encode(),
        "check.py":(root/"check_endpoints.py").read_bytes().replace(b"\r\n",b"\n"),
        "README.txt":b"Run python check.py with NumPy. Enumerates suffixes on the 10 s endpoints and an adaptive schedule. Expected digests score the inferred event list and full atlases only. This check does not simulate gas, verify scene assumptions or render images.\n"}
    with zipfile.ZipFile(root/"endpoint-check.zip","w") as z:
        for key,value in payload.items():
            z.writestr(zipfile.ZipInfo(key),value,compress_type=zipfile.ZIP_DEFLATED)

if __name__=="__main__":
    import sys
    build("--aggressive" in sys.argv)
