"""Build and cold-audit the anonymous evidence archive for costs, active coupling and late edits."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from pack_surface_supplement import HERE, TASKS, GAS, FORK, canonical, read_json, textfile

COST = TASKS/"t158-native-fork-delivery-cost"
CAMERA = TASKS/"t156-rendered-surface-edits"
PLATEAU = TASKS/"t160-burning-plateau"
LATE = TASKS/"t161-late-burn-duration"
GATE = TASKS/"t162-postburn-original-camera"
MODEL = TASKS/"t163-device-fuel-conversion"
HELD = TASKS/"t164-heldout-burn-duration"
LATER = TASKS/"t165-heldout-camera"
INVERSE = TASKS/"t166-first-debit-inversion"
WINDOW = TASKS/"t167-duration-window"
TARGET = HERE/"material-review.zip"
EXPECTED = (3787752, "45e46bdc115b1ae6490c657a8ef3b11172dd1a8db12012fc195b75bc9de646eb")

GUIDE = """Material edit evidence | Anonymous reviewer edition
==================================================

Extract in an empty directory. Use Python 3.12 and NumPy (recorded analysis used 2.3.5). Run the following command.
    python -I -B verify.py

The verifier requires no network, graphics device, simulator installation, private cache or scene assets. It checks the distribution manifest, reconstructs earlier prefix/rounding evidence, and recomputes the analyses below. Leave Python optimization disabled because the scripts use assertions. The native trajectory and cost observations were recorded previously. This command replays numerical checkers against the saved observations. It cannot rerun the GPU, remeasure wall time, or establish human acceptance of the edits.

1. Matched cost. Eighteen retained-pair requests in two processes produced byte-identical pairs of ordinary native checkpoints. Each path paid the same two host readbacks, lossless encodings, separate writes and full-file hash reads. Median blockwise delivery savings relative to independent replay were 4.62% with two evolving surface atlases and 4.59% with an online-checked single atlas. Neither ordinary sharing path wins the direct comparison under the fixed rule. The archive includes every individual elapsed time, method order, stage cost and output hash; the gigabyte-scale private packets are represented by receipts. The earlier archive includes the independent cold-restart records for the two actual file digests. A changed host timing report is not a new timing measurement.

2. Catch-delay camera. camera/evidence contains four renderer-native linear RGBA16F arrays for the 0.35 s and 0.70 s catch-delay alternatives at frame 36. The fixed camera is 320 by 180 at one sample. The original values are read for emission and composite. Display thresholds use the documented fixed exposure and sRGB transform. Camera input hashes bind the render receipts to the retained native states. This camera pair measures a change in ignition delay.

3. Active surface feedback. Changing burn duration from 5 s to 10 s at fixed catch delay leaves both gas futures matched on the observed plateau while active material fuel diverges. The source-on vs zero-object-binding intervention uses the same inputs and reaction uniforms. Both cropped raw reaction outputs, on the coarse and fine grids, are provided. The checker recomputes 404 and 10,908 changed cells. It decodes both native fuel histories and reproduces the 30 directly observed, already lit and materially different input steps. The attempted fuel recurrence leaves the count at unsampled comparison boundaries unqualified. Full gas arrays are represented by native field digests. This experiment has one duration pair and no matched timing comparison.

4. A request made after the trajectory. The event/clock file is extracted from the 10 s source alone. The verifier independently rebuilds its exact bytes, then scores reconstruction of a 5 s surface against actual native four-channel states. The stored CPU transition recovers 27 of 49 available reference boundaries. At frame 36 it differs at 279 fuel words. First discrepant texels, ordinary shortcut failures, work counts and contraction checks are preserved. Files with native readbacks keep their numeric bytes; input-file SHA values in the late report are rebound to the explicitly exported anonymized metadata serialization. The packer checks the original input hashes before this change. The original edition identifier and local paths are removed throughout.

A subsequent fixed-camera comparison of the late physical edit required both native coupling and exact late recovery. Only the first requirement held. The recorded decision and the numerical conditions are checked, the renderer did not start, and no new pair of images is claimed. There is no independent FX brief or artist decision here. The observed catch-delay image difference cannot stand in for that later unavailable shot.

Subsequent independent investigations
-------------------------------------

