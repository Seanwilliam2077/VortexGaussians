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


def sha(data):
    return hashlib.sha256(data).hexdigest()


def followups(base):
    import numpy as np
    for component in ("model","inverse"):
        host=load(ROOT/component/"evidence"/"EXIT.json")
        require(host["exit"]==0 and host["elapsed_s"]<=host["limit_s"], "Incomplete CPU result")
    model=module("model_check","model/recover.py").run(ROOT/"model/evidence",False)
    held=ROOT/"held"
    pred=held/"forecast/PREDICTIONS.json"
    seal=load(held/"commitment.json")
    rows=json.dumps(load(pred)["predictions"],sort_keys=True,separators=(",",":"),allow_nan=False)
    require(seal["prior_registration_verified"] and sha(pred.read_bytes())==seal["exported_sha256"]
            and sha((rows+"\n").encode())==seal["numerical_rows_sha256"], "Sealed predictions differ")
    sys.path.insert(0,str(held))
    native=module("reference_check","held/score.py").score(held/"evidence")
    require(native==load(held/"evidence/SCORE.json") and native["prediction_sha256"]==seal["original_sha256"],
            "Independent 7.5 s comparison differs")

    inversion=module("inverse_check","inverse/invert.py")
    inv=ROOT/"inverse/evidence"
    exported,_=inversion.export_endpoints()
    with np.load(inv/"endpoints.npz",allow_pickle=False) as f:
        args=tuple(f[k] for k in ("initial","terminal","dt"))
        for a,b in zip(args,exported,strict=True):
            require(a.shape==b.shape and a.dtype==b.dtype and a.tobytes()==b.tobytes(),"Endpoint-only input differs")
        candidate,events=inversion.predict(*args)
    expected=load(inv/"PREDICTION.json")
    export=expected.pop("source_export")
    require(candidate==expected and sha(args[0].tobytes())==export["initial_sha256"]
            and sha(args[1].tobytes())==export["endpoint_sha256"],"Endpoint-only inference differs")
    result=load(inv/"RESULT.json")
    require(result["sealed_prediction_sha256"]==sha((inv/"PREDICTION.json").read_bytes()),"Inverse receipt differs")
    inferred=events.tobytes()
    require(inferred==(inv/"inferred-events.bin").read_bytes()==(ROOT/"late/evidence/first-debit.bin").read_bytes()
            and sha(inferred)==result["source_event_sha256"] and result["different_event_rows"]==0,
            "Inferred first-debit events differ")
    actual=load(held/"evidence/heldout-36.json")
    guessed=candidate["predictions"]
    require(guessed["5.0"]["atlas_sha256"]==model["last_request"]["oracle_sha256"]==result["five_native_sha256"]
            and guessed["7.5"]["atlas_sha256"]==actual["state"]["burn_obj"]["sha256"]
            ==result["seven_half_native"]["native_sha256"]==result["seven_half_forecast_sha256"]
            and all(not v["ambiguous_group_debits"] for v in guessed.values()),"Inverse targets differ")
    bounds=module("interval_check","interval/rates.py").score()
    require(bounds==load(ROOT/"interval/SCORE.json"),"Adjacent rate endpoints differ")
    more=dict(calibrated_five_exact_boundaries=model["target"]["rtz"]["exact_boundaries"],
              independent_seven_half_exact_boundaries=native["methods"]["event_replay"]["exact"],
              inverse_events=len(events),backward_probes=candidate["work"]["grouped_inverse_lookups"],
              sufficient_uniform_rate=bounds["uniform"]["last_admitted"]["uploaded_rate"],
              sufficient_site_rate=bounds["per_site"]["last_admitted"]["uploaded_rate"])
    care=ROOT/"later/evidence"
    if care.is_dir():
        sys.path.insert(0,str(ROOT/"camera"))
        probe=module("held_camera","later/compare.py").compare(care)
        require(probe==load(care/"SCORE.json"),"Later camera pixels differ")
        obs=load(care/"RESULT.json")
        traces=[json.loads(line) for line in (care/"STAGE.ndjson").read_bytes().splitlines()]
        require(obs["adapter"]==base["adapter"] and obs["frame"]==36 and
                sum(x["action"]=="batch_run_returned" and x["entry"]=="main" for x in traces)==
                sum(a["composite_classic_dispatches"] for a in obs["arms"].values()),"Later draw count differs")
        for arm,duration,state in (("ten",10.,load(ROOT/"plateau/evidence/extended-36.json")),("heldout",7.5,actual)):
            source=obs["arms"][arm]
            encoded=json.dumps(state,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
            require(source["full_state_sha256"]==sha(encoded) and source["boundary"]==112 and
                    source["duration"]==duration and source["atlas_sha256"]==state["state"]["burn_obj"]["sha256"]
                    and source["common_packet_sha256"]==base["packets"]["default"]["sha256"]
                    and source["forecast_sha256"]==seal["original_sha256"],"Later camera provenance differs")
        more.update(seven_half_emission_identical=probe["emission"]["raw_rgba_equal"],
                    seven_half_edited_composite_code_counts=probe["composite"]["displayed_pixels"])
    return more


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
        original_five_second_late_camera_draws=gate["native_draws"])
    summary.update(followups(base))
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    verify()
