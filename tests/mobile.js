// Usage: node tests/mobile.js [optional URL to a running copy]
const { chromium, webkit, devices } = require('playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const assert = require('node:assert/strict');
const target = process.argv[2] || pathToFileURL(path.resolve('Dinh_muc_TT85.html')).href;

async function checkDirectBook(browser, device) {
  const page = await browser.newPage({...devices[device], javaScriptEnabled:false, deviceScaleFactor:1});
  await page.route(/^https?:/, route => route.abort('internetdisconnected'));
  await page.goto(target);
  page.setDefaultTimeout(8000);
  assert.ok(await page.locator('.book').isVisible());
  assert.ok(!await page.locator('#loadingOverlay').isVisible());
  assert.equal(await page.locator('.volume:visible').count(), 9);

  await page.locator('#find > summary').tap();
  const enter = async term => {
    await page.locator('.query button').tap();
    for (const [i, ch] of [...term].entries()) await page.locator('label[for=x'+i+ch+']').tap();
  };
  const checkHit = async (selector, expected) => {
    const result = page.locator(selector).first();
    const panel = page.locator('#' + await result.getAttribute('for') + ' + .sheet');
    const scroll = await page.locator('.matches').evaluate(node => node.scrollTop);
    const url = page.url();
    await result.tap();
    await panel.waitFor({state:'visible'});
    assert.equal(page.url(), url);
    assert.match(await panel.innerText(), expected);
    await panel.locator('.sheet-bar label').tap();
    await panel.waitFor({state:'hidden'});
    assert.equal(await page.locator('.matches').evaluate(node => node.scrollTop), scroll);
    assert.ok(await result.isVisible());
  };
  await enter('AC43211');
  await page.locator('.kb7 .del').tap();
  await page.locator('label[for=x60]').tap();
  await checkHit('.matches > div > label.x0A.x1C.x24.x33.x42.x51.x60', /3\.798/);
  await enter('BETONG');
  await page.locator('.matches .term.x0B.x1E.x2T.x3O.x4N.x5G > summary').first().tap();
  await checkHit('.matches .term[open] label', /11\.11/);
  await enter('AF88410');
  const versions = '.matches > div > label.x0A.x1F.x28.x38.x44.x51.x60';
  assert.equal(await page.locator(versions + '.new').isVisible(), true);
  assert.equal(await page.locator(versions + '.old').isVisible(), false);
  await checkHit(versions + '.new', /Máy khác\s+%\s+5/);
  await page.locator('label[for="original"]').tap();
  assert.equal(await page.locator(versions + '.new').isVisible(), false);
  assert.equal(await page.locator(versions + '.old').isVisible(), true);
  await checkHit(versions + '.old', /TT38.*470/);
  await page.locator('#find > summary').tap();

  // Navigate through native controls only, including the range containing
  // the desired code. Do not open the details by setting attributes in JS.
  async function openCode(appendix, family, code, filter) {
    const volume = page.locator('.volume').nth(appendix - 1);
    const group = volume.locator('.family').filter({has:page.locator('summary > b').filter({hasText:new RegExp('^'+family+'$')})}).first();
    const sheet = page.locator('.sheet.' + filter).filter({has:page.locator('.code-list').filter({hasText:code})}).first();
    const id = await sheet.evaluate(node => node.previousElementSibling.id);
    const entry = group.locator('.entry[for="' + id + '"]');
    const range = entry.locator('xpath=ancestor::details[contains(@class,"range")]');
    for (const section of [volume, group, range]) {
      if (section === range && !await section.count()) continue;
      if (await section.getAttribute('open') == null) await section.locator(':scope > summary').tap();
    }
    await entry.tap();
    assert.ok(await sheet.locator('.bx').first().isVisible(), code);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    return sheet;
  }

  await page.locator('label[for="changes"]').tap();
  assert.equal(await page.locator('.volume:visible').count(), 5);
  const ras = await openCode(2,'AC','AC.43210','new');
  assert.match(await ras.locator('table').first().innerText(), /3\.798/);
  await ras.locator('.bn > summary').first().tap();
  assert.match(await ras.locator('.bn[open]').first().innerText(), /180kg/);
  await ras.locator('.sheet-bar label').tap();
  const fresh = await openCode(2,'AF','AF.88410','new');
  assert.match(await fresh.locator('table').first().innerText(), /Máy khác\s+%\s+5/);
  await fresh.locator('.sheet-bar label').tap();
  await page.locator('label[for="original"]').tap();
  assert.ok(!await fresh.isVisible());
  const old = await openCode(2,'AF','AF.88410','old');
  assert.match(await old.locator('.sheet-bar small').innerText(), /TT38.*470/);
  await old.locator('.sheet-bar label').tap();
  await page.locator('label[for="merged"]').tap();
  assert.ok(!await old.isVisible());
  const survey = await openCode(1,'CA','CA.11110','common');
  assert.match(await survey.locator('table').first().innerText(), /Paraphin/);
  await survey.locator('.sheet-bar label').tap();
  const mix = await openCode(7,'11','11.14111','new');
  assert.match(await mix.locator('table').first().innerText(), /215\s+0,526/);
  await page.close();
}

async function check(browserType, device, options = {}) {
  const browser = await browserType.launch(options);
  try {
    const page = await browser.newPage({...devices[device], locale:'vi-VN', deviceScaleFactor:1});
    const local = target.startsWith('file:');
    const network = [];
    page.on('request', request => {
      if (/^https?:/.test(request.url())) network.push(request.url());
    });
    if (local) {
      // WebKit's emulated offline switch blocks even the initial file: navigation.
      // Block all HTTP(S) explicitly and reject any use of fetch for local data.
      if (browserType === chromium) await page.context().setOffline(true);
      await page.route(/^https?:/, route => route.abort('internetdisconnected'));
      await page.addInitScript(() => {
        window.fetch = () => { throw new Error('Offline test does not allow fetch'); };
      });
    }
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    page.on('console', msg => { if (msg.type() === 'error') console.log(msg.text()); });
    const fits = async () => {
      const [screen, width] = await page.evaluate(() => [innerWidth, document.documentElement.scrollWidth]);
      assert.ok(width <= screen + 1, device + ': ' + width + ' > ' + screen);
    };
    const shot = async name => {
      if (process.env.SCREENSHOTS) await page.screenshot({path:path.join(process.env.SCREENSHOTS,device+'-'+name+'.png')});
    };
    const tap = s => page.locator(s).first().tap();
    const text = s => page.locator(s).innerText();
    const find = async code => {
      await page.fill('#searchInput',code);
      await tap('#searchButton');
      await page.locator('#resultsBody tr[data-id]').first().waitFor();
      assert.ok((await page.locator('.code-cell').first().innerText()).startsWith(code),code);
      await tap('#resultsBody tr[data-id]');
      await page.locator('.detail-code').waitFor();
      assert.ok((await text('.detail-code')).includes(code));
      await fits();
    };
    await page.goto(target, {waitUntil:'domcontentloaded'});
    await page.locator('#loadingOverlay.hidden').waitFor({state:'attached'});
    assert.ok((await text('#topbarMeta')).includes('8 phụ lục'));
    if (local) {
      assert.ok((await text('#topbarMeta')).includes('15.143'));
      assert.ok(await page.evaluate(async () => {
        for (let i = 1; i <= 8; i++) {
          const details = await readData('data/details-PL' + i + '.json');
          if (!Object.keys(details.pages).length) return false;
        }
        return true;
      }));
    }
    await fits();
    await shot('home');
    await tap('#filterToggle');
    await page.selectOption('#appendixFilter','PL7');
    await tap('#changesOnly');
    await tap('#filterToggle');
    await find('11.14111');
    assert.match(await text('.selected-values'),/215/);
    assert.match(await text('.selected-values'),/0,526/);
    await shot('mix');
    await tap('.full-table summary');
    await fits();
    await tap('.detail-back');
    await page.locator('.results-pane').waitFor();
    assert.equal(await page.inputValue('#appendixFilter'),'PL7');
    assert.equal(await page.inputValue('#searchInput'),'11.14111');
    await tap('#resetFilters');
    await find('SE.47334');
    assert.match(await text('.selected-values'),/2,83/);
    await tap('.detail-back');
    await page.locator('.results-pane').waitFor();
    await find('AF.88410');
    assert.match(await text('.selected-values'),/Máy khác \(%\)\s+5/);
    await page.selectOption('#edition','38');
    await page.locator('.origin').filter({hasText:'TT38'}).waitFor();
    assert.match(page.url(), /tt=38/);
    await page.reload();
    await page.locator('.origin').filter({hasText:'TT38'}).waitFor();
    await page.selectOption('#edition','85');
    await page.locator('.origin').filter({hasText:'TT85'}).waitFor();
    await tap('.detail-back');
    await page.locator('.results-pane').waitFor();
    await find('MO.01601');
    assert.match(await text('.guidance-block'),/15° đến 90°/);
    await tap('.detail-back');
    await page.locator('.results-pane').waitFor();
    await find('CA.11110');
    assert.match(await text('#detailPane'),/Paraphin/);
    await fits();
    await tap('#tabChanges');
    await page.fill('#noteSearch','ham duong sat');
    await page.locator('#changeNotes .note').filter({hasText:'k = 1,15'}).first().waitFor();
    await page.waitForFunction(() => document.querySelectorAll('#changeNotes .note').length === 1);
    await tap('#changeNotes summary');
    await fits();
    await tap('#tabSearch');
    await page.setViewportSize({width:320,height:568});
    await fits();
    await find('C5111');
    await fits();
    await page.setViewportSize({width:844,height:390});
    await fits();
    await tap('.detail-back');
    await page.locator('.results-pane').waitFor();
    await fits();
    assert.deepEqual(errors,[]);
    if (local) {
      assert.deepEqual(network, []);
      await page.close();
      await checkDirectBook(browser, device);
    }
    console.log(device, browser.version(), 'OK');
  } finally { await browser.close(); }
}
(async () => {
  await check(webkit, 'iPhone 13');
  await check(chromium, 'Pixel 7', {channel:'chrome', args:['--disable-gpu','--disable-gpu-compositing']});
})().catch(e => { console.error(e); process.exitCode = 1; });
