# T172 · An ordinary search delivers the same revised shot

[Watch the first measured pair and full replay at 24 fps](evidence/matched-recovery.mp4) · [All results](evidence/SCORE.json) · [Decision rule and budget](PROTOCOL.md)

The inverse route had no consistent delivery advantage. All eight output files matched [the independently replayed 7.5 s clip](../t171-shot-comparison/evidence/delivery.mp4) byte for byte. The reference and timed raw floating point images fluctuate. At most three displayed pixels per 27-frame output differed, each by one channel level.

![Paired time differences on separate scales for shot delivery and reconstruction](evidence/paired-cost.png)

This is a comparison of **two retrospective edits**. B is a binary search on forward compositions of the source step maps. It differs from the parameter switch at frame 37 in the T171 visual contrast. Both B and the inverse I infer first consumption before revising the frame-36 checkpoint. The routes use identical data and match the source event list, revised material and complete physical end state. Each was checked in a native cold restore at frame 36 before timing.

For delivery, B minus I was −0.736, −0.933, −0.392 and +0.024 seconds. The sign varies. The median difference during recovery itself was only −0.228 milliseconds. B won this part in all four pairs. Nearly all of the variation in delivery occurs in the common work. The four-pair T171 reduction over replay identifies the value of skipping previously computed frames. The present evidence cannot attribute that reduction to inverse lookup. No significance or general speed claims follow.

## Check the result

`python verify_matched.py` recomputes the route choice from the [six-process experiment](../t170-endpoint-query-cost/), verifies event and physical digests, reconstructs and scores every video frame from its residual against the T171 full replay, and checks the viewing copy. Install Python, NumPy, Pillow and FFprobe. The comparison and plot can be reproduced with `python visuals.py --out NEW_DIRECTORY`.

For fresh acquisition use the [T171 Windows procedure](../t171-shot-comparison/REPRODUCE.md), copying only the original source.bbc, inputs.npz and ordinary.mp4 to a new private service directory. Run the T171 server there and then run `python acquire_matched.py SOURCE WORK FRESH_OUTPUT B` with the pinned sources. No changes to the T171 timer. The recovery field includes loading the small initial atlas and schedule, grouping, lookup and re-materialization. The timed delivery includes full packet loading and ends after encoding and flushing the requested 27 frames. Startup, audits and creation of the original checkpoint occur separately. The fresh server shuts down with the client.
