"""Build a network-free Chinese viewer with one deduplicated, lossless RGB atlas."""
import argparse
import base64
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from compare import PANELS, display, load_frames


def pack(source):
    tiles, indices = {}, {}
    for name in PANELS:
        indices[name] = []
        for rgba in load_frames(source / f"{name}.npz"):
            rgb = display(rgba[..., :3].astype(np.float64)).tobytes()
            # Use exact displayed bytes as keys. Separate source frames still have their own indices.
            tile = tiles.setdefault(rgb, len(tiles))
            indices[name].append(tile)
    cols = math.ceil(math.sqrt(len(tiles)*180/320))
    atlas = Image.new("RGB", (cols*320, math.ceil(len(tiles)/cols)*180))
    for rgb, tile in tiles.items():
        atlas.paste(Image.frombytes("RGB", (320,180), rgb), (tile%cols*320, tile//cols*180))
    encoded = io.BytesIO()
    atlas.save(encoded, format="PNG", optimize=True)
    payload = base64.b64encode(encoded.getvalue()).decode("ascii")
    return {"cols":cols, "indices":indices, "png":payload}, len(tiles)


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>窗帘燃烧时长 · 逐帧对照</title>
<style>
  :root {color-scheme:dark; --ink:#f0f5f9; --soft:#adc0cc; --line:#344858; --mint:#a8e7da}
  * {box-sizing:border-box}
  body {background:#111920; color:var(--ink); margin:0; font:16px/1.5 Inter, "Microsoft YaHei", "PingFang SC", sans-serif}
  main {max-width:1640px; margin:auto; padding:clamp(18px,4vw,64px)}
  h1, h2, p, figure {margin:0}
  header {display:flex; gap:20px; flex-wrap:wrap; justify-content:space-between; align-items:center;
          border-bottom:1px solid var(--line); padding-bottom:22px}
  h1 {font-size:clamp(21px,2.3vw,34px); font-weight:600}
  h1 span {color:var(--mint); margin-left:.4em; white-space:nowrap}
  .modes {display:flex; gap:4px; background:#1e2a35; border-radius:10px; padding:4px}
  button {font:inherit; color:inherit; cursor:pointer; background:transparent; border:0; border-radius:6px;
          min-height:40px; padding:6px 14px; white-space:nowrap}
  button:hover {background:#314351}
  button:focus-visible, input:focus-visible {outline:3px solid var(--mint); outline-offset:2px}
  button[aria-pressed=true] {background:#a8e7da; color:#101e29}
  kbd {font:inherit; font-size:.78em; margin-right:7px; opacity:.8}
  #stage {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:clamp(12px,1.6vw,26px);
          margin:28px auto 36px}
  #stage.single {grid-template-columns:1fr; max-width:min(960px,100%,max(320px,calc((100vh - 385px)*1.7778)))}
  canvas {display:block; width:100%; height:auto; image-rendering:pixelated; background:black}
  h2 {font-size:clamp(18px,1.55vw,24px); font-weight:600}
  figcaption p {font-size:clamp(13px,1.1vw,17px); color:var(--soft); padding:4px 0 14px}
  #transport {display:flex; gap:clamp(10px,1.7vw,28px); align-items:center; background:#1e2a35;
              border-radius:10px; padding:12px 18px; border:1px solid #354857}
  .buttons {display:flex; align-items:center;gap:4px}
  #play {background:var(--mint); color:#101e29; font-weight:600; min-width:80px}
  #seek {flex:1; min-width:52px; height:32px; cursor:pointer}
  #time {font-variant-numeric:tabular-nums; white-space:nowrap}
  input {accent-color:var(--mint)}
  label {display:flex; gap:8px; align-items:center; cursor:pointer; white-space:nowrap}
  footer {display:flex; justify-content:space-between; gap:10px; color:var(--soft); font-size:14px; margin-top:16px}
  #status {text-align:center; margin:28px 0}
  [hidden] {display:none !important}
  @media(max-width:790px){
    main {padding:16px}
    header {gap:14px; padding-bottom:12px}
    .modes {width:100%; justify-content:space-between}
    .modes button {padding:6px 4px; font-size:14px; flex:1}
    kbd,.keys {display:none}
    #stage {grid-template-columns:1fr; max-width:520px; margin:16px auto}
    #stage.single {max-width:100%}
    figcaption {display:flex; gap:8px; align-items:baseline; flex-wrap:wrap; margin-bottom:6px}
    figcaption p {padding:0}
    #transport {position:sticky; bottom:8px; display:grid; grid-template-columns:1fr auto;
                gap:5px 10px; padding:8px 12px; font-size:14px}
    .buttons button {padding:6px}
    #play {min-width:52px}
    #seek {width:100%; grid-row:2; grid-column:1}
    label {justify-self:end}
    footer {margin-top:12px}
  }
</style>
</head>
<body>
<main>
 <header>
  <h1>窗帘燃烧时长 <span>10 秒 → 7.5 秒</span></h1>
  <nav class="modes" aria-label="画面选择">
   <button data-mode="0" aria-pressed="true"><kbd>0</kbd>三路对照</button>
   <button data-mode="1" aria-pressed="false"><kbd>1</kbd>直接切换</button>
   <button data-mode="2" aria-pressed="false"><kbd>2</kbd>追溯编辑</button>
   <button data-mode="3" aria-pressed="false"><kbd>3</kbd>从头重算</button>
  </nav>
 </header>
 <p id="status">正在解码画面…</p>
 <section id="stage" aria-label="同步画面" hidden>
  <figure data-arm="forward">
   <figcaption><h2>直接切换</h2><p>从第 37 帧起采用新时长</p></figcaption>
   <canvas width="320" height="180" aria-label="直接切换的画面"></canvas>
  </figure>
  <figure data-arm="rebuilt">
   <figcaption><h2>追溯编辑</h2><p>按新时长重建第 36 帧的材质状态</p></figcaption>
   <canvas width="320" height="180" aria-label="追溯编辑的画面"></canvas>
  </figure>
  <figure data-arm="ordinary">
   <figcaption><h2>从头重算</h2><p>从第一帧起按新时长模拟</p></figcaption>
   <canvas width="320" height="180" aria-label="从头重算的画面"></canvas>
  </figure>
 </section>
 <div id="transport" hidden>
  <div class="buttons">
   <button id="prev">上一帧</button><button id="play">播放</button><button id="next">下一帧</button>
  </div>
  <input id="seek" type="range" min="142" max="168" step="1" value="142" aria-label="帧号">
  <span id="time">第 142 / 168 帧</span>
  <label><input id="loop" type="checkbox" checked>循环</label>
 </div>
 <footer><span>第 142–168 帧 · 原速 24 fps · 320 × 180</span>
  <span class="keys">空格播放或暂停 · ← → 逐帧 · 0–3 切换画面</span></footer>
</main>
<script id="payload" type="application/json">__PAYLOAD__</script>
<script>
const byId = id => document.getElementById(id);
const payload = JSON.parse(byId("payload").textContent);
const stage = byId("stage"), statusLine = byId("status"), seek = byId("seek");
const buttons = [...document.querySelectorAll("[data-mode]")];
const figures = [...document.querySelectorAll("[data-arm]")];
const atlas = new Image();
const first = 142, last = 168, count = last - first + 1;
let current = first, running = false, startTime = 0, startFrame = first, raf;

function show(frame) {
  current = frame;
  seek.value = frame;
  byId("time").textContent = "第 " + frame + " / " + last + " 帧";
  for (const figure of figures) {
    if (figure.hidden) continue;
    const tile = payload.indices[figure.dataset.arm][frame-first];
    const ctx = figure.querySelector("canvas").getContext("2d");
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(atlas, tile % payload.cols * 320, Math.floor(tile/payload.cols) * 180,
                  320, 180, 0, 0, 320, 180);
  }
}
function mode(index) {
  buttons.forEach((button,i) => button.setAttribute("aria-pressed",i === index));
  figures.forEach((figure,i) => figure.hidden = index !== 0 && i + 1 !== index);
  stage.classList.toggle("single",index !== 0);
  show(current);
}
function pause() {
  running = false;
  cancelAnimationFrame(raf);
  byId("play").textContent = "播放";
}
function jump(frame) {
  pause();
  show(Math.max(first,Math.min(last,frame)));
}
function tick(now) {
  const steps = Math.floor(Math.max(0,now-startTime)*24/1000);
  let frame = startFrame + steps;
  if (frame > last) {
    if (!byId("loop").checked) return jump(last);
    const skipped = count * Math.floor((frame-first)/count);
    startTime += (skipped - (startFrame - first)) * 1000 / 24;
    startFrame = first;
    frame -= skipped;
  }
  if (frame !== current) show(frame);
  raf = requestAnimationFrame(tick);
}
function toggle() {
  if (running) return pause();
  if (current === last) show(first);
  running = true;
  startTime = performance.now();
  startFrame = current;
  byId("play").textContent = "暂停";
  raf = requestAnimationFrame(tick);
}
atlas.onload = () => {
  statusLine.hidden = true;
  stage.hidden = byId("transport").hidden = false;
  show(first);
  buttons.forEach((button,i) => button.onclick = () => mode(i));
  byId("play").onclick = toggle;
  byId("prev").onclick = () => jump(current-1);
  byId("next").onclick = () => jump(current+1);
  seek.oninput = () => jump(Number(seek.value));
  document.addEventListener("keydown", e => {
    if (e.altKey || e.metaKey || e.ctrlKey || e.isComposing) return;
    if (/^[0-3]$/.test(e.key)) mode(Number(e.key));
    else if (e.key === "ArrowLeft") jump(current-1);
    else if (e.key === "ArrowRight") jump(current+1);
    else if (e.key === " " && e.target.id !== "loop") { if (!e.repeat) toggle(); }
    else return;
    e.preventDefault();
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
};
atlas.onerror = () => statusLine.textContent = "无法解码内嵌的 PNG 画面。";
atlas.src = "data:image/png;base64,"+payload.png;
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="Output directory, defaulting to the source folder")
    parser.add_argument("--fps", type=float, default=24, choices=[24])
    args = parser.parse_args()
    out = args.out or args.input
    payload, count = pack(args.input)
    page = PAGE.replace("__PAYLOAD__", json.dumps(payload, separators=(",", ":"))).encode("utf8")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "viewer.html").open("xb") as f:
        f.write(page)
    print(f"viewer.html  {count} unique display frames  {len(page):,} bytes")
    if len(page) > 5 * 1024**2:
        print("Keep this file outside Git. It exceeds 5 MiB.")


if __name__ == "__main__":
    main()
