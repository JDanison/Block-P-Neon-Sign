// Opens the sign's page on phones in other time zones. Run by tests/test_ui_e2e.py against
// wifi_setup_server.py (its clock is pretend); prints one JSON line per check.
//   argv: port, and optionally a folder for pictures
const { chromium } = require('playwright');
const [, , PORT, PICTURES] = process.argv;
const step = async (name, fn) => {
  let r; try { r = await fn(); } catch (e) { r = e.message; }
  console.log(JSON.stringify({ name, ok: r === true, info: r === true ? '' : JSON.stringify(r) }));
};
(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const errs = [];
  const open = async (timezoneId, query = '') => {
    const c = await b.newContext({ viewport: query ? { width: 1280, height: 800 } : { width: 390, height: 844 }, hasTouch: true, timezoneId });
    const p = await c.newPage();
    p.setDefaultTimeout(6000);
    p.on('pageerror', e => errs.push(e.message));
    p.load = async () => { await p.goto(`http://127.0.0.1:${+PORT + 1}/${query}`); await p.waitForFunction(() => typeof app !== 'undefined' && app.state); await p.waitForTimeout(300); };
    await p.load();
    return p;
  };
  const snap = async (p, name) => { if (PICTURES) await p.screenshot({ path: `${PICTURES}/${name}.png` }); };
  const box = p => p.$eval('.dialog', d => d.textContent).catch(() => null);
  const zone = (p, z) => p.waitForFunction(z => app.state.timezone === z, z).then(() => true);

  const chicago = await open('America/Chicago');
  await step('sets the sign to start with', async () => {
    await chicago.evaluate(() => { document.querySelector('.dialog')?.remove(); cmd('timezone', { zone: 'America/New_York' }); });
    return zone(chicago, 'America/New_York');
  });
  await step('a phone in another zone is asked, in plain words', async () => {
    await chicago.load();
    await snap(chicago, 'zone-ask');
    const t = await box(chicago);
    return /Switch the sign to Central Time\?/.test(t) && /sign is on Eastern Time/.test(t) || t;
  });
  await step('Cancel changes nothing, and it asks only once', async () => {
    await chicago.tap('.dialog [data-a="0"]');
    await chicago.load();
    return await box(chicago) === null && zone(chicago, 'America/New_York');
  });
  await step('Settings still offers it', async () => {
    await chicago.evaluate(() => { openSheet('settings'); });
    await chicago.waitForSelector('[data-act="zone"]');
    await chicago.$eval('[data-act="zone"]', e => e.scrollIntoView({ block: 'center' }));
    await chicago.waitForTimeout(500);
    await snap(chicago, 'zone-settings');
    await chicago.tap('[data-act="zone"]');
    await zone(chicago, 'America/Chicago');
    await chicago.waitForSelector('[data-act="zone"]', { state: 'detached' });
    return true;
  });
  await step('one tap on Switch changes it', async () => {
    const la = await open('America/Los_Angeles');
    await la.tap('.dialog [data-a="1"]');
    return zone(la, 'America/Los_Angeles');
  });
  await step('a zone whose clock always agrees is not asked', async () => {
    await chicago.evaluate(() => cmd('timezone', { zone: 'America/New_York' }));
    await zone(chicago, 'America/New_York');
    return await box(await open('America/Detroit')) === null;
  });
  await step('a browser that hides its zone is not asked', async () => await box(await open('UTC')) === null);
  await step('a zone that agrees only part of the year is asked', async () => /Switch the sign/.test(await box(await open('America/Panama'))));
  await step('the sign itself never asks', async () => await box(await open('America/Chicago', '?screen=1')) === null);
  await step('no errors', async () => errs.length ? errs : true);
  await b.close();
})();
