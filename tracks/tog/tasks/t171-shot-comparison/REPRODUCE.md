# Recompute or reacquire the 27-frame shot

## Offline

The research branch includes independent native captures in `forward.npz`, `rebuilt.npz` and `ordinary.npz`. Key `rgba` holds chronological half-float linear composites, shape 27 × 180 × 320 × 4. The single-arm delivered reference is `delivery.mp4`. Each distinct timed delivery, if any, has its own MP4. Timed floating point buffers have lossless bitwise XOR residuals against the corresponding ordinary frame whenever any words differ.

From this directory use Python with NumPy and Pillow and install FFmpeg and FFprobe on PATH. The first command compares against the archived summary. It works without a GPU, Edge, Blackbody or private checkpoints. To inspect the colors directly open the [standalone offline player](evidence/viewer.html) locally in a browser, or view the [lossless animation](evidence/loop.png).

```sh
python verify.py
python compare.py --input evidence --out new-views --fps 24
python stills.py --input evidence --out new-views
python player.py --input evidence --out new-views
```

The comparison generator returns a nonzero status **after** saving the video and scores when linear RGBA differs. That occurs in these data. The verifier checks the stored positive and negative results. For a fresh browser comparison run `node check_player.cjs evidence/viewer.html browser-new.json` with Node, Playwright and Edge. Compare the parsed hashes with `evidence/BROWSER.json`. The test exercises playback, stepping and view selection, then hashes every RGB canvas at native size. Chinese figures need Microsoft YaHei. Compressed side-by-side encodings are viewing copies. Use native colors to quantify image differences.

## Native Windows procedure

Requires the pinned Blackbody checkout, GPU and runtime admitted by [T125](../t125-nvidia-dx12-admission/), the DXC SDK and original shader checks of [T156](../t156-rendered-surface-edits/), plus the verified private end packets from [T168](../t168-native-shot-continuation/). In each PowerShell window set `$src` to that checkout, `$env:VORTEX_T168_PACKETS` to those packets, `$work` to the same new private directory and `$out` to the same nonexistent evidence directory. Use the admitted Python runtime. Use only a single trusted local user, with exclusive control of the work folder and named shared memory. The packet handshake uses pickle. Never accept external requests or untrusted packets.

Start the dedicated native renderer.

```powershell
mkdir "$work/cache"
python -B serve.py --source $src --out $work --worker-cache "$work/cache"
```

In a second window generate the original checkpoint and independently acquire the three arms. The END_AUDIT marker will end this solver after the three deliveries. The renderer stays open.

```powershell
New-Item "$work/END_AUDIT" -ItemType File
python -B acquire_shot.py $src $work $out
Copy-Item "$work/ordinary.mp4" "$out/delivery.mp4"
python -c "import numpy as n; n.savez_compressed(r'$out/warmup.npz',rgba=n.load(r'$work/warmup.npy'))"
python -B compare.py --input $out --fps 24
python -B stills.py --input $out
python -B player.py --input $out
python -B loop.py $out
python -B detail.py $out
node check_player.cjs "$out/viewer.html" "$out/BROWSER.json"
```

After checking the original views, the latency comparison uses a freshly warmed solver and the same renderer. The initial trial series has no selection by speed. On success stop the renderer. The source and timing process each record their own startup times. Do not add concurrent process startup times as if they were serial. Large native packets remain local.

```powershell
python -B timing.py $src $work $out
New-Item "$work/STOP" -ItemType File
python -B verify.py --dir $out --write
python -B plot_delivery.py $out
```

The cross-launch check uses the preserved original interrupted warmup as its anchor. Audited H.264 equivalence and hashes may change with build, driver or machine. Keep failures if a new acquisition does not reproduce the original. This is an implementation-specific two-process pipeline. Neither the shared-memory transport nor the synchronous per-frame restore is necessary for every production renderer.
