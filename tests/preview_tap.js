// Exercise the exported file in a preview that disables scripts and internal links.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {webkit, chromium, devices} = require('playwright');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const source = path.resolve('Dinh_muc_TT85.html');

async function preview(engine, device, links) {
  const browser = await engine.launch(engine === webkit ? {} :
    {channel:'chrome', args:['--disable-gpu','--disable-gpu-compositing']});
  try {
    const page = await browser.newPage({...devices[device], javaScriptEnabled:false, deviceScaleFactor:1});
    page.setDefaultTimeout(8000);
    const target = pathToFileURL(source).href;
    const html = fs.readFileSync(source, 'utf8');
    const previewHtml = links ? html : html.replace(/\s+href="#[^"]*"/g, '');
    await page.route(/^https?:/, r => r.abort());
    await page.route(target, r => r.fulfill({body:previewHtml,contentType:'text/html; charset=utf-8'}));
    await page.goto(target);
    const results = page.locator('.matches > div > .x0A.x1C.x24.x33.x42.x51.x60').first();
    if (!links) assert.equal(await results.getAttribute('href'), null);
    await page.locator('#find > summary').tap();
    for (const [i, ch] of [...'AC43210'].entries()) await page.locator('label[for=x'+i+ch+']').tap();
    assert.match(await results.innerText(), /AC\.43210/);
    await results.tap();
    const visible = page.locator('.book .bx:visible');
    console.log(device, links ? 'links enabled' : 'links blocked', 'AC.43210 visible tables:', await visible.count());
    assert.ok(await visible.count(), 'Found AC.43210 but tapping did not open its table');
    assert.match(await visible.first().innerText(), /3\.798/);
  } finally {
    await browser.close();
  }
}
(async () => {
  const links = process.argv.includes('--links');
  await preview(webkit,'iPhone 13',links);
  if (process.argv.includes('--android')) await preview(chromium,'Pixel 7',links);
})().catch(err => {console.error(err); process.exitCode = 1;});
