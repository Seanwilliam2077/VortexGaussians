# T173 · A retrospective edit beyond the uniform fuel bound

[Original camera at 24 fps](evidence/comparison.mp4) · [Unenhanced stills](evidence/comparison-stills.png) · [Per-frame image comparisons](evidence/IMAGE_SCORE.json) · [Physical audit](evidence/PHYSICAL_SCORE.json)

**Reconstructing frame 36 matched a native restart at every frame through 168.** Simply changing the rate from frame 37 left too much fuel in parts of the surface. By frame 40 the gas differed. In the requested 27-frame cut, 8.14% of pixel samples differed by at least four displayed codes in at least one channel.

## Why 1.6 seconds?

The [protocol](PROTOCOL.md) chose the smallest whole tenth inside the conservative [per-site duration window](../t167-duration-window/) before seeing a new image. This was a researcher-defined stress test on the already exposed static curtain. The scene, camera and cut are unchanged from [T171](../t171-shot-comparison/). No human preference or generalization to a new geometry is established.

The saved job used a burn duration of 10 s. At 1.6 s the actual rate is 0.625/s, within the site's sufficient limit of 0.631751/s. The uniform lower bound falls to −0.296982, so that bound cannot certify constant flux. Using each burning site's original fuel and first debit gives a minimum lower bound of **0.157407**, above the saturated-flux threshold of 0.150000006. The negative uniform bound does not predict negative fuel. The actual minimum across depleted sites at frame 36 is 0.230713.

[The forecast](forecast/PREDICTION.json) was committed before the new native run. It uses the ordinary forward composition and binary search from [T170](../t170-endpoint-query-cost/) to infer the first debit using initial fuel, the 10 s endpoint and the 112 adaptive time steps. It reads no intermediate material or recorded per-site history. The per-site test certifies the common gas prefix. A separate CPU calculation with the T163 storage rule gives the revised material without an ambiguous debit. Independent native execution confirms the entire frame-36 inventory, including gas, material, ember and thermal fields.

## Where the histories separate

The columns describe the same 1.6 s setting in the later frames. The first uses it from the beginning. The second corrects the saved 10 s material at frame 36. The last keeps the original material at 36.

| Observation at whole frames | From start | Rebuilt | Forward switch |
|---|---:|---:|---:|
| First observed lit site below saturated flux | 40 | 40 | 61 |
| First observed exhausted site | 45 | 45 | 67 |
| Exhausted eligible sites at frame 168 | 7,192 | 7,192 | 7,411 |
| Adaptive steps at frame 168 | 768 | 768 | 780 |

Velocity, pressure and both gas scalar fields first differ at frame 40, thermal state at 41 and cumulative step count at 61. The material discrepancy changes subsequent dynamics. The forward switch ultimately exhausts **more** sites, despite the later first exhaustion. These observations locate differences at full frame boundaries and do not identify the first differing internal substep.

## Appearance and scope

Each trajectory rendered 27 independent native composites at 320 × 180, frames 142–168. The state restored by the renderer and its post-render state matched the simulator on all 81 calls. The table counts samples across 1,555,200 pixel locations and times. Displayed differences use the largest 8-bit channel change and are computed before video encoding.

| Pair | Raw RGB changed | Display ≥1 | Display ≥4 | Display ≥16 | Maximum |
|---|---:|---:|---:|---:|---:|
| Rebuilt vs. from start | 25 | 1 | 0 | 0 | 1 |
| Forward vs. rebuilt | 1,539,772 | 494,707 | 126,615 | 19,634 | 143 |

Only 12 of 27 complete half-precision RGBA frames were byte-identical between rebuilt and from-start rendering. Exactness applies to the observed physical inventory. The original camera has a substantially larger signal for this edit than the same-state rendering variability. The measurements do not establish a perceptual threshold or an artistic advantage.

## Audit and reuse

`python -B predict.py` replays the pre-native prediction. `python -B audit.py` checks the inventories, rate words, clocks, render receipts and all 399 material arrays. Both use Python 3.12 and NumPy without GPU access. Each `*-atlas.gz` stores the 36th-frame material followed by successive XOR changes as little-endian half words with shape recorded in the companion `.jsonl.gz`. Each `.npz` contains the complete lossless raw shot in `rgba`. `python -B visuals.py --out NEW_DIRECTORY` recalculates display metrics and regenerates the visual comparisons with Pillow and FFmpeg.

The bulk gas arrays are omitted. Offline replay checks their recorded digests and the material arrays directly. For fresh acquisition reproduce the T171 source and T168 warm-up packet and use the same pinned native build and adapter. Run `python -B native.py --source NATIVE --private T171_PRIVATE --work NEW_WORK_DIRECTORY --out NEW_RESULTS`. Shared memory requires a single trusted local user. The dedicated renderer warms up on the earlier 7.5 s state and switches to the new scene for every delivered image. Both processes exited successfully after 744.62 s combined wall time within the 1,080 s budget. This audited experiment does not benchmark the cost of delivering the 1.6 s shot.
