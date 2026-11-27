"""Compare two frozen positive-fuel storage conversions on independent native records."""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
T161 = HERE.parent / "t161-late-burn-duration"
spec = importlib.util.spec_from_file_location("late_fuel_history", T161 / "recover.py")
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)
EVENT = history.EVENT
METHODS = ("rne", "rtz")


def store_words(value, method):
    value = np.maximum(value, np.float32(0.0))
    nearest = value.astype("<f2")
    words = nearest.view("<u2")
    if method == "rne":
        return words
    if method != "rtz":
        raise ValueError("Unsupported half conversion")
    # Positive half words are ordered by their unsigned representation.
    # Nearest-even selected the upper neighbor only when it exceeds the input.
    return words - (nearest.astype("<f4") > value).astype("<u2")


def debit(words, rate, dt, method):
    values = words.view("<f2").astype("<f4")
    separate = store_words(values - rate * dt, method)
    raw = values.astype("<f8") - float(rate) * float(dt)
    lo = store_words(np.nextafter(raw, -np.inf).astype("<f4"), method)
    hi = store_words(np.nextafter(raw, np.inf).astype("<f4"), method)
    return separate, (separate != lo) | (separate != hi)


def calibrated_source(states, dts, rate, method):
    wrong = ambiguous = checked_active = 0
    first = None
    for i, dt in enumerate(dts):
        old = states[i]
        values = old.view("<f2")
        live = (values[:, 1] >= 1) & (values[:, 2] > .5) & (values[:, 0] > 0)
        predicted = old[:, 0].copy()
        predicted[live], uncertain = debit(old[live, 0], rate, dt, method)
        bad = np.flatnonzero(predicted != states[i+1][:, 0])
        checked_active += int(live.sum())
        wrong += len(bad)
        ambiguous += int(uncertain.sum())
        if len(bad) and first is None:
            j = int(bad[0])
            first = dict(boundary=i+1, texel=j, input_word=int(old[j,0]), dt_f32=float(dt),
                         predicted_word=int(predicted[j]), native_word=int(states[i+1][j,0]))
    return dict(updates=len(dts), all_texel_transitions=len(dts)*len(states[0]),
                active_transitions=checked_active, different_words=wrong, fma_ambiguous=ambiguous,
                first_failure=first)


def materialize(primary, events, dts, n, rate, method):
    raw = np.ascontiguousarray(primary).copy()
    target = raw.view("<u2").reshape(-1,4)
    active = events[events["first"] < n]
    keys = (active["first"].astype("<u4") << 16) | active["fuel"]
    groups, member = np.unique(keys, return_inverse=True)
    born = groups >> 16
    words = (groups & 65535).astype("<u2")
    ambiguity = 0
    for i, dt in enumerate(dts[:n]):
        work = born <= i
        if work.any():
            words[work], uncertain = debit(words[work], rate, dt, method)
            ambiguity += int(uncertain.sum())
    target[active["texel"], 0] = words[member]
    return raw, ambiguity


def reconstruct_atlas(primary_atlas, event_path, dt_path, boundary, *, burn_time=5.0):
    """Apply the frozen source-calibrated RTZ candidate to a held native primary atlas."""
    if primary_atlas.dtype != np.dtype("<f2") or primary_atlas.shape[-1] != 4:
        raise ValueError("Expected a native binary16 RGBA primary atlas")
    if Path(event_path).stat().st_size % EVENT.itemsize or Path(dt_path).stat().st_size % 4:
        raise ValueError("Truncated source packet")
    events = np.fromfile(event_path, dtype=EVENT)
    dts = np.fromfile(dt_path, dtype="<f4")
    if not np.isfinite(burn_time) or burn_time <= 0 or not 0 <= boundary <= len(dts):
        raise ValueError("Invalid burn duration or boundary")
    rate = np.float32(1 / burn_time)
    if not np.isfinite(rate):
        raise ValueError("Nonfinite shader rate")
    if len(events):
        fuel = events["fuel"].view("<f2")
        if (events["texel"].max() >= primary_atlas.size // 4 or events["first"].max() >= len(dts)
                or len(np.unique(events["texel"])) != len(events) or not np.isfinite(fuel).all()
                or np.any((fuel < .75) | (fuel > 1.25))):
            raise ValueError("Incompatible event packet")
    lower = .75
    for dt in dts[:boundary]:
        if not 0 < dt <= np.float32(1/24):
            raise ValueError("Unsupported native dt")
        lower = np.nextafter(lower - float(max(rate, history.SLOW_RATE)) * float(dt) - 2**-10 - 2**-20, -np.inf)
        if lower <= float(np.float32(.15)):
            raise ValueError("Fuel plateau no longer certified")
    result, ambiguous = materialize(primary_atlas, events, dts, boundary, rate, "rtz")
    if ambiguous:
        raise ValueError("Shader contraction changes a required half word")
    return result