5. A revised storage model. The 10 s source alone selects positive-fuel binary16 storage toward zero from the tested alternatives. The amended historical 5 s comparison reproduces all 49 measured boundaries. This later calibration leaves the original nearest-even failure and its camera gate in place.

6. A precommitted 7.5 s duration. Before acquisition, the researchers froze 113 predictions each for stepwise materialization and six shortcuts. The native launcher recorded the forecast digest before creating the device. During publication the builder checks the original forecast, original code/input hashes, and version-history ordering. held/commitment.json records the original digest and the digest of the exported version. Exported directory names and input metadata hashes differ for anonymity. The numerical prediction rows and their canonical digest are preserved. Offline checks recompute all alternatives against the 113 sealed rows and the subsequently recorded native target. The native process and registration times are historical observations. Content equality alone cannot prove a calendar date. Verify the independent native frame-36 endpoint and the frame-37 continuation fields separately.

7. An ordinary endpoint inverse. Under the calibrated conversion, dry burning applies an uninterrupted suffix of strictly decreasing, order-preserving fuel updates. For each of five measured step sizes enumerate the same 1,936 input words and check contraction independence and strict inequalities. Reverse lookup determines when a texel first lost fuel. An inference API receives only the initial surface, final surface and accepted deltas in time. Its 410 inferred first-debit events match the sparse list. This saves recording 3,280 event bytes only if initial fuel is retained or reproducible. Stable eligible-site initial words use 38,652 bytes, dense fuel uses 130,032 bytes. Both paths use 448 clock bytes. Inversion adds a 19,418-byte table and 17,253 grouped backward lookups, followed by 17,253 forward updates per target. Both endpoint hashes reproduce independently measured materials. Wall-time superiority is unresolved.

8. A physical interval. Search ordered positive binary32 rate words using the same source clocks and worst-case debit, with a downward margin at every affected step. The per-site test uses initial fuel and the first-debit time. The checker tests adjacent admitted and rejected words and cross-checks the limit with active suffix durations. It finds last admitted rates of 0.3270121/s uniformly and 0.6317508/s by site. The latter corresponds to about 1.583 s. This sufficient nondepletion interval certifies common gas feedback. A backend-specific exact material conversion for every rate in the interval remains untested.
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def need(condition, msg):
    if not condition:
        raise ValueError(msg)


