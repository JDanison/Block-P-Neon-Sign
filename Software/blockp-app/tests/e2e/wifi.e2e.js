// The Wi-Fi page in a real browser, on the sign and on a phone: what it lists, details, the default network, and
// the question before forgetting. Run by tests/test_ui_e2e.py; prints one JSON line per check.
//   argv: port (see wifi_server.py), and optionally a folder for pictures
const { chromium } = require('playwright');
const [, , PORT, PICTURES] = process.argv;
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok, info: String(info).slice(0, 400) }));
const step = async (name, fn) => { try { const r = await fn(); out(name, r === true, r === true ? '' : JSON.stringify(r)); } catch (e) { out(name, false, e.message); } };
const NASTY = '<img src=x onerror=alert(1)>';

(async () => {
  const errs = [], b = await chromium.launch({ args: ['--no-proxy-server'] });
  const open = async (port, query, viewport, more = {}) => {
    const p = await (await b.newContext({ viewport, hasTouch: true, ...more })).newPage();
    p.setDefaultTimeout(6000);
    p.on('pageerror', e => errs.push(e.message));
    p.on('dialog', d => { errs.push('a network name ran as code'); d.dismiss(); });
    p.on('console', m => { if (/Content.Security.Policy/i.test(m.text())) errs.push(m.text()); });
    await p.goto(`http://127.0.0.1:${port}/${query}`);
    await p.waitForFunction(() => typeof app !== 'undefined' && app.state);
    return p;
  };
  const sign = await open(+PORT + 1, '?screen=1', { width: 1280, height: 800 });
  const phone = await open(PORT, '', { width: 375, height: 667 }, { isMobile: true });
  const snap = async (p, name) => { if (PICTURES) await p.screenshot({ path: `${PICTURES}/${name}.png` }); };
  const settled = p => p.waitForFunction(() => app.wifiData && !app.wifiLoading && app.state.wifi.status !== 'connecting');
  const text = (p, sel) => p.$$eval(sel, e => e.map(x => x.textContent.replace(/\s+/g, ' ').trim()));
  const group = (p, title) => p.evaluate(t => { const h = [...document.querySelectorAll('.whead')].find(x => x.querySelector('h3').textContent === t); return h ? [...h.nextElementSibling.querySelectorAll('[data-net]')].map(x => x.dataset.net) : null; }, title);
  const until = (p, re) => p.waitForFunction(r => new RegExp(r).test(document.querySelector('#sheetIn').textContent), re.source).then(() => true);
  const same = (a, c) => JSON.stringify(a) === JSON.stringify(c) || a;
  // Everything on the page fits across, and every button is big enough for a finger and has a name
  const fits = p => p.evaluate(() => {
    const body = document.querySelector('.body');
    const bad = [...body.querySelectorAll('button')].filter(x => { const r = x.getBoundingClientRect(); return r.height < 36 || r.width < 44 || r.right > innerWidth + 1 || r.left < -1 || !(x.textContent.trim() || x.getAttribute('aria-label') || x.getAttribute('aria-labelledby')); });
    return document.documentElement.scrollWidth <= innerWidth && body.scrollWidth <= body.clientWidth && !bad.length || bad.map(x => x.outerHTML.slice(0, 90)).concat(body.scrollWidth, body.clientWidth);
  });

  await step('sign: the Settings row opens the page', async () => {
    await sign.tap('#tapzone'); await sign.waitForTimeout(600);
    await sign.evaluate(() => go('settings')); await sign.waitForTimeout(300);
    await sign.tap('[data-act="wifi"]');
    await settled(sign); await sign.waitForTimeout(700); await settled(sign);
    await snap(sign, 'sign-list');
    return fits(sign);
  });
  await step('sign: connected, saved and other networks are apart', async () =>
    same([await group(sign, 'Current network'), await group(sign, 'Saved networks'), await group(sign, 'Other networks')],
      [['Home'], ['Home 2.4', "Grandma's house"], [NASTY, 'W'.repeat(32), 'Coffee shop guest']]));
  await step('sign: a pressed row lights up across its whole width, then fades', async () => {
    const c = await sign.context().newCDPSession(sign), box = await (await sign.$('[data-net="Home 2.4"]')).boundingBox();
    const look = () => sign.evaluate(() => { const r = document.querySelector('[data-net="Home 2.4"]').closest('.wrow'); return [getComputedStyle(r).backgroundColor, r.offsetWidth === r.parentElement.offsetWidth]; });
    const before = await look();
    await c.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: box.x + 200, y: box.y + 20, button: 'left', clickCount: 1 });
    const pressed = await look(); await snap(sign, 'sign-pressed');
    await c.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: 640, y: 20, button: 'left', clickCount: 1 });
    await sign.waitForTimeout(450);
    const after = await look();
    return (pressed[0] !== before[0] && pressed[1] && after[0] === before[0] && await sign.evaluate(() => app.view === 'wifi')) || [before, pressed, after];
  });
  await step('sign: details of the connected network', async () => {
    await sign.tap('[data-net="Home"]');
    await snap(sign, 'sign-details');
    const t = (await text(sign, '.body'))[0];
    return (/Connected/.test(t) && /192\.0\.2\.32/.test(t) && /5 GHz/.test(t) && /Strong \(82%\)/.test(t) && /WPA2/.test(t) && !await sign.$('[data-act="netJoin"]') && await fits(sign)) || t;
  });
  await step('sign: making it the default shows everywhere', async () => {
    const slid = await sign.evaluate(async () => {        // the switch itself moves, rather than being replaced
      const b = document.querySelector('[data-act="netDefault"]');
      b.click(); await new Promise(r => setTimeout(r, 120));
      const x = new DOMMatrix(getComputedStyle(b, '::after').transform).e;
      return b.isConnected && x > 0 && x <= 24;
    });
    if (!slid) return 'the switch jumped';
    await sign.waitForSelector('[data-act="netDefault"][aria-checked="true"]');
    await sign.evaluate(() => go('wifi')); await settled(sign);
    return until(sign, /Connected · Default/);
  });
  await step('sign: making another one the default moves it, and the sign stays put', async () => {
    await sign.tap('[data-netinfo="Home 2.4"]');
    await sign.tap('[data-act="netDefault"]');
    await sign.waitForSelector('[data-act="netDefault"][aria-checked="true"]');
    await sign.evaluate(() => go('wifi')); await sign.waitForTimeout(600); await settled(sign);
    return same(await sign.evaluate(() => [app.wifiData.current, app.wifiData.saved.filter(s => s.default).map(s => s.ssid)]), ['Home', ['Home 2.4']]);
  });
  await step('sign: a saved network out of range can only be looked at', async () => {
    await sign.tap('[data-net="Grandma\'s house"]');
    return await until(sign, /Saved, not in range/) && !await sign.$('[data-act="netJoin"]') && !await sign.$('[data-act="netPassword"]');
  });
  const forget = () => sign.tap('[data-act="netForget"]');
  await step('sign: forgetting asks first, and a double tap is not a yes', async () => {
    await forget();
    const [box] = await text(sign, '.dialog');
    await snap(sign, 'sign-forget');
    const yes = await sign.evaluate(() => { const r = document.querySelector('.dialog [data-a="1"]').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
    await sign.tap('.dialog [data-a="0"]');
    await forget();
    await sign.touchscreen.tap(...yes);           // at once
    const still = !!await sign.$('.dialog');
    if (still) await sign.tap('.dialog [data-a="0"]');
    await sign.waitForTimeout(500);
    return (/Forget “Grandma's house”\?/.test(box) && still && await sign.evaluate(() => app.wifiData.saved.length === 3)) || [box, still];
  });
  await step('sign: yes forgets it, and goes back to the list', async () => {
    await forget(); await sign.tap('.dialog [data-a="1"]');
    await sign.waitForFunction(() => app.view === 'wifi'); await sign.waitForTimeout(500); await settled(sign);
    return same(await group(sign, 'Saved networks'), ['Home 2.4']);
  });
  await step('sign: a wrong password says so, and Try again asks for it again', async () => {
    await sign.tap(`[data-net="${NASTY}"]`);
    for (const k of 'wrongpass') await sign.tap(`[data-key="${k}"]`);
    await sign.tap('[data-key="join"]');
    await until(sign, /Connecting…/);
    await until(sign, /Wrong password/); await sign.waitForTimeout(700); await settled(sign);
    await snap(sign, 'sign-wrong');
    await sign.tap('[data-act="wifiRetry"]');
    return same(await sign.evaluate(() => [app.view, app.join.ssid, app.join.password]), ['join', NASTY, '']);
  });
  await step('sign: a tap on a saved network joins it', async () => {
    await sign.evaluate(() => go('wifi')); await sign.waitForTimeout(600); await settled(sign);
    const to = await sign.evaluate(() => app.wifiData.current === 'Home' ? 'Home 2.4' : 'Home');
    await sign.tap(`[data-net="${to}"]`);
    await sign.waitForFunction(s => app.wifiData.current === s, to);
    return same(await group(sign, 'Current network'), [to]);
  });
  await step('sign: a button stays put while other things change', async () => {
    await sign.waitForTimeout(800); await settled(sign);
    return sign.evaluate(async () => {
      const el = document.querySelector('[data-net]');
      for (let i = 1; i < 8; i++) { cmd('volume', { value: 10 * i }); await new Promise(r => setTimeout(r, 60)); }
      return el.isConnected;
    });
  });

  await step('phone: the page fits a small phone', async () => {
    await phone.evaluate(() => go('wifi')); await phone.waitForTimeout(700); await settled(phone);
    await snap(phone, 'phone-list');
    return fits(phone);
  });
  await step('phone: details fit too, even with the longest name', async () => {
    await phone.tap(`[data-netinfo="${'W'.repeat(32)}"]`);
    if (await phone.evaluate(() => app.view) !== 'net') return 'not opened';
    const r = await fits(phone);
    await phone.evaluate(() => { app.net = app.wifiData.current; go('net'); });
    await snap(phone, 'phone-details');
    return r === true ? fits(phone) : r;
  });
  await step('phone: forgetting and the default wait for a tap on the sign', async () => {
    for (const act of ['netDefault', 'netForget']) {
      await phone.evaluate(() => { app.net = 'Home 2.4'; go('net'); });
      const before = await phone.evaluate(() => JSON.stringify(app.wifiData.saved));
      await phone.tap(`[data-act="${act}"]`);
      if (act === 'netForget') { await snap(phone, 'phone-forget'); await phone.tap('.dialog [data-a="1"]'); }
      await phone.waitForSelector('.dialog.waiting');
      await phone.evaluate(() => loadWifi(true));
      if (await phone.evaluate(() => JSON.stringify(app.wifiData.saved)) !== before) return act + ' did not wait';
      await sign.waitForSelector('.dialog.approve'); await sign.waitForTimeout(1100);
      await sign.tap('.dialog.approve [data-a="1"]');
      await phone.waitForFunction(b => JSON.stringify(app.wifiData.saved) !== b, before);
    }
    return same(await phone.evaluate(() => app.wifiData.saved.map(s => s.ssid)), ['Home']);
  });
  await step('sign: the last saved network says what forgetting it means', async () => {
    await sign.evaluate(() => go('wifi')); await sign.waitForTimeout(1200); await settled(sign);
    await sign.tap('[data-netinfo="Home"]'); await forget();
    const [box] = await text(sign, '.dialog');
    await sign.tap('.dialog [data-a="1"]');
    await sign.waitForFunction(() => app.view === 'wifi'); await until(sign, /Not connected/);
    return /only saved network/.test(box) || box;
  });
  out('no errors, and no network name ran as code', !errs.length, errs.join(' | '));
  await b.close();
})();