def document(path, values, write):
    if write:
        path.write_text(json.dumps(values, indent=2, allow_nan=False)+"\n", encoding="utf8")
    else:
        assert json.loads(path.read_bytes()) == values


def run(out, write):
    if write:
        out.mkdir(parents=True, exist_ok=True)
    meta, updates, source, rows, slow_hash = history.read_arm(history.SLOW, "extended")
    events, dts, audit = history.sparse_history(source, updates)
    assert audit["guard_first_rejected_input"] is None
    ep = T161/"evidence"/"first-debit.bin"
    tp = T161/"evidence"/"dt-f32.bin"
    assert ep.read_bytes() == events.tobytes() and tp.read_bytes() == dts.tobytes()
    src = {m: calibrated_source(source, dts, history.SLOW_RATE, m) for m in METHODS}
    passing = [k for k in METHODS if src[k]["different_words"] == 0 and src[k]["fma_ambiguous"] == 0]
    selected = passing[0] if len(passing) == 1 else None
    document(out/"SOURCE_FIT.json", dict(source_pin=meta["pin"], sources=slow_hash,
             event_hash=history.sha(events), dt_hash=history.sha(dts),
             selected=selected, source=src), write)
    # The selection above is recorded before a reference file is opened.
    fast_meta, fast_steps, native, fro, fast_hash = history.read_arm(history.FAST, "default")
    assert fast_meta["pin"] == meta["pin"] and fast_meta["adapter"] == meta["adapter"]
    assert len(fast_steps) == len(updates)
    assert all(all(a[k] == b[k] for k in ("index","substep","frame","dt","forcing"))
               for a,b in zip(updates, fast_steps))
    target = {m: dict(exact_boundaries=0, different_words=0, fma_ambiguous=0, first_failure=None) for m in METHODS}
    obs = []
    for n, oracle in native.items():
        assert rows[n]["frame"] == fro[n]["frame"] and rows[n]["substep"] == fro[n]["substep"]
        primary = source[n].view("<f2").reshape(rows[n]["atlas"]["shape"])
        r = dict(boundary=n, frame=fro[n]["frame"], oracle_sha256=fro[n]["atlas"]["sha256"])
        for m in METHODS:
            candidate, amb = materialize(primary, events, dts, n, history.FAST_RATE, m)
            words = candidate.view("<u2").reshape(-1,4)
            mismatch = np.argwhere(words != oracle)
            target[m]["different_words"] += len(mismatch)
            target[m]["exact_boundaries"] += int(len(mismatch)==0)
            target[m]["fma_ambiguous"] += amb
            if len(mismatch) and target[m]["first_failure"] is None:
                i,c = mismatch[0]
                target[m]["first_failure"] = history.witness(n, i, c, words[i,c], oracle[i,c], source[n], events)
            r[m] = dict(different_words=len(mismatch), full_sha256=history.sha(candidate), ambiguous=amb)
        if selected == "rtz" and not r["rtz"]["ambiguous"]:
            standalone = reconstruct_atlas(primary, ep, tp, n)
            assert history.sha(standalone) == r["rtz"]["full_sha256"]
        obs.append(r)
    success = (selected == "rtz" and src["rne"]["different_words"] > 0 and len(obs) == 49
               and target["rtz"]["exact_boundaries"] == 49 and target["rtz"]["fma_ambiguous"] == 0)
    report = dict(status="pass" if success else "not_qualified", selected=selected, source=src, target=target,
                  source_sha256=slow_hash, reference_sha256=fast_hash, last_request=obs[-1], boundaries=obs)
    document(out/"SCORE.json", report, write)
    print(report["status"], selected, src, target)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=HERE / "evidence")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    run(args.out, args.write)
