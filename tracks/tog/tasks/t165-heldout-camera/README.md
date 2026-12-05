# The original frame-36 shot changes by one display code at four pixels

The 7.5 s late edit changed 280 native material fuel words at frame 36. Both rendered states matched their independent physical references before and after drawing. The flame emission element was byte-identical. The complete native shots changed at **4 of 57,600 displayed pixels**, by at most one code in any channel. That gives very little evidence of an appreciable immediate visual edit in the original view. [Physical held-out test](../t164-heldout-burn-duration/evidence/SCORE.json) · [Image measurements](evidence/SCORE.json)

![Unzoomed source and late-edit composites above their fire emission elements at exposure one](evidence/heldout-camera.png)

| Measurement | Composite | Emission |
|---|---:|---:|
| Different linear RGB pixels | 126 | 0 |
| Maximum absolute linear channel change | 0.001953125 | 0 |
| Sum of absolute linear RGB changes | 0.0265112 | 0 |
| Sum of absolute linear luminance changes | 0.00814338 | 0 |
| Signed luminance sum, 7.5 s minus 10 s | +0.00792278 | 0 |
| Largest display-code difference | 1 | 0 |
| Changed display pixels by at least 1 / 4 / 16 codes | 4 / 0 / 0 | 0 / 0 / 0 |

Both physical inventories used the verified common fields of the original T154 private checkpoint after discarding its atlas. The 10 s source atlas came from T160. The T163 materializer used that source, its first-debit events and native step history to build the requested 7.5 s atlas. The earlier forecast and independent T164 physical endpoint were comparison references. The same unmodified native camera drew both compositions and both fire elements with the locked display mapping. The input and post-draw checks included the full gas, material, ember, object heat, contact and previous radiation inventories. No physics step took place. [Registered operation](PROTOCOL.md) · [Source/target provenance and image digests](evidence/RESULT.json) · [Original stage dispatches](evidence/STAGE.ndjson)

The one fresh process took 227.32 s including cold device setup, shader compilation, four draws, full-state checks and readback. This is the observation cost. The study has no human preference measurement, general visibility threshold or timed editor comparison. [Process receipt](evidence/EXIT.json)

Recompute all scores and verify the unzoomed sheet using `python -B measure_heldout.py` with NumPy and Pillow. To regenerate, retain the original private T154 packet, prepare the T156 renderer runtime and checkout, complete T164, and run `python -B render_pair.py --source CHECKOUT --out NEW_DIRECTORY`. Then use `python -B measure_heldout.py --out NEW_DIRECTORY --write`. [Renderer](render_pair.py) · [Original RGBA arrays](evidence/)
