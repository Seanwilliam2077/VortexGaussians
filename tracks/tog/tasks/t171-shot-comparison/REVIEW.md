# Independent recommendations after T171

Two returning internal AI reviewers individually assessed the evidence, images, timing data and limitations. They scored the potential contribution if written up, using the existing six-point internal scale. These are neither official reviews nor probabilities. Neither performed a human playback or preference test.

| Reader | SIGGRAPH Asia Technical Communications | TOG |
|---|---:|---:|
| Independent SIGGRAPH reader | 5, accept (unchanged) | 3, weak reject (unchanged) |
| Independent manuscript reader | 5, accept (previously 4) | 4, weak accept (unchanged) |

The first reader values reconstruction when a checkpoint lacks per-site history. They emphasize how little sparse per-site history would cost on this example. An ordinary implementation could have recorded all 410 first-debit events as 3,280 bytes of index and step pairs without knowing the later requested duration. This storage count does not measure event detection overhead.

The second reader raised their short-paper score specifically because all eight timed videos were identical and faster delivery held in both trial orders. Their strongest same-input objection is that an ordinary forward recurrence can also search for a first debit without a per-site log. Almost all observed speedup comes from skipping prefix frames. A successful query at millisecond scale cannot establish a multi-second advantage over other recovery algorithms.

Both saw little difference in the unenhanced silhouettes and declined to infer human visibility. Their short-paper judgments assume a focused account of retrospective burn editing. The evaluations predate any revision of the full manuscript.

## Correction after T172

The measured 3,280-byte list stores triples. Each entry has a four-byte site, two-byte step and two-byte initial fuel. With initial fuel available separately, tightly packed index and step pairs alone would use 2,460 bytes. The earlier review shorthand above overstated the size of the pairs. The same-input forward comparison is now complete in [T172](../t172-matched-recovery/).

## Next discriminating comparison at the time of review

[T170](../t170-endpoint-query-cost/) has a fixed same-input query protocol and no results yet. Keep the present visual and delivery evidence intact. Separate the advantage of using an existing checkpoint from the cost of inferring the past. The strongest forward method can use the same endpoints. A timestamp-based approach requires extra data gathered in advance. If both compete well, restrict any novelty claim to the conditions under which the past is recoverable and test transfer beyond the dry curtain before making broad performance claims.
