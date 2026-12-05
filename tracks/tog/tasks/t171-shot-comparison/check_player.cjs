// Optional browser audit. Install Playwright locally and use a Chromium browser.
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const {resolve}=require('node:path');
const assert=require('node:assert/strict');
const fs=require('node:fs');
(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL || 'msedge'});
  try {
    const page=await browser.newPage();
    const errors=[];
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('request',req=>{if(/^https?:/.test(req.url())) errors.push(req.url())});
    await page.goto(pathToFileURL(resolve(process.argv[2])).href);
    await page.locator('#stage').waitFor();
    const seek=page.locator('#seek');
    assert.equal(await seek.inputValue(),'142');
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('2');
    assert.equal(await seek.inputValue(),'143');
    assert.equal(await page.locator('figure:visible').count(),1);
    assert(await page.locator('[data-arm="rebuilt"]').isVisible());
    await page.keyboard.press('0');
    assert.equal(await page.locator('figure:visible').count(),3);
    await page.locator('#play').click();
    await page.waitForFunction(()=>Number(document.querySelector('#seek').value)>146);
    await page.locator('#play').click();
    const digests=await page.evaluate(async()=>{
      const results={forward:[],rebuilt:[],ordinary:[]};
      for(let frame=142;frame<=168;frame++) {
        const slider=document.querySelector('#seek');
        slider.value=frame;
        slider.dispatchEvent(new Event('input'));
        for (const panel of document.querySelectorAll('figure')) {
          const a=panel.querySelector('canvas').getContext('2d').getImageData(0,0,320,180).data;
          const bytes=Uint8Array.from(a.filter((_,i)=>i%4!==3));
          const hash=await crypto.subtle.digest('SHA-256',bytes);
          results[panel.dataset.arm].push([...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,'0')).join(''));
        }
      }
      return results;
    });
    assert.deepEqual(errors,[]);
    fs.writeFileSync(process.argv[3],JSON.stringify(digests,null,2)+'\n');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
