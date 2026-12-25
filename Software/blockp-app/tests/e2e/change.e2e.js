// Sends files with a change from a phone and answers on the sign. Run by tests/test_ui_e2e.py; prints
// one JSON line per check.   argv: port (see lockdown_server.py), good file, file that fails, forged file, SHOTS folder (optional)
const { chromium } = require('playwright');
const [PORT, GOOD, FAILS, FORGED, SHOTS] = process.argv.slice(2);
const PHONE = `http://127.0.0.1:${PORT}`, SIGN = `http://127.0.0.1:${+PORT + 1}`;
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok, info: String(info).slice(0, 400) }));
const step = async (name, fn) => { try { const r = await fn(); out(name, r === true, r === true ? '' : JSON.stringify(r)); } catch (e) { out(name, false, e.message); } };

(async () => {
  const b = await chromium.launch(), errs = [];
  const open = async (url, opts) => {
    const p = await b.newPage({ deviceScaleFactor: 2, ...opts });
    p.setDefaultTimeout(6000);
    p.on('pageerror', e => errs.push(e.message));
    await p.goto(url);
    await p.waitForFunction(() => typeof app !== 'undefined' && app.state, null, { timeout: 15000 });
    return p;
  };
  const shot = (p, name) => SHOTS && p.screenshot({ path: `${SHOTS}/${name}.png` });
  const phone = await open(PHONE + '/', { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const ready = async () => (await (await fetch(SIGN + '/api/update')).json()).screen;
  await step('a phone\'s page doesn\'t count as the sign\'s screen', async () => {
    await phone.evaluate(() => send({ type: 'ready' })); await phone.waitForTimeout(1300);
    return await ready() === false && (await fetch(PHONE + '/api/update')).status === 404;
  });
  const sign = await open(SIGN + '/?screen=1', { viewport: { width: 1280, height: 800 }, hasTouch: true });
  await step('the sign\'s page says when it\'s showing', async () => { await sign.waitForTimeout(1500); return await ready() === true; });

  await phone.evaluate(() => go('settings'));
  const msg = p => p.textContent('#changeMsg');
  const part = p => p.locator('[data-part=change]');
  const says = (p, re) => p.waitForFunction(r => new RegExp(r).test(document.querySelector('#changeMsg')?.textContent), re.source).then(() => true);
  const gone = p => p.waitForFunction(() => !document.querySelector('.dialog.approve, .dialog.waiting')).then(() => true);
  await step('Settings shows the sign\'s ID and nothing to undo', async () => {
    const t = await part(phone).textContent();
    return /7k2m-9qxp/.test(t) && /Choose file/.test(t) && !/Undo/.test(t);
  });
  await step('the sign\'s own page explains where to go instead', async () => {
    await sign.evaluate(() => { openSheet(); go('settings'); });
    const t = await part(sign).textContent();
    return /on your phone or computer/.test(t) && !/Choose file/.test(t);
  });
  await step('a forged file is refused, and the sign asks nothing', async () => {
    await phone.setInputFiles('#changeFile', FORGED);
    return await says(phone, /isn’t a file made for this sign/) && !(await sign.$('.dialog.approve'));
  });
  const send = async f => { await phone.setInputFiles('#changeFile', f); await sign.waitForSelector('.dialog.approve'); await phone.waitForSelector('.dialog.waiting'); };
  await step('a good file asks on the sign and says what it does', async () => {
    await send(GOOD);
    await part(phone).scrollIntoViewIfNeeded();
    await shot(sign, 'sign-ask'); await shot(phone, 'phone-ask');
    const t = await sign.textContent('.dialog.approve');
    return /Install “Game day look”\?/.test(t) && /Adds a button/.test(t) && /Tap Allow on the sign/.test(await msg(phone));
  });
  await step('Don\'t allow changes nothing', async () => {
    await sign.waitForTimeout(1100); await sign.tap('.dialog.approve [data-a="0"]'); await gone(sign); await gone(phone);
    return await phone.evaluate(() => app.state.change.status) === null;
  });
  await sign.evaluate(() => 0);
  await step('Allow installs it, and both pages follow along', async () => {
    await phone.waitForTimeout(20500);                       // the quiet time after "Don't allow"
    await send(GOOD); await sign.waitForTimeout(1100); await sign.tap('.dialog.approve .primary');
    await says(phone, /^Installing\. /);
    const busy = !(await phone.$('#changeFile'));
    await says(phone, /^Installed: Game day look/); await says(sign, /^Installed: Game day look/);
    await part(phone).scrollIntoViewIfNeeded(); await part(sign).scrollIntoViewIfNeeded(); await phone.waitForTimeout(400);
    await shot(phone, 'phone-installed'); await shot(sign, 'sign-installed');
    return busy;
  });
  await step('a change that doesn\'t work says so', async () => {
    await send(FAILS); await sign.waitForTimeout(1100); await sign.tap('.dialog.approve .primary');
    return says(phone, /went back to how it was/);
  });
  await step('Undo from a phone asks on the sign', async () => {
    await phone.tap('[data-act=undoChange]'); await phone.tap('.dialog .primary');
    await sign.waitForSelector('.dialog.approve'); await sign.waitForTimeout(1100); await sign.tap('.dialog.approve .primary');
    await phone.waitForFunction(() => app.state.change.status === 'undone' && !app.state.change.undo);
    return !(await phone.$('[data-act=undoChange]'));
  });
  out('no page errors', !errs.length, errs.join(' | '));
  await b.close();
})();
