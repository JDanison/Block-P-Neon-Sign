// Picks, uploads and deletes idle screens in a real browser, on a phone and on the sign's own screen, and
// breaks a few. Run by tests/test_ui_e2e.py; prints one JSON line per check.
//   argv: port (see lockdown_server.py: phones on it, the sign's screen on the next one up), a photo, a video
//   ("-" to skip the video checks), a broken photo
const { chromium } = require('playwright');
const [, , PORT, PHOTO, VIDEO, BROKEN] = process.argv;
const PHONE = `http://127.0.0.1:${PORT}`, SIGN = `http://127.0.0.1:${+PORT + 1}`;
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok, info: String(info).slice(0, 400) }));
const step = async (name, fn) => { try { const r = await fn(); out(name, r === true, r === true ? '' : JSON.stringify(r)); } catch (e) { out(name, false, e.message); } };

(async () => {
  const b = await chromium.launch({ args: ['--no-proxy-server'] });
  const errs = [];
  const open = async (url, opts) => {
    const p = await b.newPage(opts);
    p.setDefaultTimeout(5000);
    p.on('pageerror', e => errs.push(e.message));
    p.on('console', m => { if (/Content.Security.Policy/i.test(m.text())) errs.push(m.text()); });
    await p.goto(url);
    await p.waitForFunction(() => typeof app !== 'undefined' && app.state, null, { timeout: 15000 });
    return p;
  };
  const sign = await open(SIGN + '/?screen=1', { viewport: { width: 1280, height: 800 }, hasTouch: true });
  const phone = await open(PHONE + '/#idle', { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const wait = ms => sign.waitForTimeout(ms);
  // What the sign is really showing: the file on screen, and whether it has loaded (or is moving)
  const shown = () => sign.evaluate(() => {
    const v = idleVid.classList.contains('show'), i = idleImg.classList.contains('show');
    if (v === i) return 'both or neither';
    return v ? `${idleVid.getAttribute('src')} ${!idleVid.paused && idleVid.readyState > 1 ? 'moving' : 'stuck'}`
      : `${idleImg.getAttribute('src')} ${idleImg.naturalWidth ? 'loaded' : 'blank'}`;
  });
  const until = async (want, ms = 5000) => {
    for (let t = 0; ; t += 100) { const s = await shown(); if (want.test(s)) return true; if (t > ms) return s; await wait(100); }
  };
  const own = () => phone.$$eval('.idleDel', e => e.length);
  const picked = p => p.$$eval('.idleCard.on', e => e.map(c => c.dataset.idle).join());

  await step('starts on the formation, moving', () => until(/^\/idle\.mp4 moving/));
  await step('phone: the code opens the idle page with every built-in screen', async () =>
    await phone.$$eval('.idleCard', e => e.length) === 5 && await picked(phone) === 'formation');
  for (const id of ['neon_p', 'night_field', 'drum_1921', 'script_name']) {
    await step(`phone: picking ${id} shows it on the sign`, async () => {
      await phone.tap(`[data-idle="${id}"]`);
      const r = await until(new RegExp(`^/ui/idle/${id}\\.jpg loaded`));
      return r === true ? await picked(phone) === id && await phone.isHidden('#idleStyle') : r;
    });
  }
  await step('sign: Settings names it, and the page picks by touch', async () => {
    await sign.tap('#tapzone'); await wait(700);
    await sign.evaluate(() => { go('settings'); document.querySelector('#sheet .body').scrollTop = 60; }); await wait(200);
    if (!/All-American/.test(await sign.textContent('[data-part="idle"]'))) return 'wrong name';
    await sign.tap('[data-act="idleScreens"]'); await wait(200);
    if (await sign.evaluate(() => document.querySelector('#sheet .body').scrollTop)) return 'opened scrolled';
    await sign.tap('[data-idle="formation"]');
    return until(/^\/idle\.mp4 moving/);
  });
  await step('sign: Still and Animated', async () => {
    await sign.tap('#idleStyle [data-v="still"]');
    const a = await until(/^\/idle\.png loaded/);
    await sign.tap('#idleStyle [data-v="animated"]');
    return a === true ? until(/^\/idle\.mp4 moving/) : a;
  });
  await step('sign: adding shows a code that opens the idle page, and Back returns', async () => {
    await sign.tap('[data-act="idlePhone"]'); await wait(200);
    const src = await sign.getAttribute('.qr img', 'src');
    await sign.tap('[data-act="back"]'); await wait(200);
    return /%23idle$/.test(src) && await sign.isVisible('.idleCard') && !(await sign.$('#idleFile'));
  });
  await step('phone: a page opened from far down the last one starts at its top', async () => {
    const top = () => phone.evaluate(() => Math.round(sheet.getBoundingClientRect().top));
    await phone.tap('[data-go="settings"]'); await wait(200);
    const start = await top();
    await phone.evaluate(() => { document.body.scrollTop = 900; });
    if (await top() > start - 300) return 'the page did not scroll';
    await phone.evaluate(() => document.querySelector('[data-act="idleScreens"]').click()); await wait(200);
    if (await top() !== start) return `picker opened at ${await top()}, not ${start}`;
    await phone.evaluate(() => { document.body.scrollTop = 200; });
    await phone.tap('[data-idle="neon_p"]'); await wait(300);
    if (await top() === start) return 'picking a screen jumped to the top';
    await phone.tap('[data-idle="formation"]');
    return until(/^\/idle\.mp4 moving/);
  });
  let photoId;
  await step('phone: a photo uploads, shows, and is picked', async () => {
    await phone.setInputFiles('#idleFile', PHOTO);
    const r = await until(/^\/media\/idle\/u\w+\.jpg loaded/);
    photoId = await picked(phone);
    return r === true ? await own() === 1 && await phone.isHidden('#idleJob') : r;
  });
  await step('phone: a broken photo says why and changes nothing', async () => {
    await phone.setInputFiles('#idleFile', BROKEN);
    await phone.waitForFunction(() => /couldn’t be read/.test(document.querySelector('#idleJob .hint').textContent));
    return await own() === 1 && await picked(phone) === photoId && await until(/^\/media\/idle\/u\w+\.jpg loaded/);
  });
  if (VIDEO !== '-') {
    await step('phone: a video converts and plays', async () => {
      await phone.setInputFiles('#idleFile', VIDEO);
      const r = await until(/^\/media\/idle\/u\w+\.mp4 moving/, 60000);
      return r === true ? await own() === 2 : r;
    });
    await step('it loops', async () => {
      await sign.evaluate(() => { idleVid.currentTime = idleVid.duration - 0.3; }); await wait(1200);
      return await sign.evaluate(() => idleVid.currentTime < 5 && !idleVid.paused);
    });
    await step('a video plays over it, and it comes back after', async () => {
      await sign.evaluate(() => cmd('play_video', { id: 'half1' })); await wait(1200);
      if (!await sign.evaluate(() => vid.classList.contains('show') && !idleVid.classList.contains('show') && idleVid.paused)) return 'video not showing';
      await phone.tap('[data-idle="neon_p"]'); await wait(300);
      if (await sign.evaluate(() => idleImg.classList.contains('show'))) return 'idle screen showed over the video';
      await sign.evaluate(() => cmd('stop'));
      return until(/neon_p\.jpg loaded/);
    });
  }
  await step('phone: deleting the one showing goes back to the formation', async () => {
    await phone.tap(`[data-idle="${photoId}"]`); await until(/^\/media\/idle/);
    const n = await own();
    await phone.tap(`[data-idledel="${photoId}"]`); await phone.tap('.dialog .btn.danger');
    const r = await until(/^\/idle\.mp4 moving/);
    return r === true ? await own() === n - 1 && await picked(phone) === 'formation' : r;
  });
  await step('one that\'s gone falls back to the formation', async () => {
    await phone.evaluate(() => setSetting('playback.idle_screen', 'neon_p')); await until(/neon_p/);
    await phone.evaluate(() => setSetting('playback.idle_screen', 'u000000000000'));
    return until(/^\/idle\.mp4 moving/);
  });
  await step('a formation video that won\'t play falls back to its picture, then recovers', async () => {
    await sign.route('**/idle.mp4', r => r.abort());
    await sign.reload(); await sign.waitForFunction(() => app.state);
    const a = await until(/^\/idle\.png loaded/);
    await sign.unroute('**/idle.mp4');
    await sign.evaluate(() => ws.close());        // as when the sign's server restarts
    return a === true ? until(/^\/idle\.mp4 moving/) : a;
  });
  out('no page errors', !errs.length, errs.join(' | '));
  if (process.env.SHOTS) {
    await phone.reload(); await wait(800); await phone.screenshot({ path: process.env.SHOTS + '/phone.png', fullPage: true });
    await sign.tap('#tapzone'); await wait(700); await sign.evaluate(() => go('idle')); await wait(600); await sign.screenshot({ path: process.env.SHOTS + '/sign.png' });
    await sign.evaluate(() => go('settings')); await wait(400); await sign.evaluate(() => document.querySelector('[data-part="idle"]').scrollIntoView({ block: 'center' })); await wait(300);
    await sign.screenshot({ path: process.env.SHOTS + '/settings.png' });
  }
  await b.close();
})();
