"""Draw only the registered final frame using the two verified T168 continuation packets."""
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "t156-rendered-surface-edits"))
import images

fork = images.fork
T168 = HERE.parent / "t168-native-shot-continuation" / "evidence"
PACKETS = Path(os.environ.get("VORTEX_T168_PACKETS", Path(tempfile.gettempdir()) / "vortex-t168-private"))
FRAME = 168
ARMS = {"ten": ("source", "source", 10.0), "heldout": ("rebuilt", "ordinary", 7.5)}


def read(path):
    return json.loads(path.read_bytes())


def endpoint(arm):
    records = []
    with (T168 / (arm + ".jsonl")).open(encoding="utf8") as ledger:
        for line in ledger:
            row = json.loads(line)
            if row.get("frame") == FRAME and "physical" in row:
                records.append(row["physical"])
    fork.require(len(records) == 1, f"Missing or duplicate independent endpoint for {arm}")
    return records[0]


def check_admission():
    score = read(T168 / "SCORE.json")
    run = read(T168 / "RUN.json")
    fork.require(score["status"] == "pass" and run["status"] == "complete", "Unqualified T168 continuation")
    fork.require(endpoint("rebuilt") == endpoint("ordinary"), "Frame-168 reconstruction and independent state differ")
    for name in ("source", "rebuilt"):
        fork.require((PACKETS / (name + "-168.bbc")).is_file() and name in run["packets"],
                     "Missing native final packet " + name)
    return run


def restore(engine, arm, generation):
    from blackbody.io.simcache import read_entry

    run = check_admission()
    name, independent, duration = ARMS[arm]
    path = PACKETS / f"{name}-{FRAME}.bbc"
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    fork.require(digest == run["packets"][name]["sha256"], "Final checkpoint hash mismatch")
    packet = read_entry(path)
    reference = endpoint(independent)
    scene = fork.settings("default")
    scene.data["spread"]["burn_time"] = duration
    fork.require(scene.data["render"]["end"] == FRAME, "Wrong released final frame")
    fork.require((packet["arm"], packet["frame"], packet["pin"]) == (name, FRAME, fork.PIN), "Wrong final packet")
    fork.require(packet["signature"] == scene.sim_signature(True), "Wrong native simulation signature")
    fork.require(fork.json_hash(scene.to_dict()) == fork.json_hash(packet["scene"]), "Different scene")
    fork.require(fork.json_hash(fork.summary(packet)) == fork.json_hash(reference), "Different independent state")
    fork.prepare(engine, scene)
    fork.restore(engine, scene, FRAME, packet)
    provenance = dict(duration=duration, packet_arm=name, independent_arm=independent,
                      packet_sha256=digest, state_sha256=fork.json_hash(reference),
                      scene_sha256=fork.json_hash(packet["scene"]))
    return scene, reference, provenance


if __name__ == "__main__":
    check_admission()
    images.main(partial(images.native, arms=tuple(ARMS), restore_state=restore, frame=FRAME), __file__)
