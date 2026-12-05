"""Check shape, image scores, decoded browser canvases and edited movie lengths."""
import sys
from pathlib import Path
import json
import hashlib
import itertools
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/"t171-shot-comparison"))
from compare import PANELS,load_frames,display,compare_pair
from verify import probe
ev=here/"evidence"
def read(name):
    return json.loads((ev/name).read_bytes())
def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()
assert read("PHYSICAL_SCORE.json")["status"]=="pass"
raw={k:load_frames(ev/(k+".npz")) for k in PANELS}
colors={k:display(a[...,:3].astype(float)) for k,a in raw.items()}
score=read("IMAGE_SCORE.json")
assert score["sources_rgba_sha256"]=={k:sha(a) for k,a in raw.items()}
assert read("BROWSER.json")=={k:[sha(f) for f in a] for k,a in colors.items()}
for a,b in itertools.combinations(PANELS,2):
    assert compare_pair(raw[a],raw[b],colors[a],colors[b])==score["pairs"][a+"_vs_"+b]
for key,n in (("comparison",81),("detail",162)):
    print(probe(ev/(key+".mp4"),n))
