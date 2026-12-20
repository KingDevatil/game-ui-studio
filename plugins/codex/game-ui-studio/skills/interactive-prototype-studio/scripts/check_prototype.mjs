// Smoke test for a trusted local prototype. No server is started.
import {createRequire} from 'node:module';
import {mkdir, writeFile, stat} from 'node:fs/promises';
import {resolve, join, dirname} from 'node:path';
import {pathToFileURL} from 'node:url';

function local(url) {
  return ['http:', 'https:'].includes(url.protocol) &&
    ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
}
function loadBrowser() {
  const errors = [];
  for (const req of [createRequire(import.meta.url), createRequire(resolve('package.json'))]) {
    for (const name of ['playwright', 'playwright-core']) {
      try { req.resolve(name); } catch { continue; }
      try { return req(name).chromium; } catch (err) { errors.push(err.message.split('\n')[0]); }
    }
  }
  if (errors.length) throw new Error('Playwright load failed: ' + [...new Set(errors)].join(', '));
  throw new Error('Playwright unavailable. Use an existing browser for manual checks.');
}
async function run() {
  const [input, output, w, h] = process.argv.slice(2);
  const width = Number(w), height = Number(h);
  if (!input || !output || ![width,height].every(n => Number.isInteger(n) && n > 0 && n <= 16384))
    throw new Error('Usage: node check_prototype.mjs <file-or-loopback-url> <new-output-dir> <width> <height>');
  const url = /^https?:/i.test(input) ? new URL(input) : pathToFileURL(resolve(input));
  if (url.protocol === 'file:') {
    if (!(await stat(url)).isFile()) throw new Error('Expected an HTML file');
  } else if (!local(url)) throw new Error('Expected loopback URL');
  const chromium = loadBrowser();
  const issues = new Set();
  const report = {width, height};
  const browser = await chromium.launch({headless:true, executablePath:process.env.BROWSER_PATH});
  let collecting = false;
  try {
    const context = await browser.newContext({viewport:{width,height}, serviceWorkers:'block'});
    await context.route('**/*', route => {
      const dest = new URL(route.request().url());
      if (local(dest) || ['file:', 'data:', 'blob:', 'about:'].includes(dest.protocol))
        return route.continue();
      issues.add('external request: ' + dest.origin);
      return route.abort();
    });
    const page = await context.newPage();
    page.on('pageerror', e => issues.add('script: ' + e.message));
    page.on('console', msg => {if (msg.type() === 'error') issues.add(msg.text());});
    page.on('requestfailed', req => issues.add('load failed: ' + req.url().split('?')[0]));
    page.on('response', res => {
      if (res.status() >= 400) issues.add(res.status() + ' ' + res.url().split('?')[0]);
    });
    await mkdir(dirname(resolve(output)), {recursive:true});
    await mkdir(output);
    collecting = true;
    await page.goto(url.href, {waitUntil:'load', timeout:15000});
    await page.waitForFunction(async () => {
      await document.fonts.ready;
      await new Promise(requestAnimationFrame);
      return true;
    }, undefined, {timeout:10000});
    await page.screenshot({path:join(output, 'screenshot.png'), timeout:10000});
    const data = await page.evaluate(() => {
      const seen = new Set(), duplicates = new Set();
      for (const el of document.querySelectorAll('[id]')) {
        const id = Element.prototype.getAttribute.call(el, 'id');
        if (id && seen.has(id)) duplicates.add(id);
        seen.add(id);
      }
      return {title:document.title, duplicateIds:[...duplicates],
        brokenImages:[...document.images].filter(i=>i.complete && !i.naturalWidth).length,
        controls:document.querySelectorAll('button,input,a[href],[role="button"]').length};
    });
    Object.assign(report, data);
    if (data.duplicateIds.length) issues.add('duplicate IDs');
    if (data.brokenImages) issues.add('broken images');
  } catch (error) {
    if (!collecting) throw error;
    issues.add(error.message);
  } finally {
    await browser.close();
  }
  report.issues = [...issues];
  const json = JSON.stringify(report, null, 2);
  await writeFile(join(output,'report.json'), json);
  console.log(json);
  if (issues.size) process.exitCode = 1;
}
run().catch(e => {console.error(e.message); process.exitCode = 2;});
