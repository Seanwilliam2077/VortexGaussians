# T171 · Editing a burn after frame 36

On the released Blackbody curtain, changing a 10-second burn duration to 7.5 seconds at frame 37 produces a slightly different future from using 7.5 seconds from the beginning. Reconstructing the fuel already consumed lets the original checkpoint continue to the same physical future as a full replay. For delivery of frames 142–168 the paired median saving over restarting was **6.80 s (8.99%)**. The visible difference from simply switching the parameter was small.

![Original 24 fps view, synchronized lossless loop](evidence/loop.png)

[Full-view video](evidence/comparison.mp4) · [Larger two-way comparison](evidence/forward-vs-rebuilt.mp4) · [Chinese close-up and error map](evidence/detail-zh.mp4) · [Downloadable offline frame viewer](evidence/viewer.html) · [Uncut single delivery](evidence/delivery.mp4) · [Two independent AI review votes](REVIEW.md)

## What is being compared?

A changes the parameter starting at frame 37. B restores the original frame-36 packet and replaces the fuel atlas using the initial atlas, the checkpoint and 112 adaptive step lengths. C computes a new trajectory from the beginning. No candidate delivery reuses precomputed images. The released camera, 320 × 180 final composite, seed zero, one sample, no motion blur and 24 fps are identical. The unaltered 1.125 s comparison repeats three times. The Chinese detail reel shows a fixed central 144 × 180 crop, repeated six times, then replaces the right panel with an explicitly labeled error map. Heat measures maximum 8-bit RGB channel change, clipped at 32.

![Unenhanced frames 142, 155 and 168](evidence/comparison-stills.png)

## How close are the results?

| Comparison | Same complete physical inventories | Same floating point RGBA frames | Display changes ≥ 1 | ≥ 4 | ≥ 16 | Maximum |
|---|---:|---:|---:|---:|---:|---:|
| B versus C | 27 / 27 | 2 / 27 | 1 | 0 | 0 | 1 |
| A versus B | 0 / 27 | 0 / 27 | 120,595 | 4,517 | 72 | 36 |

The display columns count out of 1,555,200 pixel observations, with each frame counted once before lossy encoding. The lone display change between B and C was at frame 152. Their 74 changed linear RGB observations had a maximum absolute channel delta of 0.00012207. Independent draws of identical physics also fluctuated. The eight timed draws changed 67–88 floating point pixels and 0–2 displayed pixels by at most one code relative to the audited C. Both audited correct deliveries and all eight timed MP4s had identical bytes. The complete physical inventory was checked before and after every audited render. Each source trajectory also matched its T168 pressure and material hashes at every delivered frame, with full T168 references at 144, 156 and 168. All timed terminal inventories were checked after the clock stopped.

![Separate display difference map](evidence/display-difference.png)

Greater changes between A and B concentrate around flame detail and grow late in the shot. Broad silhouettes are very similar. No viewer discrimination, FX preference or claim of perceptual equivalence follows from these counts. This extension uses a known scene, an already tested duration and a time window selected after T168. T169, the separate source versus revision endpoint test, remains incomplete.

## How much waiting did the checkpoint save?

![Four paired delivery observations](evidence/timing-zh.png)

The timer starts before preparing the new scene and stops after flushing a playable H.264 clip to local disk. It includes loading the checkpoint and schedule, fuel reconstruction, native simulation to frame 168, simulation-to-renderer transfer, per-frame restore, rendering, readback, display conversion and encoding. Both paths start warm. The clock excludes solver and shader startup, validation of the preset's applicability, source preparation and post-delivery audit. Native shader dispatch logging and interprocess transport are common overhead. The output is the requested 27 frames, not a rerender of frames 1–168.

| Order | Full replay (s) | Rebuild (s) | Saved (s) |
|---|---:|---:|---:|
| B, C | 75.77 | 69.02 | 6.74 |
| C, B | 75.52 | 68.66 | 6.86 |
| C, B | 75.30 | 68.24 | 7.05 |
| B, C | 75.05 | 68.66 | 6.39 |

Each saving is computed before rounding. Medians by method were 75.41 and 68.66 seconds. The median of the paired differences was 6.80 seconds. The initial 36 frames account for 7.00 seconds of paired median saving. Total fuel and step recording hook time, initial checkpoint readback and persistence were 1.9165 seconds for 37,221,945 stored bytes. Charging this one observed cost to B reduces the median saving to 4.88 seconds (6.46%). This sensitivity estimate omits unmeasured changes in scheduling and instrumentation. The source prefix itself took 8.12 seconds and is already completed work for a late request. Generating an otherwise unneeded source would erase the benefit.

Only one curtain, one late change, one laptop and a small diagnostic render are covered. Four sequential paired observations test repeatability here. Their variation does not characterize other shots. Restarting is the exact user-requested comparator. A conventional first-consumption timestamp recorded in advance could avoid inversion. Ordinary search from the same endpoints could share the same prefix. These data do not identify a timing advantage over either alternative.

[Protocol](PROTOCOL.md) · [Read-race and render noise](WARMUP.md) · [Image measurements](evidence/SCORE.json) · [All delivery timings, costs and checks](evidence/DELIVERY.json) · [Reproduction and raw data](REPRODUCE.md) · [T166 inverse](../t166-first-debit-inversion/) · [T168 simulation](../t168-native-shot-continuation/)
