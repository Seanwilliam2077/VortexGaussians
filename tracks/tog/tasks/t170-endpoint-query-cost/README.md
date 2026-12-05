# T170 · An ordinary forward table also recovers the edit

**Both forward methods were faster than walking the inverse table in all six processes.** All three inferred the same 410 events from 402 distinct endpoint pairs, without a recorded event history. All 216 host outputs matched the native references. The smaller inverse table did not reduce latency here. Accordingly, a saving against resimulating the prefix in [T171](../t171-shot-comparison/) cannot be attributed specifically to inverse lookup.

![CPU latency for the same host state, including all six paired process differences](evidence/cost.png)

## What the measurements cover

The static curtain was already simulated at a 10 s burn duration through frame 36. The researcher requests the state that would have resulted at 7.5 s from the start, then the one at 5 s. No candidate is selected by an artist. The [protocol](PROTOCOL.md) predates the timing run. The measurements followed T171 after all other jobs had stopped. This previously exposed scene gives no new held-out evidence.

| Route | First request, ms | Build route table, ms | Search, ms | Subsequent request, ms | Route table, bytes |
|---|---:|---:|---:|---:|---:|
| B · forward composition, binary search | 4.168 | 0.383 | 0.073 | 2.303 | 437,762 |
| F · forward composition, exhaustive comparison | 4.179 | 0.385 | 0.100 | 2.293 | 437,762 |
| I · backward walk | 4.358 | 0.041 | 0.557 | 2.297 | 19,418 |

Entries are separate medians over 36 requests per method. The faster ordinary method varied by process. Relative to that process's faster ordinary median, the inverse walk took an extra 0.151, 0.226, 0.204, 0.188, 0.170 and 0.269 ms. Median extra time was 0.196 ms (4.67%). First-ever calls in each process ranged from 4.819 to 4.932 ms. This is a small effect for a single CPU/NumPy implementation. The two forward medians are close. With 3,280 bytes of inferred events retained, the second request executes identical code for every method.

All methods pay for checking the fuel bound, constructing and checking 19,360 bytes of source transitions, grouping, inference, target updates and native scene metadata. Forward composition also uses 77,440 bytes of temporary gather indices. These figures describe specific arrays. They exclude indexing temporaries, Python objects and the common state. The domain is small enough to compute every suffix in 112 vectorized gathers. Backward lookup uses less table space but maintains a changing active set. The search cost exceeds the saving on table construction. Other implementations may change this balance.

## State, clocks and exclusions

The CPU reader decodes the private T154 packet, discards its material and installs the measured T160 terminal atlas. The input inventory matches T160. The only additional trajectory inputs are 130,032 bytes of initial fuel and 448 bytes of adaptive step durations. This procedure reconstructs an existing checkpoint from available fixtures. It does not measure the cost of capturing that checkpoint in production. The suffix and rate assumptions are specific to [T166](../t166-first-debit-inversion/) and [T167](../t167-duration-window/).

The host packet owns a new 520,128-byte atlas and new scene and signature. Other physical fields are shared by identity under an immutability contract. All shared arrays are read-only. The source contains 540,697,232 physical array bytes including its own material. Each pair is checked against the T161 event bytes, T164 and T154 native inventories and scenes, and T168/T154 simulation signatures. Bulk fields are hashed before and after the trials in each process. The packet is held in RAM. This experiment performs no GPU restore, stepping, image generation, output serialization or transfer. Actual continuation and appearance are studied in T168 and T171.

Median process setup was 1.310 s, including imports and pin checks (0.316 s), disk read and assembly (0.493 s), and validation (0.498 s). Setup plus the very first request ranged from 1.298 to 1.356 s. This total starts at script entry and excludes interpreter startup. External validation took a median 1.435 ms per pair plus 0.480 s for the final rehash per process. Supervisor elapsed including launch, 18 pairs, checks, receipts and shutdown was 2.121 s median. Disk cache state was uncontrolled.

## Replay

Run `python -B score.py` here with Python 3.12 and NumPy. No native checkout, private file or GPU is needed. The scorer recomputes both atlases for each route, binds common inventory digests from public records, checks the balanced order and timing subtotals, rejects three impossible endpoints and three altered receipts, and compares the recalculated [score](evidence/SCORE.json) with the saved one. It cannot independently rehash the omitted bulk checkpoint or remeasure wall time. `python -B figure.py` redraws the chart with Pillow.

For fresh timings, reproduce the private default packet from T154 and supply the unchanged native checkout at its pinned commit. Use a fresh directory.

```
python -B run.py --source PATH_TO_NATIVE_CHECKOUT --out FRESH_DIRECTORY
python -B score.py --save --out FRESH_DIRECTORY
```

The [supervisor](evidence/supervisor.jsonl) and worker0–worker5 JSONL files in [evidence](evidence/) preserve all trials with nanosecond clock units. The scored comparison uses milliseconds. Each worker has a 45 s limit. No warm-up or timing outlier removal was used.
