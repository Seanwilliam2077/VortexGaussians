# One unseen burn duration recovered from a burning surface

At a held-out 7.5 s burn duration, the registered predictor recovered all 113 native material states from initialization through frame 36, including the original 49 comparison boundaries. Each assessment compared 260,064 binary16 words. At frame 36 the new target differs from the 10 s source at 280 fuel words. Substituting the predicted material into the source's complete frame-36 inventory reproduced every independent destination field, including pressure, velocity, both gas resolutions, thermal/contact clocks, ordered radiant sources and ember state. This tests an unseen duration on a single previously studied scene and device. [Prospective protocol](PROTOCOL.md) · [Observed comparisons](evidence/SCORE.json)

## What was known before the device ran

The initial nearest-even model failed the historical 5 s task. The diagnostic selected a positive round-toward-zero conversion using the 10 s transitions and then matched every independent 5 s material snapshot. Before the 7.5 s native process started, the new value and evaluation were registered at `abd4957`. The complete forecast, ordinary rivals, input digests, predicted terminal material and per-boundary hashes were sealed at `d3a8789`. No 7.5 s target was available to the forecast. The native acquisition and adjudication were fixed at `20dc23f`. [Failed recovery](../t161-late-burn-duration/) · [Device-specific conversion](../t163-device-fuel-conversion/) · [Committed forecast](forecast/PREDICTIONS.json) · [Lossless forecast material](forecast/predicted-frame36.npz)

The endpoint forecast needs the primary endpoint material, 410 first-debit records with original fuel, and 112 ordered native float32 time steps. The event and time payloads together use 3,728 bytes. The method copies the common channels and replays the typed fuel subtraction once per applicable update of each cohort. A request for an earlier state needs its own primary material. Input digests normalize text to LF and bind binary files byte for byte.

| Method | Exact boundaries | First incorrect boundary | Incorrect material words at frame 36 |
| --- | ---: | ---: | ---: |
| Recorded first-debit events and sequential stored updates | 113/113 | – | 0 |
| Total burning time, final nearest-even conversion | 20/113 | 20 | 393 |
| Total burning time, final downward conversion | 22/113 | 22 | 366 |
| Scaled primary depletion, final nearest-even conversion | 30/113 | 30 | 372 |
| Scaled primary depletion, final downward conversion | 30/113 | 30 | 372 |

Both binary32 and binary64 elapsed-time accumulators gave the tabulated results. The actual target reciprocal rounded to binary32 was used. The destination schedule and non-edit forcings through frame 36 matched all 112 original updates. The previously registered conservative fuel floor was 0.340518 at frame 36 and 0.329252 at frame 37, above the emission plateau threshold of 0.15.

## What ran and what can be reproduced

One independent native reference ran for 83.81 s including 70.57 s of device and scene preparation. Material observation took 8.16 s. The two complete frame receipts took 0.72 s and 0.73 s. Encoding, writing and hashing the frame-36 cache took 1.60 s and CPU decoding and validation took 0.99 s. The private native packet used 36,713,543 bytes for 540,697,232 raw state bytes. Decoding reproduced the full physical inventory, scene and signature. The ordinary 7.5 s trajectory continued directly through frame 37, where every non-material field matched the independent 5 s reference. This additional frame measures ordinary evolution. Prediction from the 10 s source ends at frame 36. Branch timing, restart of a reconstructed state, image quality and performance against fused or lazy ordinary implementations require separate evidence. [Native receipt](evidence/heldout.json) · [Full endpoint](evidence/heldout-36.json) · [Next ordinary frame](evidence/heldout-37.json)

For offline verification use Python and NumPy in the repository root. The first command reads the known source and registered model. The second compares every prediction to the complete held-out raw material archive and terminal field summaries. Optionally add `--private PATH_TO_HELDOUT_36_BBC` to bind the original native packet. The packet contains full gas fields and stays private.

```sh
python -B tracks/tog/tasks/t164-heldout-burn-duration/predict.py
python -B tracks/tog/tasks/t164-heldout-burn-duration/score.py
```

For independent device reproduction use the same [engine admission](../t125-nvidia-dx12-admission/) as the reference, point `--source` at that checkout and supply two fresh directories with existing parents.

```sh
python -B tracks/tog/tasks/t164-heldout-burn-duration/acquire.py --source CHECKOUT --out NEW_EVIDENCE --private NEW_CACHE
python -B tracks/tog/tasks/t164-heldout-burn-duration/score.py --evidence NEW_EVIDENCE --private NEW_CACHE/heldout-36.bbc --write
```
