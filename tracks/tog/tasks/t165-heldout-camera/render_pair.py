"""Draw the independently checked native source and a late 7.5 s material revision."""
from functools import partial
import hashlib
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
TASKS = HERE.parent
sys.path.insert(0, str(TASKS / "t156-rendered-surface-edits"))
import images

fork = images.fork
HELDOUT = TASKS / "t164-heldout-burn-duration"
forecast = images.from_file("heldout_forecast", HELDOUT / "predict.py")
recover = images.from_file("source_selected_model", forecast.MODEL / "recover.py")
require = fork.require
read = forecast.read


def check_admission():
    verdict = read(HELDOUT / "evidence/SCORE.json")
    require(verdict["status"] == "pass", "Held-out validation did not pass")
    active = read(forecast.SOURCE / "SCORE.json")
    require(active["material_and_state_mechanism"] and active["native_nonzero_control_on_both_grids"],
            "No verified surface input on both gas resolutions")
    forecast.admission()
    origin = read(HELDOUT / "evidence/heldout.json")
    require(origin["status"] == "complete" and origin["packet_decoded_equal"], "Missing held-out endpoint")
    manifest_path = HELDOUT / "forecast/PREDICTIONS.json"
    require(forecast.file_id(manifest_path) == origin["prediction_sha256"], "Seal mismatch")
    manifest = read(manifest_path)
    require(manifest["burn_time"] == 7.5 and manifest["source_burn_time"] == 10, "Wrong duration pair")
    for path, digest in manifest["inputs"].items():
        require(forecast.file_id(TASKS / path) == digest, "Changed frozen input " + path)
    return manifest


def material_inputs():
    meta, _, states, rows, _ = recover.history.read_arm(forecast.SOURCE, "extended")
    boundary = meta["updates"]
    source = states[boundary].view("<f2").reshape(rows[boundary]["atlas"]["shape"])
    revised = recover.reconstruct_atlas(
        source, forecast.EVENTS / "first-debit.bin", forecast.EVENTS / "dt-f32.bin",
        boundary, burn_time=7.5,
    )
    return source, revised, boundary


def restore(engine, arm, generation):
    from blackbody.io.simcache import read_entry

    manifest = check_admission()
    source, revised, boundary = material_inputs()
    ten = read(forecast.SOURCE / "extended-36.json")
    heldout = read(HELDOUT / "evidence/heldout-36.json")
    final = manifest["predictions"][-1]
    require(final["frame"] == 36 and final["index"] == boundary, "Wrong endpoint")
    require(forecast.hashes(revised) == final["methods"]["event_replay"], "Reconstruction fails sealed forecast")
    require(forecast.digest(source) == ten["state"]["burn_obj"]["sha256"], "Wrong primary atlas")
    require(forecast.digest(revised) == heldout["state"]["burn_obj"]["sha256"], "Wrong held-out atlas")

    path = images.FORK / "private/default-36.bbc"
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    require(digest == generation["packets"]["default"]["sha256"], "Common checkpoint hash")
    common = read_entry(path)
    require(common["pin"] == fork.PIN and common["frame"] == 36, "Wrong common checkpoint")
    del common["state"]["burn_obj"]
    packet = {k: common[k] for k in ("state", "thermal", "ember_state")}
    scene = fork.settings("default")
    if arm == "ten":
        atlas, reference, duration = source, ten, 10.
        scene_path = forecast.SOURCE / "extended-scene.json"
    elif arm == "heldout":
        atlas, reference, duration = revised, heldout, 7.5
        scene_path = HELDOUT / "evidence/heldout-scene.json"
    else:
        raise ValueError(arm)
    scene.data["spread"]["burn_time"] = duration
    require(fork.json_hash(scene.to_dict()) == fork.json_hash(read(scene_path)), "Scene signature mismatch")
    packet["state"]["burn_obj"] = atlas
    require(fork.json_hash(fork.summary(packet)) == fork.json_hash(reference), "Full physical assembly mismatch")
    fork.prepare(engine, scene)
    fork.restore(engine, scene, 36, packet)
    provenance = dict(common_packet_sha256=digest, duration=duration, boundary=boundary,
                      atlas_sha256=forecast.digest(atlas), full_state_sha256=fork.json_hash(reference),
                      forecast_sha256=forecast.file_id(HELDOUT / "forecast/PREDICTIONS.json"))
    return scene, reference, provenance


if __name__ == "__main__":
    check_admission()
    images.main(partial(images.native, arms=("ten", "heldout"), restore_state=restore), __file__)
