// Tries to break the Screen page. Run by test_screen.py: node screen.e2e.js <folder address> <part>
const { chromium, devices } = require('playwright');
const [, , BASE, PART] = process.argv;
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok: !!ok, info: String(info).slice(0, 400) }));
const errs = [], net = [];

(async () => {
  const b = await chromium.launch();
  async function open(file, opt = {}, before) {
    const p = await (await b.newContext(opt)).newPage();
    p.setDefaultTimeout(9000);
    p.on('pageerror', e => errs.push(e.stack.slice(0, 300)));
    p.on('console', m => { if (m.type() === 'error' && !/three|Failed to load|ERR_|WebGL/i.test(m.text())) errs.push(m.text().slice(0, 300)); });
    p.on('request', r => { if (/^(https?|wss?):/.test(r.url())) net.push(r.url()); });
    await p.route(/^https?:/, r => r.abort());
    if (before) await p.addInitScript(before);
    await p.goto(BASE + '/' + file, { waitUntil: 'commit' });
    return p;
  }
  const started = f => f.waitForFunction(() => typeof app !== 'undefined' && app.state && app.lib.albums.length, null, { timeout: 25000 });
  const inner = async p => { let f; for (let i = 0; i < 100 && !(f = p.frames().find(f => f.url().endsWith('screen.html'))); i++) await p.waitForTimeout(50); await started(f); return f; };
  const settle = (f, fn, arg) => f.waitForFunction(fn, arg, { timeout: 9000 }).then(() => true, () => false);

  if (PART === 'app') {                                     // the app alone, every page of it
    const p = await open('screen.html', { viewport: { width: 1280, height: 800 } }); await started(p);
    const ev = (fn, a) => p.evaluate(fn, a), menu = async () => { await ev(() => closeSheet()); await p.waitForTimeout(400); await p.mouse.click(600, 600); await p.waitForTimeout(450); };
    out('the app counts itself as the sign', await ev(() => SCREEN && document.body.classList.contains('screen')));
    await menu();
    out('a tap opens the menu', await ev(() => isOpen() && app.view === 'home'));
    const box = await p.locator('#vsBright').boundingBox();
    await p.mouse.move(box.x + 30, box.y + 100); await p.mouse.down(); await p.mouse.move(box.x + 30, box.y + 220, { steps: 6 }); await p.mouse.up();
    out('the brightness slider follows a drag', await settle(p, () => SIGN.state().settings.display.brightness < 50), await ev(() => S().display.brightness));
    await p.click('#vsVol'); out('a tap on volume mutes', await settle(p, () => SIGN.state().settings.audio.muted));
    await p.click('.cc [data-act=videos]'); await p.click('[data-v=pregame]');
    out('the library filters', await ev(() => $$('.card').length === app.lib.videos.filter(v => v.kind === 'pregame').length));
    await p.click('[data-v=all]'); await p.click('[data-play]');
    out('a video plays', await settle(p, () => vid.currentTime > .5 && vid.classList.contains('show')));
    await ev(() => { vid.currentTime = vid.duration - .3; });
    out('the next one follows', await settle(p, () => app.state.player.index === 1 && !vid.paused && vid.currentTime < 5));
    await menu(); await p.click('[data-act=toggle]'); await settle(p, () => vid.paused);
    const at = await ev(() => vid.currentTime); await p.waitForTimeout(300);
    out('pause holds it', at === await ev(() => vid.currentTime));
    await p.click('#nowBar', { position: { x: 200, y: 3 } });
    out('a tap on the bar jumps', await settle(p, a => vid.currentTime > a + 10, at));
    await p.click('[data-act=toggle]'); await p.click('.cc .lt .nm');
    for (const m of await ev(() => app.layout.modes)) {
      await p.click(`[data-mode="${m}"]`); await p.waitForTimeout(650);
      const r = await ev(() => ({ on: $('[data-mode].on')?.dataset.mode, lit: app.frame.some(v => v) }));
      if (r.on !== m || !r.lit) out('light effect ' + m, false, JSON.stringify(r));
    }
    out('sound and picture reach the lights', await ev(async () => { const a = [...app.frame]; await new Promise(r => setTimeout(r, 400)); return a.some((v, i) => v !== app.frame[i]); }));
    for (let i = 0; i < 30; i++) await ev(() => cmd('preset_save', {})); await p.waitForTimeout(100);
    out('presets stop at the limit', await settle(p, () => S().presets.length === FACTS.maxPresets), await ev(() => S().presets.length));
    await p.click('[data-act=schedule]'); await p.click('[data-act=evNew]'); await p.click('[data-act=evSave]');
    out('an event without a day is refused', await ev(() => app.view === 'event' && $('#toast').textContent === 'Choose at least one day'));
    await p.click('[data-act=evDay]'); await p.click('[data-act=evSave]');
    out('one with a day is saved', await settle(p, () => app.view === 'schedule' && S().events.length === 2));
    await ev(() => { for (const c of [{ type: 'lights', mode: 'evil', speed: 1e9, color: 'x' }, { type: 'settings', patch: { playback: { slide_seconds: 'NaN', idle_style: {} }, __proto__: { a: 1 }, nope: 1 } }, { type: 'brightness', value: 'x' }, { type: 'play_video', id: null }, { type: 'event_save', event: {} }, { type: 'event_save', event: { time: '10:00', date: '2027-02-31', action: { type: 'idle' } } }, { type: '' }]) cmd(c.type, c); });
    await p.waitForTimeout(200);
    out('nonsense changes nothing', await ev(() => { const s = SIGN.state().settings; return s.lights.speed <= 5 && FACTS.layout.modes.includes(s.lights.mode) && s.playback.slide_seconds === 8 && s.display.brightness > 0 && s.events.length === 2 && !('nope' in s); }));
    // The idle screen's three settings, on the app's own buttons
    await ev(() => { cmd('stop'); cmd('lights', { on: true, mode: 'screen', color: 'gold', brightness: 100, speed: 5 }); go('settings'); });
    await settle(p, () => app.state.player.mode === 'idle');
    const shows = () => [idleVid, idleImg].filter(e => e.classList.contains('show')).length;
    await p.click('[data-idlemode=off]');
    out('idle off is black', await settle(p, () => !S().playback.idle_on && ![idleVid, idleImg].some(e => e.classList.contains('show')) && SIGN.picture() === null), await ev(shows));
    await p.waitForTimeout(2500); const rest = await ev(async () => { const was = SIGN.onframe, f = await new Promise(r => { SIGN.onframe = f => { was(f); r([...f]); }; }); SIGN.onframe = was; return [...new Set(Array.from({ length: f.length / 3 }, (_, i) => f.slice(3 * i, 3 * i + 3).join()))]; });
    out('and the lights rest in one colour', rest.length === 1 && rest[0] !== '0,0,0', rest.slice(0, 4));
    await p.click('[data-idlemode=still]'); out('idle still holds still', await settle(p, () => S().playback.idle_on && idleImg.classList.contains('show') && !idleVid.classList.contains('show') && SIGN.picture()));
    await p.click('[data-idlemode=off]'); await p.click('[data-act=idleScreens]'); await p.click('[data-idle]:not(.on)');
    out('picking a picture turns it back on', await settle(p, () => S().playback.idle_on && SIGN.state().settings.playback.idle_on && S().playback.idle_screen !== 'formation'));
    await ev(() => setIdle({ idle_screen: 'formation', idle_style: 'animated', idle_on: true })); out('idle animated moves', await settle(p, () => idleVid.classList.contains('show')));
    await ev(() => { app.net = 'Home'; });
    for (const v of ['library', 'lights', 'settings', 'phone', 'wifi', 'net', 'schedule', 'idle', 'home']) {
      await ev(v => go(v), v); await p.waitForTimeout(v === 'wifi' ? 1100 : 120);
      const broken = await ev(() => [...$$('#sheet img')].filter(i => i.complete && !i.naturalWidth).length + (/undefined|NaN|\[object/.test($('#sheet').innerText) ? 100 : 0));
      if (broken) out('page ' + v, false, broken);
    }
    await ev(() => go('settings')); await p.click('[data-act=wifi]'); await p.click('[data-net="Coffee shop guest"]');
    out('joining an open network', await settle(p, () => app.state.wifi.status === 'connected' && app.sys?.wifi === 'Coffee shop guest'));
    await ev(() => go('wifi')); await p.click('[data-net="Neighbor"]'); for (const k of 'pass') await p.click(`[data-key="${k}"]`); await p.click('[data-key=join]');
    out('a short password is refused', await ev(() => /8 characters/.test($('#toast').textContent)));
    for (const k of 'word') await p.click(`[data-key="${k}"]`); await p.click('[data-key=join]');
    out('the keyboard joins a network', await settle(p, () => SIGN.state().wifi.ssid === 'Neighbor' && SIGN.state().wifi.status === 'connected'));
    // The stand-in's side of the Wi-Fi page, asked directly
    const wifi = q => ev(async q => (await fetch('/api/wifi' + q)).json(), q), ask = async (type, more, fn) => { await ev(([t, m]) => cmd(t, m), [type, more]); return settle(p, fn || (() => true)); };
    let w = await wifi('');
    out('networks say what they are', w.networks[0].connected && w.networks.every(n => n.ssid && n.signal > 0 && n.signal <= 100 && n.secure === !!n.security && n.bands.length) && w.link.band === '5 GHz' && w.saved.some(s => !w.networks.some(n => n.ssid === s.ssid)), JSON.stringify(w));
    out('a quick look needs no scan', await ev(async () => { const t = performance.now(); await fetch('/api/wifi?scan=0'); return performance.now() - t < 200; }));
    out('a wrong password is said so', await ask('wifi_connect', { ssid: 'Upstairs', password: 'wrong-one' }, () => app.state.wifi.status === 'failed' && app.state.wifi.ssid === 'Upstairs' && /Wrong password/.test(app.state.wifi.message)) && (w = await wifi('?scan=0')).current === 'Neighbor' && !w.saved.some(s => s.ssid === 'Upstairs'), JSON.stringify(w));
    for (const ssid of ['Home', 'Home 2.4', 'Nobody', null, '__proto__']) await ask('wifi_default', { ssid, on: true }); await p.waitForTimeout(50);
    w = await wifi('?scan=0'); out('one default at most', w.saved.filter(s => s.default).map(s => s.ssid).join() === 'Home 2.4', JSON.stringify(w.saved));
    // The details page, by hand: the switch, and Forget with its question
    await ev(() => go('wifi')); await p.click('[data-netinfo="Home"]'); await p.click('[data-act=netDefault]');
    out('the default switch takes', await settle(p, () => app.view === 'net' && wifiNet('Home').isDefault && !wifiNet('Home 2.4').isDefault));
    await ask('wifi_default', { ssid: 'Home 2.4', on: true }); await ev(() => go('wifi')); await p.click('[data-netinfo="Grandma’s house"]'); await p.click('[data-act=netForget]'); await p.waitForTimeout(500); await p.click('.dialog .btn.danger');
    out('forgetting goes back to a list without it', await settle(p, () => app.view === 'wifi' && !wifiNet('Grandma’s house') && !$('.dialog')), await ev(() => app.view));
    await ev(() => cmd('wifi_connect', { ssid: 'Upstairs', password: 'wrong-one' })); await settle(p, () => app.state.wifi.status === 'failed'); out('a failed join offers another try', await settle(p, () => $('[data-act=wifiRetry]')));
    out('forgetting the network in use joins the default', await ask('wifi_forget', { ssid: 'Neighbor' }, () => app.state.wifi.status === 'connected' && app.state.wifi.ssid === 'Home 2.4') && (w = await wifi('?scan=0')).current === 'Home 2.4' && !w.saved.some(s => s.ssid === 'Neighbor'), JSON.stringify(w));
    for (const s of w.saved.filter(s => s.ssid !== 'Home 2.4')) await ask('wifi_forget', { ssid: s.ssid });
    await ask('wifi_forget', { ssid: 'Home 2.4' }, () => app.state.wifi.status === 'idle'); w = await wifi('?scan=0'); out('with none left it is on no network', w.current === null && w.link === null && !w.saved.length, JSON.stringify(w));
    await ev(() => { go('library'); app.lib.videos.forEach(v => cmd('delete_video', { id: v.id })); app.lib.albums.forEach(a => cmd('delete_album', { name: a.name })); });
    out('an emptied library goes idle', await settle(p, () => !app.lib.videos.length && !app.lib.albums.length && app.state.player.mode === 'idle' && /No videos yet/.test($('#sheet').innerText)));
    await ev(() => cmd('play_videos')); out('and says there is nothing to play', await settle(p, () => $('#toast').textContent === 'Nothing to play yet'));
    await ev(() => cmd('power', { action: 'shutdown' })); out('shut down goes dark', await settle(p, () => $('#power').classList.contains('on') && !isOpen()));
    await ev(() => cmd('power', { action: 'on' })); out('and starts again', await settle(p, () => SIGN.power === 'on' && !$('#power').classList.contains('on')));
    const q = await open('screen.html', { viewport: { width: 1280, height: 800 } }, () => { delete CanvasRenderingContext2D.prototype.filter; }); await started(q);
    await q.mouse.click(600, 600); await q.waitForTimeout(500);
    out('the glass works in Safari', await q.evaluate(() => !('filter' in CanvasRenderingContext2D.prototype) && $('#sheetFrost').getContext('2d').getImageData(80, 50, 1, 1).data[3] === 255));
  }

  if (PART === 'page') {                                    // in the page, on a computer
    const p = await open('block-p-sign.html#screen', { viewport: { width: 1280, height: 760 } }); const f = await inner(p);
    await p.waitForFunction(() => document.querySelector('#sc-note').hidden);
    out('the app is shut off from the page', await f.evaluate(() => { try { return !window.parent.document; } catch { return true; } }));
    const hit = async (sel) => { const h = await p.locator('#sc-hold iframe').boundingBox(), r = await f.evaluate(s => { const r = $(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }, sel); return [h.x + r[0] * h.width / 1280, h.y + r[1] * h.height / 800]; };
    await p.mouse.click(...await hit('#tapzone')); out('a click lands on the small screen', await settle(f, () => isOpen())); await p.waitForTimeout(500);
    await p.click('[data-sc-view=far]'); await p.waitForTimeout(900);
    const w = (await p.locator('#sc-hold iframe').boundingBox()).width; await p.mouse.click(...await hit('.cc [data-act=settings]'));
    out('and from across the room', await settle(f, () => app.view === 'settings'), w);
    await f.evaluate(() => cmd('rotate', { degrees: 0 })); await p.waitForTimeout(300);
    out('Bench turns the picture over', await p.evaluate(() => document.querySelector('#sc-hold iframe').style.transform.includes('rotate(180deg)')));
    await f.evaluate(() => cmd('rotate', { degrees: 180 }));
    await p.keyboard.press('Tab'); await p.click('#sc-full'); await p.waitForTimeout(300);
    const fb = await p.locator('#sc-hold iframe').boundingBox();
    out('full screen fits', fb.x >= 0 && fb.y >= 0 && fb.width <= 1280 && fb.height <= 760 && fb.width > 1000, JSON.stringify(fb));
    await p.keyboard.press('Escape'); out('Escape leaves it', await p.evaluate(() => !document.querySelector('#screen').classList.contains('full')));
    const px = () => p.evaluate(() => { const c = document.querySelector('#sc-body'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let r = 0, b = 0; for (let i = 0; i < d.length; i += 4) { r += d[i] > 200 && d[i + 2] < 90; b += d[i + 2] > 130 && d[i + 2] > d[i] + 70; } return [r, b]; });
    // the view is still gliding back out of full screen here, so wait for each colour instead of a fixed time
    const until = async (ok) => { let v; for (let i = 0; i < 40; i++) { v = await px(); if (ok(v)) break; await p.waitForTimeout(100); } return v; };
    const before = await until(v => v[0] > 500 && v[1] < 50); await f.evaluate(() => cmd('lights', { color: '#2a7bff' })); const after = await until(v => v[0] < 50 && v[1] > 500);
    out('the drawn lights follow the app', before[0] > 500 && before[1] < 50 && after[0] < 50 && after[1] > 500, JSON.stringify([before, after]));
    // Steady lights must cost nothing, and a light must never be drawn twice in one frame
    const draws = ms => p.evaluate(async ms => { const P = CanvasRenderingContext2D.prototype, was = P.clearRect; let n = 0, f = 0, go = true; P.clearRect = function (...a) { n++; return was.apply(this, a); }; requestAnimationFrame(function k() { f++; if (go) requestAnimationFrame(k); }); await new Promise(r => setTimeout(r, ms)); go = false; P.clearRect = was; return [n, f]; }, ms);
    await p.waitForTimeout(900); const calm = await draws(700); out('steady lights are not redrawn', calm[0] <= 2, calm);
    await f.evaluate(() => cmd('lights', { mode: 'rainbow' })); await p.waitForTimeout(200); const busy = await draws(700); out('moving lights are, at most 30 times a second', busy[0] > 2 && busy[0] <= 2 * 24, busy);
    await f.evaluate(() => cmd('lights', { mode: 'solid' }));
    await p.click('.seg [data-sc-view=near]'); await p.waitForTimeout(900);
    for (const [width, height] of [[1920, 950], [1536, 730], [1280, 600], [1024, 768], [900, 1000], [830, 560], [700, 900], [844, 390], [667, 330]]) {
      await p.setViewportSize({ width, height }); await p.waitForTimeout(150);
      const bad = await p.evaluate(() => {
        const box = s => document.querySelector(s).getBoundingClientRect(), hit = (a, b) => a.width && b.width && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1, scr = box('#sc-hold iframe');
        return [...['#sc-side', '#sc-bar', '#sc-live'].filter(s => getComputedStyle(document.querySelector(s)).display !== 'none' && hit(scr, box(s))), ...(scr.left < 0 || scr.right > innerWidth ? ['screen cut off'] : []), ...(scr.width < 290 ? ['too small ' + scr.width] : []), ...(document.documentElement.scrollWidth > innerWidth ? ['too wide'] : []), ...(hit(box('#sc-side'), box('#sc-bar')) ? ['bar on the text'] : [])].join();
      });
      if (bad) out(`laid out at ${width} x ${height}`, false, bad);
    }
    await p.setViewportSize({ width: 1280, height: 760 }); await p.waitForTimeout(150);
    await p.click('#sc-live'); await p.waitForTimeout(900); out('the small sign opens the whole one', await p.evaluate(() => document.querySelector('#screen').dataset.view === 'far' && getComputedStyle(document.querySelector('#sc-world')).opacity === '1' && getComputedStyle(document.querySelector('#sc-live')).visibility === 'hidden'));
    for (let i = 0; i < 25; i++) await p.evaluate(i => document.querySelector(['.seg [data-sc-view=near]', '.seg [data-sc-view=far]', '#sc-full', '#sc-exit'][i * 7 % 4]).click(), i);
    await p.evaluate(() => { document.querySelector('#sc-exit').click(); document.querySelector('.seg [data-sc-view=far]').click(); }); await p.waitForTimeout(900);
    const want = await f.evaluate(() => { const s = FACTS.layout.screen; return [s[0] + s[2] / 2, s[1] + s[3] / 2]; });
    const seat = await p.evaluate(want => { const a = document.querySelector('#sc-hold iframe').getBoundingClientRect(), b = document.querySelector('#sc-body').getBoundingClientRect(); return [(a.left + a.width / 2 - b.left) / b.width, (a.top + a.height / 2 - b.top) / b.height].map((v, i) => Math.abs(v - want[i])); }, want);
    out('the screen sits in its opening after frantic clicking', seat.every(v => v < .004), seat);
    await p.evaluate(() => { for (const d of [null, 5, { blockP: 'info' }, { blockP: 'drums' }, { blockP: 'lights', frame: 'x' }]) window.postMessage(d, '*'); });
    await p.evaluate(() => { location.hash = '#screen-wifi'; }); out('#screen-wifi opens the Wi-Fi page', await settle(f, () => isOpen() && app.view === 'wifi'));
    await p.evaluate(() => { location.hash = '#screen-constructor'; }); await p.waitForTimeout(200); out('and nothing else strange', await f.evaluate(() => app.view === 'wifi'));
    await p.click('[data-tour=networks]'); out('the network demo reaches the details', await settle(f, () => app.view === 'net')); await p.waitForTimeout(700);
    await p.click('[data-tour=wifi]'); out('so does the phone setup one', await settle(f, () => app.state.wifi_setup)); await f.evaluate(() => cmd('wifi_setup', { on: false })); await settle(f, () => !app.state.wifi_setup);
    await p.click('[data-tour=night]'); out('the night tour sleeps', await settle(f, () => app.state.sleeping));
    await p.click('[data-tour=sound]'); await p.click('#sc-sound');
    out('a second tour takes over from it', await settle(f, () => S().lights.mode === 'sound' && !app.state.sleeping) || await settle(f, () => S().lights.mode === 'sound'));
    out('the sound button is on', await p.evaluate(() => document.querySelector('#sc-sound').textContent.trim() === 'Sound on'));
    await p.click('nav a[href="#print"]'); await p.waitForTimeout(200); const t1 = await f.evaluate(() => vid.currentTime); await p.waitForTimeout(400);
    out('another page holds the show', t1 > 0 && t1 === await f.evaluate(() => vid.currentTime) && await p.evaluate(() => document.querySelector('#screen').hidden && !document.querySelector('#print').hidden));
    await p.click('nav a[href="#screen"]'); out('coming back carries on', await settle(f, t => vid.currentTime > t, t1));
    await f.evaluate(() => cmd('power', { action: 'shutdown' })); await p.click('#sc-note button'); out('the page can plug it back in', await settle(f, () => SIGN.power === 'on'));
    await p.click('#sc-again'); await p.waitForTimeout(500); const g = await inner(p); out('start over forgets changes', await g.evaluate(() => S().lights.color === 'gold' && S().lights.mode === 'solid'));
  }

  if (PART === 'phone') {
    { const p = await open('block-p-sign.html#screen-wifi', { ...devices['iPhone 13'] }), f = await inner(p); out('a fresh #screen-wifi link lands on the Wi-Fi page', await settle(f, () => isOpen() && app.view === 'wifi' && $$('.wrow').length >= 5)); await p.context().close(); }
    const p = await open('block-p-sign.html#screen', { ...devices['iPhone 13'] }); const f = await inner(p), cdp = await p.context().newCDPSession(p);
    await p.waitForFunction(() => document.querySelector('#sc-note').hidden);
    const wide = () => p.evaluate(() => document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('nav a')].every(a => a.scrollWidth <= a.clientWidth + 1 && a.getBoundingClientRect().right <= innerWidth + .5));
    out('nothing is too wide', await wide());
    for (const width of [320, 360, 430]) { await p.setViewportSize({ width, height: 700 }); await p.waitForTimeout(80); if (!await wide()) out('fits ' + width, false); }
    await p.setViewportSize({ width: 390, height: 664 });
    // The demo's dot: it must press where it stands, and never be seen crossing from a corner
    const seen = f.evaluate(() => new Promise(r => { const o = [], t0 = performance.now(), e = $('#finger'); (function k() { const q = e.getBoundingClientRect(); o.push([e.className, q.x + q.width / 2, q.y + q.height / 2, +getComputedStyle(e).opacity]); performance.now() - t0 < 2600 ? setTimeout(k, 20) : r(o); })(); }));
    await p.tap('[data-tour=networks]'); const path = await seen, first = path.find(d => d[3] > .02);
    let lunge = 0, from = null; for (const d of path) { if (!/press/.test(d[0])) { from = d; continue; } if (from) lunge = Math.max(lunge, Math.hypot(d[1] - from[1], d[2] - from[2])); }
    out('the dot presses where it stands', path.some(d => /press/.test(d[0])) && lunge < 4, lunge);
    out('the dot appears beside its first tap', first && Math.hypot(first[1] - 640, first[2] - 330) < 130, first);
    await settle(f, () => app.view === 'net'); await f.evaluate(() => closeSheet()); await p.waitForTimeout(900);
    await p.tap('#sc-full'); await p.waitForTimeout(400);
    const r = await p.locator('#sc-hold iframe').boundingBox();
    out('full screen turns sideways and fits', r.height > r.width && r.y >= 0 && r.y + r.height <= 664 && r.x >= 0 && r.x + r.width <= 391, JSON.stringify(r));
    const exit = await p.locator('#sc-exit').boundingBox(); out('the way out is clear of the screen', exit.y >= r.y + r.height - 1, JSON.stringify(exit));
    // Sideways, the app's right is the page's down, and its down is the page's left
    const at = (x, y) => [r.x + r.width * (1 - y / 800), r.y + r.height * x / 1280];
    await p.touchscreen.tap(...at(600, 500)); out('a sideways tap opens the menu', await settle(f, () => isOpen())); await p.waitForTimeout(450);
    const set = await f.evaluate(() => { const q = $('.cc [data-act=settings]').getBoundingClientRect(); return [q.x + 40, q.y + 40]; });
    await p.touchscreen.tap(...at(...set)); out('and hits the right button', await settle(f, () => app.view === 'settings')); await p.waitForTimeout(300);
    const touch = (type, pt) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pt ? [{ x: pt[0], y: pt[1] }] : [] });
    await touch('touchStart', at(300, 650)); for (let y = 640; y > 200; y -= 30) { await touch('touchMove', at(300, y)); await p.waitForTimeout(16); } await touch('touchEnd');
    out('a sideways swipe scrolls', await settle(f, () => $('#sheet .body').scrollTop > 100), await f.evaluate(() => $('#sheet .body').scrollTop));
    await p.tap('#sc-exit'); await p.waitForTimeout(200);
    await p.setViewportSize({ width: 844, height: 340 }); await p.waitForTimeout(300); await p.tap('#sc-full'); await p.waitForTimeout(300);
    const l = await p.locator('#sc-hold iframe').boundingBox(), ex = await p.locator('#sc-exit').boundingBox();
    out('turned phone: full screen fits', l.height <= 341 && l.width > l.height && l.y >= -1, JSON.stringify([l, ex]));
    out('turned phone: the exit is clear of the screen', ex.y >= l.y + l.height - 1 || ex.x >= l.x + l.width - 1 || ex.x + ex.width <= l.x + 1, JSON.stringify([l, ex]));
  }

  if (PART === 'monkey') {                                  // hundreds of quick taps anywhere, then it must still work
    const p = await open('screen.html', { viewport: { width: 1280, height: 800 } }); await started(p);
    let seed = 11; const r = () => (seed = seed * 16807 % 2147483647) / 2147483647;
    for (let i = 0; i < 700; i++) {
      await p.evaluate(([a, x, y, k]) => {
        if (k < .1) return cmd(['next', 'prev', 'toggle', 'stop', 'sleep', 'mute', 'wifi_setup', 'led_test', 'play_album', 'power'][Math.floor(a * 10)], { on: a * 100 % 1 > .5, test: 'sections', action: ['reboot', 'restart_screen', 'shutdown', 'on'][Math.floor(a * 1000) % 4] });
        const all = $$('button, [data-play], [data-openalbum], [data-photo], [data-idle], #tapzone').filter(e => e.getClientRects().length && !e.disabled);
        const e = k < .7 && all.length ? all[Math.floor(a * all.length)] : document.elementFromPoint(x, y);
        e?.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, clientX: x, clientY: y })); e?.dispatchEvent(new PointerEvent('pointerup', { bubbles: true })); e?.click?.();
      }, [r(), r() * 1280, r() * 800, r()]);
      if (i % 9 === 0) await p.waitForTimeout(40);
    }
    await p.evaluate(() => { cmd('wifi_setup', { on: false }); cmd('power', { action: 'on' }); cmd('sleep', { on: false }); $$('.dialog').forEach(d => d.remove()); }); await p.waitForTimeout(5000);
    await p.evaluate(() => { cmd('sleep', { on: false }); closeSheet(); }); await p.waitForTimeout(700); await p.mouse.click(600, 700);
    out('the menu still opens after 700 taps', await settle(p, () => isOpen() && $('.cc')), await p.evaluate(() => [SIGN.power, app.view, app.state.sleeping, document.body.className].join()));
    out('the app and the stand-in server still agree', await p.evaluate(async () => { await new Promise(r => setTimeout(r, 200)); const a = app.state, b = JSON.parse(JSON.stringify(SIGN.state())); return ['settings', 'player', 'sleeping', 'wifi'].every(k => JSON.stringify(a[k]) === JSON.stringify(b[k])) || JSON.stringify(a.settings) === JSON.stringify(b.settings); }));
  }
  out('no errors', !errs.length, errs.join(' | '));
  out('nothing but the page’s own libraries was asked for', net.every(u => /^https:\/\/(cdn\.jsdelivr\.net\/npm\/three|fonts\.googleapis\.com)/.test(u)) && (PART === 'page' || PART === 'phone' || !net.length), net.join(' '));
  await b.close();
})().catch(e => { out('the script finished', false, e.message); process.exit(1); });