def subset_source(path, functions):
    text = path.read_text(encoding="utf8")
    defs = {n.name:n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
    return "\n\n".join(ast.get_source_segment(text,defs[f]) for f in functions)


def checker_file(path, replacements):
    body = path.read_text(encoding="utf8").split('if __name__')[0]
    for before,after in replacements:
        need(before in body,f"Numerical checker {path.name} changed")
        body = body.replace(before,after)
    return body.rstrip().encode()+b"\n"


def build_files():
    members = {"README.txt":GUIDE.encode(),"verify.py":textfile(HERE/"verify_material_review.py")}
    prior = HERE/"surface-supplement.zip"
    need(sha(prior.read_bytes())==read_json(HERE/"surface-supplement-receipt.json")["sha256"],"Earlier archive changed")
    with zipfile.ZipFile(prior) as archive:
        for name in archive.namelist():
            members["earlier/"+name]=archive.read(name)
    pins = {read_json(GAS/"evidence/default.json")["pin"],read_json(FORK/"evidence/generate.json")["pin"]}
    def data(group, task, name):
        src = task/"evidence"/name
        dest = f"{group}/evidence/{name}"
        if name.endswith(".json"):
            row = read_json(src)
            if "pin" in row:
                pins.add(row.pop("pin"))
            if group in ("camera","later") and name=="EXIT.json":
                for key in ("start_utc","end_utc"):
                    row.pop(key)
            members[dest]=canonical(row)
        elif name.endswith((".ndjson",".jsonl")):
            members[dest]=textfile(src)
        else:
            members[dest]=src.read_bytes()

    for name in ("worker-0.json","exit-0.json","worker-1.json","exit-1.json","SCORE.json"):
        data("cost",COST,name)
    members["cost/score.py"]=checker_file(COST/"score.py",[
        ("from bench import HERE, LIMIT, ORDERS, file_sha, t154",
         'HERE = Path(__file__).resolve().parent\nLIMIT = 720\nORDERS = (("IDS","DSI","SID"),("SDI","DIS","ISD"))'),
        ('t154.HERE/"evidence"/"generate.json"','HERE.parent/"earlier"/"restart"/"generate.json"'),
        ('and data["pin"]==t154.PIN','and data["adapter"]==load(HERE.parent/"earlier"/"restart"/"generate.json")["adapter"]'),
        ('file_sha(packet)==p["sha256"]','__import__("hashlib").sha256(packet.read_bytes()).hexdigest()==p["sha256"]')])
    for name in ["RESULT.json","EXIT.json","SCORE.json","STAGE.ndjson"]+[f"{a}-{v}.npz" for a in ("default","slow")
                                                                             for v in ("composite","emission")]:
        data("camera",CAMERA,name)
    # Export only the measured-image computations. The paper-figure maker depends on a display library.
    image = (CAMERA/"score_images.py").read_text(encoding="utf8").split("\ndef panel(")[0]
    members["camera/score_images.py"]=image.replace("from PIL import Image, ImageDraw","").encode()
    for name in ("extended.json","extended-exit.json","extended-scene.json","extended-36.json","extended.jsonl",
                 "extended-atlas.zlib","coarse-react.npz","fine-react.npz","SCORE.json"):
        data("plateau",PLATEAU,name)
    header = """import hashlib
HERE = Path(__file__).resolve().parent
BASE = HERE.parent/"earlier"/"gas"
LIMIT = 420
ROI = ((54,0,11),(46,64,13))
def require(ok, message):
    if not ok:
        raise ValueError(message)
def digest(a):
    return hashlib.sha256(a).hexdigest()
def json_hash(row):
    return digest(json.dumps(row,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
"""
    header += subset_source(GAS/"capture_surface.py",["atlas_stats"])+"\n\n"
    header += subset_source(PLATEAU/"capture.py",["lower_after"])
    members["plateau/verify.py"]=checker_file(PLATEAU/"verify.py",[
        ("from capture import HERE, T151, LIMIT, ROI, atlas_stats, digest, json_hash, lower_after, require",header),
        ('T151.parent/"t154-native-surface-fork"/"evidence"/"generate.json"','HERE.parent/"earlier"/"restart"/"generate.json"'),
        ("T151", "BASE"),('("pin","adapter","features"', '("adapter","features"')])
    for name in ("first-debit.bin","dt-f32.bin","EXIT.json"):
        data("late",LATE,name)
    recovery = read_json(LATE/"evidence/SCORE.json")
    pins.add(recovery.pop("source_pin"))
    for name, recorded in list(recovery["input_sha256"].items()):
        folder, export = (GAS, "earlier/gas") if name.startswith("default") else (PLATEAU,"plateau")
        raw = (folder/"evidence"/name).read_bytes()
        # In Git checkouts the text files can have either LF or CRLF.
        candidates = {sha(raw)}
        if name.endswith((".json",".jsonl")):
            normalized = raw.replace(b"\r\n",b"\n")
            candidates.update((sha(normalized),sha(normalized.replace(b"\n",b"\r\n"))))
        need(recorded in candidates,"Recorded native input digest differs: "+name)
        recovery["input_sha256"][name] = sha(members[export+"/evidence/"+name])
    members["late/evidence/SCORE.json"] = canonical(recovery)
    members["late/recover.py"]=checker_file(LATE/"recover.py",[
        ('"t160-burning-plateau"','"plateau"'),('"t151-surface-preignition"','"earlier" / "gas"'),
        ('primary_meta["pin"] == fast_meta["pin"] and ',''),(' source_pin=primary_meta["pin"],',''),
        ("as used by T162","used by the conditional camera"),("T161 CPU","Late CPU")])
    need(len(pins)==1,"The source edition differs among observations")
    stop = read_json(GATE/"STOP.json")
    for key, original, published, short in (("t160_score_sha256",PLATEAU,"plateau","coupling_score_sha256"),
                                            ("t161_score_sha256",LATE,"late","recovery_score_sha256")):
        raw=(original/"evidence/SCORE.json").read_bytes()
        lf=raw.replace(b"\r\n",b"\n")
        need(stop.pop(key) in (sha(raw),sha(lf),sha(lf.replace(b"\n",b"\r\n"))),"Upstream stop receipt is stale")
        stop[short]=sha(members[published+"/evidence/SCORE.json"])
    members["later-camera-gate.json"]=canonical(stop)
    add_followups(members,data,pins)
    need(len(pins)==1,"The source edition differs among subsequent observations")
    return members,pins.pop()


def safe_id(path):
    raw=path.read_bytes()
    if path.suffix in (".json",".jsonl",".py"):
        raw=raw.replace(b"\r\n",b"\n")
    return sha(raw)


def source_order(path):
    """Check the sealed file and its ancestry without disclosing author or repository identifiers."""
    root=HERE.parents[3]
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=root)
    relative=path.relative_to(root).as_posix()
    native=(HELD/"evidence/heldout.json").relative_to(root).as_posix()
    def creation(name):
        log=git("log","--diff-filter=A","--format=%H","--",name).decode().splitlines()
        need(len(log)==1,"Expected a unique versioned registration and native receipt")
        return log[0]
    seal,receipt=creation(relative),creation(native)
    need(seal!=receipt,"Reference and forecast first appeared together")
    git("merge-base","--is-ancestor",seal,receipt)
    frozen=git("show",seal+":"+relative)
    need(sha(frozen.replace(b"\r\n",b"\n"))==safe_id(path),"Sealed file changed")
    return True


