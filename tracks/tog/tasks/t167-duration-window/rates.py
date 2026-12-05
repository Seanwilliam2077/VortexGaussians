"""Certify a whole interval of uploaded rates from the observed source events."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "t161-late-burn-duration" / "evidence"
EVENT = np.dtype([("index","<u4"), ("first","<u2"), ("fuel","<f2")])
THRESHOLD = float(np.float32(.15))
SOURCE_RATE = float(np.float32(.1))


def checked(path, expected, dtype):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected source bytes in {path.name}")
    return np.frombuffer(data, dtype=dtype)


def rate_of(bits):
    return float(np.uint32(bits).view(np.float32))


def window(times, initial, first, sites):
    def assess(bits):
        rate = rate_of(bits)
        worst = max(rate, SOURCE_RATE)
        lower = initial.copy()
        for k, dt in enumerate(times):
            debit = np.nextafter(lower - worst*dt - 2**-10 - 2**-20, -np.inf)
            lower = np.where(first <= k, debit, lower)
        i = int(np.argmin(lower))
        return dict(word=f"{bits:08x}", uploaded_rate=rate, duration_s=1/rate if rate else None,
                    lower=float(lower[i]), limiting_site=int(sites[i]) if sites is not None else None,
                    first_debit=int(first[i]), initial_fuel=float(initial[i]))

    a, b = 0, 0x3f800000  # positive float32 words are ordered like their values
    assert assess(a)["lower"] > THRESHOLD
    if assess(b)["lower"] > THRESHOLD:
        return dict(last_admitted=assess(b), first_rejected=None)
    while b - a > 1:
        mid = (a + b) // 2
        if assess(mid)["lower"] > THRESHOLD:
            a = mid
        else:
            b = mid
    # Independently recover the rate limit from the active suffix lengths and
    # sum of binary32 times. This cross-check is specific to this measured log.
    suffix = times[::-1].cumsum()[::-1]
    limits = (initial-THRESHOLD-(len(times)-first)*(2**-10+2**-20))/suffix[first]
    assert rate_of(a) < limits.min() <= rate_of(b)
    return dict(last_admitted=assess(a), first_rejected=assess(b))


def score():
    clock_hash = "5135c4607114af854977b0ace1112e34c1401be93da99133ce138a4cb9a350c4"
    event_hash = "280c0289f6fbb453f8abcb15e9f39dc11a18ff4a24d66dc078b68ca332106294"
    times = checked(SOURCE/"dt-f32.bin", clock_hash, "<f4").astype(np.float64)
    sites = checked(SOURCE/"first-debit.bin", event_hash, EVENT)
    assert np.all((times>0)&(times<=float(np.float32(1/24)))) and len(times)==112
    assert len(sites)==len(np.unique(sites["index"]))==410 and sites["first"].max()<len(times)
    assert np.all((sites["fuel"]>=.75)&(sites["fuel"]<=1.25))
    return dict(source_duration_s=10, source_event_sha256=event_hash, clock_sha256=clock_hash,
                updates=len(times), events=len(sites), threshold=THRESHOLD,
                uniform=window(times,np.array([.75]),np.array([0]),None),
                per_site=window(times,sites["fuel"].astype(np.float64),sites["first"].astype(int),sites["index"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    begin = time.perf_counter()
    result = score()
    assert time.perf_counter() - begin < 30
    output = HERE/"SCORE.json"
    if args.write:
        output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    else:
        assert json.loads(output.read_bytes()) == result
    print(json.dumps(result,indent=2))
