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
    if (!v && !i) return idleVid.paused ? 'black' : 'black, but the video still runs';
    if (v && i) return 'both';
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
      return r === true ? await picked(phone) === id : r;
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
  // The Animated, Still and Off buttons as a page shows them: the one that's lit, then any grayed out
  const modes = p => p.$$eval('[data-idlemode]', e => e.map(b => b.classList.contains('on') ? b.textContent : b.disabled ? `(${b.textContent})` : '').filter(Boolean).join(' '));
  const settings = async p => { await p.evaluate(() => { go('settings'); document.querySelector('[data-idlemode]').scrollIntoView({ block: 'center' }); }); await wait(200); };
  await step('sign: Animated, Still and Off are on the Settings page', async () => {
    await settings(sign);
    if (await modes(sign) !== 'Animated') return await modes(sign);
    for (const [mode, want] of [['still', /^\/idle\.png loaded/], ['off', /^black$/], ['animated', /^\/idle\.mp4 moving/], ['off', /^black$/], ['still', /^\/idle\.png loaded/], ['animated', /^\/idle\.mp4 moving/]]) {
      await sign.tap(`[data-idlemode="${mode}"]`);
      const r = await until(want);
      if (r !== true || (await modes(sign)).toLowerCase() !== mode) return [mode, r, await modes(sign)];
    }
    return true;
  });
  await step('phone: a picture that can\'t move is Still, with Animated grayed out', async () => {
    await settings(phone);
    await phone.evaluate(() => setIdle({ idle_screen: 'neon_p' })); await until(/neon_p\.jpg loaded/);
    if (await modes(phone) !== '(Animated) Still' || await modes(sign) !== '(Animated) Still') return [await modes(phone), await modes(sign)];
    await phone.tap('[data-idlemode="animated"]', { force: true }); await wait(200);
    if (await modes(phone) !== '(Animated) Still') return 'the grayed-out button did something';
    await phone.tap('[data-idlemode="off"]');
    const off = await until(/^black$/);
    if (off !== true || await modes(phone) !== '(Animated) Off') return [off, await modes(phone)];
    await phone.tap('[data-idlemode="still"]');
    const on = await until(/neon_p\.jpg loaded/);
    await phone.evaluate(() => setIdle({ idle_screen: 'formation' }));
    return on === true ? until(/^\/idle\.mp4 moving/) : on;     // and the formation still moves, as it did before
  });
  await step('off: the clock, the menu\'s glass and the home page follow', async () => {
    await phone.evaluate(() => { setIdle({ idle_on: false }); setSetting('playback.idle_clock', true); });
    const r = await until(/^black$/); await wait(1200);
    const note = () => phone.evaluate(() => { go('settings'); return document.querySelector('#idleNote').textContent; });
    if (!/with the time/.test(await note())) return 'the note leaves out the clock';
    const s = await sign.evaluate(() => { frost(); go('home'); return { clock: document.querySelector('#idleClock').classList.contains('show'),
      glass: Math.max(...document.querySelector('#frost').getContext('2d').getImageData(0, 0, 160, 100).data.filter((_, i) => i % 4 < 3)), now: document.querySelector('#now .t').textContent }; });
    await phone.evaluate(() => setSetting('playback.idle_clock', false));
    return r === true && s.clock && s.glass === 0 && s.now === 'Off' || [r, s];
  });
  await step('off stays off after the sign\'s screen restarts, a stop, and a night', async () => {
    await sign.reload(); await sign.waitForFunction(() => app.state); await wait(500);
    const a = await shown();
    await sign.evaluate(() => cmd('stop')); await wait(300);
    const b = await shown();
    await sign.evaluate(() => cmd('sleep', { on: true })); await wait(300); await sign.evaluate(() => cmd('sleep', { on: false })); await wait(500);
    return [a, b, await shown()].every(s => s === 'black') || [a, b, await shown()];
  });
  await step('phone: the picker says it\'s off, and picking turns it back on', async () => {
    await phone.evaluate(() => go('idle')); await wait(200);
    if (!/is off/.test(await phone.textContent('#idleHint'))) return 'nothing says so';
    await phone.tap('[data-idle="formation"]');                   // the one already picked
    const r = await until(/^\/idle\.mp4 moving/);
    return r === true ? await phone.isHidden('#idleHint') : r;
  });
  await step('300 random taps on two devices: the sign always shows what the settings say', async () => {
    await settings(phone);
    let seed = 7;
    const rnd = n => (seed = seed * 48271 % 2147483647) % n;
    for (let i = 1; i <= 300; i++) {
      const p = rnd(2) ? phone : sign, what = rnd(3) ? ['animated', 'still', 'off'][rnd(3)] : null, id = ['formation', 'neon_p', 'drum_1921'][rnd(3)];
      await p.evaluate(([what, id]) => {
        if (app.view !== (what ? 'settings' : 'idle')) go(what ? 'settings' : 'idle');
        document.querySelector(what ? `[data-idlemode="${what}"]` : `[data-idle="${id}"]`).click();
      }, [what, id]);
      if (i % 30) continue;
      await wait(400);
      const s = await sign.evaluate(() => S().playback), same = await phone.evaluate(() => JSON.stringify(S().playback));
      const want = !s.idle_on ? /^black$/ : s.idle_screen !== 'formation' ? new RegExp(`${s.idle_screen}\\.jpg loaded`) : s.idle_style === 'still' ? /^\/idle\.png loaded/ : /^\/idle\.mp4 moving/;
      const r = await until(want);
      if (r !== true || same !== JSON.stringify(s)) return [i, r, s, same];
    }
    await phone.evaluate(() => { setIdle({ idle_screen: 'formation', idle_on: true, idle_style: 'animated' }); go('idle'); });
    await sign.evaluate(() => { openSheet('home'); go('idle'); });       // the menu closed when its screen restarted
    return until(/^\/idle\.mp4 moving/);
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
  await step('phone: a photo uploads, shows, and is picked, even with the idle screen off', async () => {
    await phone.evaluate(() => setIdle({ idle_on: false })); await until(/^black$/);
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
    await step('phone: a video converts and plays, even with Still on', async () => {
      await phone.evaluate(() => setIdle({ idle_style: 'still' }));
      await phone.setInputFiles('#idleFile', VIDEO);
      const r = await until(/^\/media\/idle\/u\w+\.mp4 moving/, 60000);
      return r === true ? await own() === 2 : r;
    });
    await step('your own video holds still on Still, and moves again on Animated', async () => {
      await phone.evaluate(() => setIdle({ idle_style: 'still' }));
      const a = await until(/^\/media\/idle\/u\w+\.jpg loaded/), hint = await phone.textContent('#idleHint');
      await phone.evaluate(() => setIdle({ idle_style: 'animated' }));
      return a === true && /hold still/.test(hint) ? until(/^\/media\/idle\/u\w+\.mp4 moving/) : [a, hint];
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
      await phone.evaluate(() => setIdle({ idle_on: false })); await wait(300);
      if (!await sign.evaluate(() => vid.classList.contains('show') && !vid.paused)) return 'turning it off stopped the video';
      await sign.evaluate(() => cmd('stop'));
      const off = await until(/^black$/);
      await phone.evaluate(() => setIdle({ idle_on: true }));
      return off === true ? until(/neon_p\.jpg loaded/) : off;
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
    await sign.evaluate(() => go('settings')); await wait(400); await phone.evaluate(() => { go('settings'); document.querySelector('[data-part="idle"]').scrollIntoView({ block: 'center' }); }); await wait(300); await phone.screenshot({ path: process.env.SHOTS + '/phone-settings.png' });
    await sign.evaluate(() => document.querySelector('[data-part="idle"]').scrollIntoView({ block: 'center' })); await wait(300);
    await sign.screenshot({ path: process.env.SHOTS + '/settings.png' });
  }
  await b.close();
})();
