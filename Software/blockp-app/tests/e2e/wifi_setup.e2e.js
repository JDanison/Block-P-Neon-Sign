// Sets up the sign's Wi-Fi from a phone in a real browser, with a wrong password first and nasty network
// names. Run by tests/test_ui_e2e.py; prints one JSON line per check.
//   argv: port (see wifi_setup_server.py), and optionally a folder for pictures of each screen
const { chromium } = require('playwright');
const [, , PORT, PICTURES] = process.argv;
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok, info: String(info).slice(0, 400) }));
const step = async (name, fn) => { try { const r = await fn(); out(name, r === true, r === true ? '' : JSON.stringify(r)); } catch (e) { out(name, false, e.message); } };

(async () => {
  const errs = [];
  const watch = p => {
    p.setDefaultTimeout(6000);
    p.on('pageerror', e => errs.push(e.message));
    p.on('dialog', d => { errs.push('a network name ran as code'); d.dismiss(); });
    p.on('console', m => { if (/Content.Security.Policy/i.test(m.text())) errs.push(m.text()); });
    return p;
  };
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  // Every address leads to the sign, as on its temporary Wi-Fi
  const pb = await chromium.launch({ args: ['--no-proxy-server', `--host-resolver-rules=MAP * 127.0.0.1:${PORT}`] });
  const sign = watch(await b.newPage({ viewport: { width: 1280, height: 800 }, hasTouch: true }));
  const phone = watch(await pb.newPage({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, timezoneId: 'America/Chicago' }));
  const snap = async (p, name) => { if (PICTURES) await p.screenshot({ path: `${PICTURES}/${name}.png` }); };
  const says = (p, sel, re) => p.waitForFunction(([s, r]) => new RegExp(r).test(document.querySelector(s)?.textContent || ''), [sel, re.source]).then(() => true);
  const fits = p => p.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

  await sign.goto(`http://127.0.0.1:${+PORT + 1}/?screen=1`);
  await sign.waitForFunction(() => typeof app !== 'undefined' && app.state);
  const start = async () => {
    await sign.tap('#tapzone');
    await sign.waitForTimeout(700);
    await sign.evaluate(() => go('wifi'));
    await sign.waitForSelector('[data-act="wifiPhone"]');
    await snap(sign, 'sign-wifi');
    await sign.tap('[data-act="wifiPhone"]');
    return says(sign, '#setup', /Scan this with your phone/);
  };
  const loaded = () => sign.waitForFunction(() => { const i = document.querySelectorAll('#setup img'); return i.length === 1 && i[0].complete && i[0].naturalWidth; });
  const inside = () => sign.evaluate(() => { const s = document.querySelector('#setup'); return s.scrollHeight <= innerHeight && s.scrollWidth <= innerWidth; });
  await step('sign: Set up with a phone shows one code', async () => {
    await start();
    await loaded();
    await snap(sign, 'sign-codes');
    return inside();
  });
  await step('sign: Page not loading? shows the second code, and goes back', async () => {
    const src = () => sign.getAttribute('#setup img', 'src');
    const first = await src();
    await sign.tap('[data-setup="help"]');
    await says(sign, '#setup', /10\.42\.0\.1\/setup/);
    await loaded();
    await snap(sign, 'sign-help');
    if (await src() !== '/api/setup?code=page' || !await inside()) return await src();
    await sign.tap('[data-setup="code"]');
    await says(sign, '#setup', /Scan this with your phone/);
    return await src() === first;
  });
  await step('phone: any address opens the setup page', async () => {
    await phone.goto('http://captive.apple.com/hotspot-detect.html');
    await phone.waitForSelector('.group .item');
    await phone.evaluate(() => document.fonts.ready);
    await snap(phone, 'phone-list');
    return phone.url() === 'http://10.42.0.1/setup' && await phone.$$eval('.group .item', e => e.length) === 5 && await fits(phone);
  });
  await step('phone: a network name is only ever text', () => phone.evaluate(() =>
    document.querySelectorAll('img').length === 1 && document.querySelector('.item .k').textContent.includes('<img src=x')));
  await step('phone: uses the sign\'s own look', () => phone.evaluate(() => document.fonts.check('16px Inter') && document.querySelector('.brand img').naturalWidth > 0
    && getComputedStyle(document.querySelector('.group')).borderRadius === '20px'));
  await step('sign: the code makes way for the next step', async () => {
    await says(sign, '#setup', /Now pick your Wi-Fi on your phone/);
    await snap(sign, 'sign-phone');
    return inside();
  });
  await step('phone: the sign\'s own page and photos stay closed', async () =>
    (await phone.evaluate(async () => (await Promise.all(['/api/state', '/api/library', '/api/setup', '/api/wifi'].map(u => fetch(u)))).map(r => r.status))).every(s => s === 403));
  await step('phone: a short password is caught there', async () => {
    await phone.tap('.group .item >> nth=1');
    await phone.fill('input[type=password]', 'short');
    await phone.tap('.gold');
    await snap(phone, 'phone-password');
    return await says(phone, '.bad', /at least 8/) && await fits(phone);
  });
  await step('phone: Show password', async () => {
    await phone.tap('.eye');
    return await phone.$eval('.pw input', i => i.type) === 'text';
  });
  await step('phone: a wrong password is sent, and the page says to stay', async () => {
    await phone.fill('.pw input', 'wrong pass');
    await phone.tap('.gold');
    await says(phone, 'h1', /Joining O'Brien/);
    await snap(phone, 'phone-joining');
    if (!/Keep this page open/.test(await phone.textContent('main'))) return 'no';
    return fits(phone);
  });
  await step('sign: says it is joining', async () => {
    await says(sign, '#setup', /Joining O'Brien "5G" & Söhne 🏈/);
    await snap(sign, 'sign-joining');
    return sign.evaluate(() => !!document.querySelector('#setup .neonP .run'));
  });
  await step('both: say Wrong password within a second of each other, with no code to scan', async () => {
    const at = p => says(p[0], p[1], /Wrong password/).then(() => Date.now());
    const [a, c] = await Promise.all([[phone, '.bad'], [sign, '.setupBad']].map(at));
    await snap(phone, 'phone-wrong');
    await snap(sign, 'sign-wrong');
    if (await sign.$('#setup img')) return 'shows a code';
    return Math.abs(a - c) < 1000 && await phone.textContent('h1') === 'O\'Brien "5G" & Söhne 🏈' || a - c;
  });
  await step('both: say Connected within a second of each other', async () => {
    await phone.fill('.pw input', 'right pass;"\\');
    await phone.tap('.gold');
    const [a, c] = await Promise.all([says(phone, 'h1', /Connected!/), says(sign, '#setup', /Connected to O'Brien/)].map(p => p.then(() => Date.now())));
    await snap(phone, 'phone-done');
    await sign.tap('[data-setup="stop"]');
    await sign.waitForSelector('#setup', { state: 'detached' });
    await sign.waitForFunction(() => !app.state.wifi_setup);
    return Math.abs(a - c) < 1000 || a - c;
  });
  await step('sign: its clock follows the phone\'s time zone', () => sign.waitForFunction(() => app.state.timezone === 'America/Chicago').then(() => true));
  await step('phone: a hidden network with the right password', async () => {
    await start();
    await phone.goto('http://10.42.0.1/setup');
    await phone.tap('.group .item >> nth=4');
    await phone.fill('input[type=text]', 'Hidden <b>x</b>');
    await phone.fill('input[type=password]', 'right pass;"\\');
    await phone.tap('.gold');
    await says(phone, 'main', /This page may close/);
    await snap(phone, 'phone-leaving');
    return says(phone, 'h1', /Joining Hidden <b>x/);
  });
  await step('sign: connected, with a code for its page', async () => {
    await says(sign, '#setup', /Connected to Hidden <b>x<\/b>/);
    await sign.waitForFunction(() => document.querySelector('#setup img')?.naturalWidth);
    await snap(sign, 'sign-done');
    await sign.tap('[data-setup="stop"]');
    await sign.waitForSelector('#setup', { state: 'detached' });
    return true;
  });
  await step('sign: a second time, and Cancel', async () => {
    await start();
    await sign.tap('[data-setup="stop"]');
    await sign.waitForSelector('#setup', { state: 'detached' });
    return true;
  });
  await step('phone: an open network needs no password', async () => {
    await start();
    await phone.goto('http://10.42.0.1/');
    await phone.tap('.group .item >> nth=3');
    if (await phone.$('input')) return 'asked for one';
    await phone.tap('.gold');
    return says(sign, '#setup', /Connected to Cafe/);
  });
  await step('no errors on either page', async () => errs.length ? errs : true);
  await b.close();
  await pb.close();
})();
