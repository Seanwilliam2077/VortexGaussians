# T174 · Can retiming the forward switch reproduce the retrospective edit?

[Watch the original T173 comparison](../t173-site-window/evidence/comparison.mp4) · [Protocol](PROTOCOL.md) · [Every best frame and tie count](evidence/picks.csv)

**Picking a different time can closely match the number of exhausted sites while leaving the wrong sites exhausted.** For the displayed 27-frame cut, the best match was always the same time. These findings are specific to the saved 1.6 s curtain shot.

![Error at the original times and after independent frame selection](evidence/retiming.png)

| Summed error | Equal times | Best independent picks | Error remaining |
|---|---:|---:|---:|
| Absolute gap in exhausted counts, frames 36–168 | 14,231 | 2,092 | 14.7% |
| Sites with unequal exhaustion status, frames 36–168 | 16,295 | 11,991 | 73.6% |
| Absolute RGB display code differences, frames 142–168 | 3,620,106 | 3,620,106 | 100% |

In the last target frame 7,192 of 19,326 eligible sites are exhausted. Matching the **count** picks forward frame 165 with 7,171 exhausted, but 219 individual sites differ. Matching the **locations** picks frame 166 with 204 differing sites, down from 237 at frame 168. Exact exhaustion masks occurred for 11 of 133 target frames. Nine were empty. Only two of 124 nonempty targets matched, frames 78 and 80, and both already matched at equal times. Exact count matches increased from 2 to 4 for the nonempty targets.

The image search compared all 729 pairs after the same 8-bit display mapping as T173 and before video encoding. The same time was the unique closest choice for every target. Mean absolute error remained 0.776 codes per channel across the whole image. This metric also penalizes unrelated scene motion. It cannot establish that viewers would notice a difference or reject an edit.

## Limits and reproduction

The choices may skip, repeat or reverse time and are independent for every metric. Their residuals bound the best possible sums when selecting from these discrete observations. This reanalysis uses exposed trajectories. It makes no claim about interpolating frames, querying other times or altering the simulation.

Run `python -B compare_times.py` here to recheck every material and pixel hash and independently recalculate all [distances](evidence/matrices.npz), selected frames and [summaries](evidence/SCORE.json). Rows index rebuilt frames and columns index the forward switch in chronological order. The verifier uses packed bit counts for mask disagreement and channelwise maximum minus minimum for display error. The initial computation used direct Boolean comparisons and signed subtraction. Both runs together took less than 2 s against the 90 s budget. Python and NumPy suffice for the comparison. `python -B figure.py` redraws the figure with Pillow. No GPU or new native simulation was used.
