"""Verify the anonymous packet without accessing the network or graphics device."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def verify():
    if not __debug__:
        raise ValueError("Use Python without -O; the exported numerical tests use assertions")
    # Import no package-local checker until the entire extracted inventory is verified.
    sys.dont_write_bytecode = True
    manifest = load(ROOT/"manifest.json")
    names = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()}
    require(names == set(manifest) | {"manifest.json"}, "Member inventory differs")
    for name, digest in manifest.items():
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest,"Member digest differs: "+name)
    earlier = ROOT/"earlier"
    check = subprocess.run([sys.executable,"-I","-B",str(earlier/"verify.py")], cwd=earlier,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    require(check.returncode==0,"Bundled prefix verification failed: "+check.stderr[-1000:])
    base = load(earlier/"restart/generate.json")
    costdir, camdir, plateau, late = [ROOT/k/"evidence" for k in ("cost","camera","plateau","late")]
    costs = module("cost_check","cost/score.py").inspect(costdir)
    require(costs==load(costdir/"SCORE.json"),"Matched delivery score differs")
    render = load(camdir/"RESULT.json")
    settings = {"size":[320,180],"seed":0,"final":True,"samples":1,"motion_blur":False}
    require(render["settings"]==settings and render["frame"]==36 and render["adapter"]==base["adapter"],
            "Original camera or native backend differs")
    for arm in ("default","slow"):
        require(render["arms"][arm]["packet_sha256"]==base["packets"][arm]["sha256"],"Rendered input differs")
    receipts = [json.loads(x) for x in (camdir/"STAGE.ndjson").read_bytes().splitlines()]
    require(sum(x["action"]=="batch_run_returned" and x["entry"]=="main" for x in receipts)==
            sum(render["arms"][a]["composite_classic_dispatches"] for a in render["arms"]),
            "Native composite dispatch count differs")
    pixels, _ = module("pixels_check","camera/score_images.py").metrics(camdir)
    require(pixels==load(camdir/"SCORE.json"),"Original-camera pixels differ")
    coupling = module("plateau_check","plateau/verify.py").score(plateau)
    require(coupling==load(plateau/"SCORE.json"),"Nonzero coupling result differs")
    recovery = module("recovery_check","late/recover.py").score(late,False)
    require(recovery==load(late/"SCORE.json"),"Late recovery result differs")
    late_exit = load(late/"EXIT.json")
    require(late_exit["exit"]==0 and not late_exit["timeout"] and late_exit["elapsed_s"]<=late_exit["limit_s"],
            "Offline recovery recording incomplete")
    mechanism = (coupling["material_and_state_mechanism"] and coupling["native_nonzero_control_on_both_grids"]
                 and coupling["certified_lower_bound_updates"]==coupling["updates"][0]==coupling["updates"][1])
    exact = recovery["status"]=="pass" and recovery["summary"]["step_replay"]["total_mismatching_words"]==0
    gate = load(ROOT/"later-camera-gate.json")
    replay = recovery["summary"]["step_replay"]
    require(gate["native_nonzero_on_both_gas_grids"]==mechanism and gate["required_all_common_boundaries_exact"] and
            gate["available_boundaries"]==len(recovery["comparable_boundaries"]) and gate["exact_boundaries"]==replay["exact_boundaries"]
            and gate["first_failed_boundary"]==replay["first_failure"]["boundary"]
            and gate["frame36_wrong_words"]==recovery["boundaries"][-1]["comparisons"]["step_replay"]["different_words"]
            and gate["reference_endpoint_frame"]==36 and gate["coupling_score_sha256"]==hashlib.sha256((plateau/"SCORE.json").read_bytes()).hexdigest()
            and gate["recovery_score_sha256"]==hashlib.sha256((late/"SCORE.json").read_bytes()).hexdigest()
            and not (mechanism and exact) and gate["status"]=="not_launched" and gate["native_renderer_processes"]==gate["native_draws"]==0,
            "Gated camera status differs")
    summary = dict(complete_cost_pairs=costs["unique_pairs_delivered"], costing_winner=costs["practical_winner"],
        default_vs_slow_catch_display_pixels_ge_16=pixels["composite"]["default_minus_slow"]["display_pixels_ge_16"],
        changed_source_control_cells={k:r["changed_cells"] for k,r in coupling["controls"].items()},
        exact_late_boundaries=recovery["summary"]["step_replay"]["exact_boundaries"],
        compared_late_boundaries=len(recovery["comparable_boundaries"]),
        final_late_mismatching_words=recovery["boundaries"][-1]["comparisons"]["step_replay"]["different_words"],
        later_camera_draws=gate["native_draws"])
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    verify()