def add_followups(members,data,pins):
    inputs=read_json(LATE/"evidence/SCORE.json")["input_sha256"]
    masked=json.loads(members["late/evidence/SCORE.json"])["input_sha256"]
    for name in ("SOURCE_FIT.json","SCORE.json"):
        row=read_json(MODEL/"evidence"/name)
        if "source_pin" in row:
            pins.add(row.pop("source_pin"))
        for block in ("source_sha256","reference_sha256","sources"):
            if block in row:
                for key,value in row[block].items():
                    need(value==inputs[key],"Observed calibration input differs")
                    row[block][key]=masked[key]
        members["model/evidence/"+name]=canonical(row)
    data("model",MODEL,"EXIT.json")
    members["model/recover.py"]=checker_file(MODEL/"recover.py",[
        ('"t161-late-burn-duration"','"late"'),("T161","ORIGINAL"),
        ('source_pin=meta["pin"], ',''),('fast_meta["pin"] == meta["pin"] and ',''),
        ('    print(report["status"], selected, src, target)','')])
    for name in ("heldout.json","heldout-exit.json","heldout-scene.json","heldout.jsonl","heldout-atlas.zlib",
                 "heldout-36.json","heldout-37.json","SCORE.json"):
        data("held",HELD,name)
    groups=[(PLATEAU.name,"plateau"),(LATE.name,"late"),(MODEL.name,"model")]
    members["held/predict.py"]=checker_file(HELD/"predict.py",groups)
    members["held/score.py"]=checker_file(HELD/"score.py",[
        (PLATEAU.name,"plateau"),('t154-native-surface-fork/evidence/generate.json','earlier/restart/generate.json'),
        ('("pin","adapter","features"', '("adapter","features"'),
        ('meta["prediction_sha256"]==file_id(path)', 'meta["prediction_sha256"]==read(HERE/"commitment.json")["original_sha256"]')])
    sealed=HELD/"forecast/PREDICTIONS.json"
    before_native=source_order(sealed)
    digest=safe_id(sealed)
    need(digest==read_json(HELD/"evidence/heldout.json")["prediction_sha256"],"Launcher did not bind the prior seal")
    forecast=read_json(sealed)
    bindings={}
    mapping=dict([*groups,(HELD.name,"held")])
    for key,old in forecast["inputs"].items():
        need(safe_id(TASKS/key)==old,"Registered original prediction input changed: "+key)
        group,tail=key.split("/",1)
        new=mapping[group]+"/"+tail
        bindings[new]=sha(members[new])
    forecast["inputs"]=bindings
    exported=canonical(forecast)
    members["held/forecast/PREDICTIONS.json"]=exported
    members["held/forecast/predicted-frame36.npz"]=(HELD/"forecast/predicted-frame36.npz").read_bytes()
    members["held/commitment.json"]=canonical(dict(original_sha256=digest,exported_sha256=sha(exported),
              numerical_rows_sha256=sha(canonical(forecast["predictions"])),prior_registration_verified=before_native))
    for name in ("endpoints.npz","inferred-events.bin","EXIT.json","RESULT.json"):
        data("inverse",INVERSE,name)
    members["inverse/evidence/PREDICTION.json"]=textfile(INVERSE/"evidence/PREDICTION.json")
    inverse=checker_file(INVERSE/"invert.py",[(PLATEAU.name,"plateau"),(MODEL.name,"model"),(HELD.name,"held")])
    members["inverse/invert.py"]=inverse.split(b"def heldout_binding(")[0]
    members["interval/rates.py"]=checker_file(WINDOW/"rates.py",[(LATE.name,"late")])
    members["interval/SCORE.json"]=canonical(read_json(WINDOW/"SCORE.json"))
    add_later_camera(members,data)


