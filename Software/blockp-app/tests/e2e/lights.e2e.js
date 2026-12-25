// End-to-end check of the lights that follow the video: the sign's own screen plays a clip that turns
// from red to blue and back every second, with a beep on each red second, while a phone picks the
// effects and watches the preview. The two must stay together through a pause, a jump and a new video.
// Run by tests/test_ui_e2e.py; prints one JSON line per check. Needs Node with Playwright and Chromium.
const { chromium } = require('playwright');
const BASE = process.argv[2];
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok: !!ok, info: String(info).slice(0, 400) }));

(async () => {
  const b = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const sign = await b.newPage({ viewport: { width: 1280, height: 800 }, hasTouch: true });
  const phone = await (await b.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })).newPage();
  const errs = [];
  for (const p of [sign, phone]) { p.setDefaultTimeout(5000); p.on('pageerror', e => errs.push(e.message)); }
  await sign.goto(BASE + '/?screen=1');
  await phone.goto(BASE + '/');
  for (const p of [sign, phone]) await p.waitForFunction(() => app.state && app.lib.videos.length && app.layout);
  const wait = ms => phone.waitForTimeout(ms);
  const cmd = (t, x = {}) => phone.evaluate(([t, x]) => cmd(t, x), [t, x]);
  const note = () => phone.evaluate(() => $('#ltNote').offsetHeight ? $('#ltNote').textContent : '');

  await phone.evaluate(() => go('lights'));
  await cmd('lights', { speed: 3, brightness: 100, color: 'gold' });
  out('no note for the other effects', await note() === '');
  await phone.tap('[data-mode="screen"]'); await wait(400);
  out('Match screen can be picked and says what it does', (await note()).includes('edge of the picture') &&
    await phone.evaluate(() => $('[data-mode="screen"]').classList.contains('on')), await note());
  await wait(200);
  out('the preview keeps its shape when the page grows', await phone.evaluate(() => { const c = $('#ltBig');
    return Math.abs(c.width / c.height - c.clientWidth / c.clientHeight) < 0.01 && c._bg.height === c.height; }));
  out('it fits the phone', await phone.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await phone.waitForFunction(() => app.state.light_maps.screen === app.lib.videos.length, null, { timeout: 40000 }).catch(() => {});
  const maps = await phone.evaluate(() => app.state.light_maps);
  out('every video gets ready by itself', maps.screen === maps.videos && maps.sound === maps.videos, JSON.stringify(maps));
  out('the note stops counting then', !/Ready for/.test(await note()), await note());

  // Both pages note what they show against the same clock, 100 times a second
  const watch = async (ms, look) => {
    await phone.evaluate(src => { const f = eval(src); window.log = []; window.tick = setInterval(() => log.push([Date.now(), f()]), 10); }, look);
    await sign.evaluate(() => { window.log = []; window.tick = setInterval(() => log.push([Date.now(), vid.paused ? -1 : vid.currentTime]), 10); });
    await wait(ms);
    const [l, v] = await Promise.all([phone, sign].map(p => p.evaluate(() => { clearInterval(tick); return log; })));
    return { l, v };
  };
  // How far (in seconds of video) each change in the lights is from the nearest change it should follow
  const offsets = ({ l, v }, period) => {
    const at = t => { const i = v.findIndex(x => x[0] >= t); return i > 0 && v[i][1] >= 0 ? v[i][1] : null; };
    const r = [];
    for (let i = 1; i < l.length; i++) if (l[i][1] !== l[i - 1][1]) {
      const t = at(l[i][0]);
      if (t !== null) r.push(t - Math.round(t / period) * period);
    }
    return r;
  };
  const mid = a => [...a].sort((x, y) => x - y)[a.length >> 1];
  const show = a => a.map(x => x.toFixed(2)).join(' ');
  const RED = '() => app.frame ? app.frame[0] > app.frame[2] : null';
  const id = await phone.evaluate(() => app.lib.videos[0].id);
  await cmd('play_video', { id }); await wait(1500);
  out('the sign plays it', await sign.evaluate(() => vid.currentTime > 0.2 && !vid.paused));
  let o = offsets(await watch(5000, RED), 1);
  out('colors change with the picture', o.length >= 4 && o.length <= 6 && Math.abs(mid(o)) < 0.12, show(o));
  await cmd('seek', { t: 10.5 }); await wait(500);
  o = offsets(await watch(3000, RED), 1);
  out('and still do after a jump', o.length >= 2 && o.length <= 4 && Math.abs(mid(o)) < 0.12, show(o));
  await cmd('pause'); await wait(600);
  let w = await watch(1500, RED);
  out('a paused picture keeps its colors', new Set(w.l.map(x => x[1])).size === 1 && await phone.evaluate(() => Math.max(...app.frame) > 100));
  await cmd('resume'); await wait(500);

  await phone.tap('[data-mode="sound"]');
  await wait(900);
  await cmd('seek', { t: 0 }); await wait(700);
  const LOUD = '() => { const i = app.layout.positions.findIndex(p => p[1] > .97 && p[0] > .15 && p[0] < .22); return app.frame ? app.frame[i * 3] > 140 : null; }';
  w = await watch(6000, LOUD);
  const ups = []; let was = null;
  for (const [t, loud] of w.l) { if (loud && was === false) ups.push(t); was = loud; }
  const video = t => { const i = w.v.findIndex(x => x[0] >= t); return i < 0 ? NaN : w.v[i][1]; };
  o = ups.map(t => { const s = video(t); return s - Math.round(s / 2) * 2; });
  out('lights jump on each beep', o.length >= 2 && o.length <= 4 && Math.abs(mid(o)) < 0.12, show(o));

  await cmd('next'); await wait(1800);
  out('the next video is followed too', await phone.evaluate(() => new Promise(r => { const seen = new Set();
    const t = setInterval(() => seen.add(app.frame[0]), 20); setTimeout(() => { clearInterval(t); r(seen.size > 8); }, 2500); })));
  await cmd('stop'); await wait(1500);
  out('and nothing playing rests in the chosen color', await phone.evaluate(() => app.frame[0] > 40 && app.frame[0] < 130 && app.frame[2] === 0),
    await phone.evaluate(() => [...app.frame.slice(0, 3)].join()));
  await phone.tap('[data-act="presetSave"]'); await wait(300);
  if (await phone.$('.dialog input')) { await phone.fill('.dialog input', 'Show time'); await phone.click('.dialog [data-a="1"]'); }
  await wait(500);
  await phone.tap('[data-mode="solid"]'); await wait(300);
  await phone.click('[data-act="presetApply"]'); await wait(300);
  out('a preset remembers it', await phone.evaluate(() => S().lights.mode === 'sound'));
  out('no page errors', !errs.length, errs.join(' | '));
  await b.close();
})().catch(e => { out('script', false, e.message); process.exit(1); });
