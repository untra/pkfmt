import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';

const {references,official_formats} = JSON.parse(readFileSync('_data/generated.json'));
const browser = await chromium.launch({channel:'chrome'});
try {
  for (const [lang,width] of [['',1200],['es/',390],['fr/',390],['ja/',390]]) {
    const page = await browser.newPage({viewport:{width,height:850}});
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on('pageerror',error => errors.push(error.message));
    page.on('console',message => {if(!page.url().includes("pk3/") && message.type()==='error') console.error(message.text());});
    const root = 'http://localhost/';
    let loads = 0;
    await page.route(root+'**',route => {
      const path = new URL(route.request().url()).pathname.slice(new URL(root).pathname.length);
      if (path === 'registry/formats/pk1/pk1.ksy') loads++;
      return route.fulfill({path:resolve(process.env.PKFMT_SITE || '_site',path,!path || path.endsWith('/')?'index.html':'')});
    });
    for (const path of ['', 'formats/', 'romhacks/', 'databases/', 'compare/']) {
      await page.goto(root+lang+path);
      assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),lang+path);
    }
    await page.goto(root+lang+'databases/');
    await page.selectOption('#profile',{index:2});
    await page.fill('#filter','cyndaquil');
    await page.locator('#entries tr').first().waitFor();
    await page.locator('.languages summary').click();
    await page.locator('.lang-switch:not([aria-current])').first().click();
    assert.equal(await page.inputValue('#filter'),'cyndaquil');
    assert.equal(await page.locator('#profile').evaluate(el=>el.selectedIndex),2);
    const compare = root+lang+'compare/?from=polished-crystal-3.1.x&to=pk3-emerald';
    await page.goto(compare+'&field=unknown');
    await page.locator('#results tr').first().waitFor();
    assert.equal(await page.locator('#field').evaluate(el=>el.selectedIndex),0);
    if (width === 1200) {
      const positions = await page.locator('.filters label').evaluateAll(labels=>labels.map(el=>el.offsetTop));
      assert.equal(new Set(positions).size,1);
    }
    const downloads = () => page.evaluate(()=>performance.getEntriesByType('resource')
      .filter(entry=>entry.name.includes('/downloads/')).length);
    const initialLoads = await downloads();
    for (const [field,count] of [['moves',256],['species_forms',391],['',2249],['abilities',1173]]) {
      await page.selectOption('#field',field);
      assert.equal(await page.locator('#count').textContent(),String(count));
      assert.equal(await page.locator('#results tr').count(),count);
    }
    await page.selectOption('#action','replace');
    await page.locator('#q').fill('cyndaquil');
    assert.equal(await page.locator('#results tr').count(),2);
    assert.equal(await downloads(),initialLoads);
    await page.locator('#results tr').first().waitFor();
    await page.locator('.languages summary').click();
    await page.locator('.lang-switch:not([aria-current])').first().click();
    assert.equal(await page.locator('#q').inputValue(),'cyndaquil');
    assert.equal(await page.inputValue('#field'),'abilities');
    await page.locator('#results tr').first().waitFor();
    assert.equal(await page.locator('#results tr').count(),2);
    await page.fill('#q','');
    await page.selectOption('#action','');
    await page.selectOption('#field','balls');
    const loaded = page.waitForResponse('**/downloads/variants.json');
    await page.selectOption('#to','polished-crystal-3.2.x');
    await loaded;
    assert.equal(await page.inputValue('#field'),'balls');
    await page.selectOption('#field','moves');
    await page.locator('#results tr').first().waitFor();
    await page.selectOption('#field','balls');
    assert.equal(await page.inputValue('#field'),'balls');
    assert.equal(await page.locator('#count').textContent(),'0');
    await page.selectOption('#field','moves');
    assert.equal(await page.locator('#results tr').count(),256);
    await page.goto(root+lang+'formats/pk1/');
    const nested = page.locator('.reference:visible .ksy[data-root^=pokemon]');
    for (const variant of ['party','stored']) {
      if (variant==='stored') await page.locator('[href="#pk1_stored"]').click();
      await page.waitForSelector("#pk1_"+variant+":visible");
      if (variant==='stored') {
        const toggle = page.locator('.languages summary');
        await toggle.press('Enter');
        await page.waitForSelector('.lang-switch[href$="#pk1_stored"]');
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('.languages').evaluate(el=>el.open),false);
      }
      await nested.locator('summary').click();
      await nested.locator('svg a[data-key=dvs]').first().waitFor();
      const widths = await nested.evaluate(el => ['paralyzed','sleep_turns'].map(name =>
        el.querySelector('a[aria-label="'+name+'"] polygon').getBBox().width));
      assert.ok(Math.abs(widths[1]/widths[0]-3)<0.05, widths.join(','));
      await nested.locator('svg a[data-key=dvs]').first().focus();
      assert.equal(await page.locator('.reference:visible tr.selected').getAttribute('data-key'),'dvs');
      await nested.locator('[data-scale]').first().click();
      await nested.locator('[data-fit]').click();
      await nested.locator('[data-nested]').click();
      await nested.locator('svg .edge').first().waitFor({state:'detached'});
      await nested.locator('[data-nested]').click();
      await nested.locator('svg .edge').first().waitFor();
      await nested.locator('summary').click();
      await nested.locator('summary').click();
    }
    assert.equal(loads,1);
    await page.goBack();
    await page.waitForSelector('#pk1_party:visible');
    await page.locator('#pk1_party .ksy summary').first().click();
    await page.waitForSelector('#pk1_party .ksy[data-root=""] svg a[data-key=experience]');
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    for (const format of Object.keys(references)) {
      await page.goto(root+lang+'formats/'+format+'/');
      const variants = await page.locator('.reference').evaluateAll(nodes=>nodes.map(node=>node.id));
      for (const variant of variants) {
        if (variants.length > 1) await page.locator('[href="#'+variant+'"]').click();
        const view = page.locator('#'+variant);
        await view.waitFor();
        const generated = view.locator('.ksy[data-root=""]');
        await generated.locator('summary').click();
        await generated.locator('svg a[data-key]').first().waitFor();
        const links = await generated.locator('svg a').evaluateAll(nodes=>
          nodes.map(node=>node.getAttribute('href')));
        const targets = await view.locator('tr[data-key]').evaluateAll(nodes=>nodes.map(node=>'#'+node.id));
        assert.deepEqual(links, targets);
        if (official_formats.includes(format)) {
          const detailed = view.locator('.ksy:not([data-root=""])');
          await detailed.locator('summary').click();
          await detailed.locator('svg .edge').first().waitFor();
          assert.equal(await detailed.locator('svg a:not([data-key])').count(),0);
          assert.ok(await detailed.locator('svg a').count() > targets.length);
        }
      }
    }
    assert.deepEqual(errors,[]);
    await page.route('**/ksy-diagram.js',route=>route.abort());
    await page.goto(root+lang+'formats/pk3/');
    await page.locator('.ksy summary').first().click();
    await page.waitForFunction(()=>document.querySelector('.ksy [role=status]').textContent===document.querySelector('.ksy').dataset.error);
    assert.equal(await page.locator('.reference:visible .hex-map a').count(),100);
    await page.close();
  }
} finally {
  await browser.close();
}