def add_later_camera(members,data):
    members["README.txt"]+=b"""
9. Later 7.5 s camera comparison. This separate native render compares the 10 s and held-out 7.5 s states using the same released camera. Its four linear-array hashes and draw counts are checked against the admissible assembled input and sealed forecast. Emission is byte-identical. Only four composite pixels change by one displayed code at the fixed exposure. The original 5 s late-recovery shot remains unlaunched. Full-size pixel counts and code differences measure only this image, with no human judgment or new rendering speed claim.
"""
    for name in ["RESULT.json","EXIT.json","SCORE.json","STAGE.ndjson"]+[f"{a}-{v}.npz" for a in ("ten","heldout")
                                                                        for v in ("composite","emission")]:
        data("later",LATER,name)
    read=subset_source(GATE/"measure.py",["read"])
    code=subset_source(LATER/"measure_heldout.py",["compare"])
    a,b=code.split("    sheet = Image.new",1)
    code=a+"    measurements = {}"+b.split("    measurements = {}",1)[1]
    code=code.split("        for col,",1)[0]+"    return measurements\n"
    header='import hashlib\nimport json\nimport numpy as np\nfrom score_images import display, WEIGHTS\n\n'
    members["later/compare.py"]=(header+read+"\n\n"+code).encode()


def emit(path,members):
    with zipfile.ZipFile(path,"w") as archive:
        for name,data in sorted(members.items()):
            item=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644<<16
            archive.writestr(item,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)


def build(path):
    members,pin=build_files()
    blocked=re.compile(rb"(?:github\.com|vortexgaussians|seanzjxiao|Users[\\/]|[A-Za-z]:[\\/]|\bt1[0-9]{2}\b|"
                       +pin.encode()+b")",re.I)
    for name,blob in members.items():
        need(not blocked.search(name.encode()),"Identifying member name")
        if name.endswith((".json",".jsonl",".ndjson",".py",".txt")):
            hit=blocked.search(blob)
            need(not hit,"Potentially identifying text in "+name+(" at "+repr(hit.group()) if hit else ""))
    members["manifest.json"]=canonical({name:sha(value) for name,value in members.items()})
    emit(path,members)
    return dict(bytes=path.stat().st_size,sha256=sha(path.read_bytes()),members=len(members))


def run_clean(directory):
    return subprocess.run([sys.executable,"-I","-B",str(directory/"verify.py")],cwd=directory,
                          capture_output=True,text=True,stdin=subprocess.DEVNULL,timeout=180)


