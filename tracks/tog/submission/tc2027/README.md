# Retroactive Burn Edits from Saved Fuel Values

[Four-page anonymous reading copy](paper.pdf) · [44-second research video](burn-edits.mp4) · [Standalone endpoint check](endpoint-check.zip) · [Internal assessments](REVIEW.md)

![Two preselected edits from the same source at frame 168](figures/edits.png)

The new technical communication explains when stored fuel and an ordered step schedule can recover missing consumption events and support exact continuation. It distinguishes correction, a future-only rate switch and a full restart. Both ordinary and inverse searches implement the correction. The paper treats the faster ordinary lookup as a viable implementation. Scope is one static curtain, a dry combustion model and a calibrated device. Neither artist preference nor portability across preexisting project caches has been established.

## Evidence map

- [Step storage calibration](../../tasks/t163-device-fuel-conversion/) and [independent 7.5 s material reference](../../tasks/t164-heldout-burn-duration/).
- [Recovering missing events](../../tasks/t166-first-debit-inversion/) and [bounds on edit magnitude](../../tasks/t167-duration-window/).
- [7.5 s continuation](../../tasks/t168-native-shot-continuation/), [paired warm delivery](../../tasks/t171-shot-comparison/), [ordinary CPU controls](../../tasks/t170-endpoint-query-cost/) and [equal-input video comparison](../../tasks/t172-matched-recovery/).
- [Pre-native 1.6 s prediction](https://github.com/Seanwilliam2077/VortexGaussians/tree/e4e167a/tracks/tog/tasks/t173-site-window/forecast), [validation and media](../../tasks/t173-site-window/) and [discrete retiming alternative](../../tasks/t174-retiming-control/).

## Reproduction and submission status

For materials only, extract the ZIP and run `python check.py` with NumPy. It enumerates candidate starts independently, checks the event list and all three full material endpoints against native digests. It neither reconstructs omitted gas grids nor verifies visual or timing claims. Each native study has separate raw evidence and a verifier.

To rebuild the public figures use `python figures/build.py`, `python figures/cost.py`, `python figures/pair.py` and copy the T173 exhaustion.png figure into figures/. To make the supplements run `python pack.py --aggressive` and `python movie.py` in a fresh build without an existing movie. Figures and video require Pillow, NumPy, ReportLab, Segoe UI and FFmpeg. The PDF uses the ACM class and bibliography style, with Tectonic 0.17.0.

The paper, film and ZIP are separate anonymous review drafts. This public README, the research repository and the internal reviews are identifiable. Exclude them from anonymous submissions. No upload to a venue was made. The working length and anonymous ACM review layout follow the [2026 SIGGRAPH Asia Technical Communications guidance](https://asia.siggraph.org/2026/submissions/technical-communications/). The draft has no final submission ID, 2027 venue metadata or author declarations. Verify the actual call, anonymity, licenses and disclosures before submission. A TC publication would be distinct from a TOG journal publication. The long manuscript overlaps substantially. Do not submit both simultaneously.