def damaged(directory,case):
    import numpy as np
    manifest=directory/"manifest.json"
    hashes=read_json(manifest)
    files=[]
    if case=="without_rehash":
        f=directory/"late/evidence/dt-f32.bin"
        f.write_bytes(f.read_bytes()[:-1])
        return "Member digest differs"
    if case=="timing":
        f=directory/"cost/evidence/worker-0.json"
        data=read_json(f)
        data["cells"][0]["seconds"]+=1
        f.write_bytes(canonical(data))
        files=[f]
        expected="Matched delivery score differs"
    elif case=="pixels":
        f=directory/"camera/evidence/default-composite.npz"
        with np.load(f,allow_pickle=False) as src:
            pixels=src["pixels"].copy()
        idx=np.unravel_index(np.argmax(pixels[...,0]),pixels[...,0].shape)
        pixels[idx[0],idx[1],0]=0
        np.savez_compressed(f,pixels=pixels)
        r=f.parent/"RESULT.json"
        meta=read_json(r)
        meta["arms"]["default"]["composite"]=sha(pixels.tobytes())
        r.write_bytes(canonical(meta))
        files=[f,r]
        expected="Original-camera pixels differ"
    elif case=="coupling":
        f=directory/"plateau/evidence/coarse-react.npz"
        with np.load(f,allow_pickle=False) as src:
            off,on=src["off"].copy(),src["on"].copy()
        on.view(np.uint16).flat[0]^=1
        np.savez_compressed(f,off=off,on=on)
        files=[f]
        expected="Source control readback changed"
    elif case=="late_events":
        f=directory/"late/evidence/first-debit.bin"
        blob=bytearray(f.read_bytes())
        blob[0]^=1
        f.write_bytes(blob)
        files=[f]
        expected="path.read_bytes() == blob"
    elif case=="unearned_render":
        f=directory/"later-camera-gate.json"
        status=read_json(f)
        status["native_draws"]=1
        f.write_bytes(canonical(status))
        files=[f]
        expected="Gated camera status differs"
    elif case=="rebound_forecast":
        forecast=directory/"held/forecast/PREDICTIONS.json"
        row=read_json(forecast)
        row["predictions"][15]["methods"]["event_replay"]["atlas"]="0"*64
        forecast.write_bytes(canonical(row))
        commitment=directory/"held/commitment.json"
        seal=read_json(commitment)
        seal["exported_sha256"]=sha(forecast.read_bytes())
        seal["numerical_rows_sha256"]=sha(canonical(row["predictions"]))
        commitment.write_bytes(canonical(seal))
        files=[forecast,commitment]
        expected="Frozen prediction changed"
    elif case=="inferred_events":
        f=directory/"inverse/evidence/inferred-events.bin"
        payload=bytearray(f.read_bytes())
        payload[4]^=1
        f.write_bytes(payload)
        files=[f]
        expected="Inferred first-debit events differ"
    elif case=="rate_limit":
        f=directory/"interval/SCORE.json"
        bounds=read_json(f)
        bounds["per_site"]["last_admitted"]=bounds["per_site"]["first_rejected"]
        f.write_bytes(canonical(bounds))
        files=[f]
        expected="Adjacent rate endpoints differ"
    elif case=="later_appearance":
        f=directory/"later/evidence/SCORE.json"
        row=read_json(f)
        row["composite"]["displayed_pixels"]["16"]=20
        f.write_bytes(canonical(row))
        files=[f]
        expected="Later camera pixels differ"
    else:
        raise ValueError(case)
    for f in files:
        hashes[f.relative_to(directory).as_posix()]=sha(f.read_bytes())
    manifest.write_bytes(canonical(hashes))
    return expected


def audit(publish):
    with tempfile.TemporaryDirectory(prefix="material-review-") as temp:
        root=Path(temp)
        candidate, copy=root/"a.zip",root/"b.zip"
        receipt=build(candidate)
        need(receipt==build(copy) and candidate.read_bytes()==copy.read_bytes(),"Rebuilt archive differs")
        if not publish:
            need(TARGET.read_bytes()==candidate.read_bytes(),"Published archive differs from clean build")
        need((receipt["bytes"],receipt["sha256"])==EXPECTED,"Archive differs from fixed release")
        cases=("without_rehash","timing","pixels","coupling","late_events","unearned_render",
               "rebound_forecast","inferred_events","rate_limit","later_appearance")
        with zipfile.ZipFile(candidate) as archive:
            need(archive.testzip() is None,"Container CRC check failed")
            for case in ("clean-1","clean-2",*cases):
                folder=root/case
                archive.extractall(folder)
                expected=None if case.startswith("clean") else damaged(folder,case)
                run=run_clean(folder)
                if expected:
                    need(run.returncode!=0 and expected in run.stderr,f"Unexpected negative control {case}: {run.stdout} {run.stderr}")
                else:
                    need(run.returncode==0,"Clean isolated verification failed: "+run.stderr)
                    receipt["reviewer_output"]=json.loads(run.stdout)
        if publish:
            TARGET.write_bytes(candidate.read_bytes())
        return dict(**receipt,rejected_mutations=cases,identical_builds=2,clean_extractions=2)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Write the audited deterministic archive after verifying it")
    args=parser.parse_args()
    print(json.dumps(audit(args.build),indent=2))
