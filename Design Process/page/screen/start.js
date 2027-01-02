'use strict';
// Joins the sign's app to the page around it. The page draws the sign's body and lights, makes the drum
// sounds, and asks for tours; this file sends it what it needs. Loaded last, so it can use the app's names.
(() => {
  const page = window.parent, tell = (type, data = {}, move = []) => { if (page !== window) page.postMessage({ blockP: type, ...data }, '*', move); };

  // Safari can't blur while drawing, so there the frosted glass is made by shrinking the picture and darkening it
  if (!('filter' in CanvasRenderingContext2D.prototype)) {
    const tiny = document.createElement('canvas'); tiny.width = 32; tiny.height = 20;
    window.frost = () => {
      const photo = photos.find(p => p.classList.contains('show'));
      const src = vid.classList.contains('show') ? vid : photo?._img || (idleVid.classList.contains('show') ? idleVid : idleImg.classList.contains('show') ? idleImg : null);
      const t = tiny.getContext('2d');
      if (src) try { t.drawImage(src, 0, 0, 32, 20); } catch { return; } else { t.fillStyle = '#000'; t.fillRect(0, 0, 32, 20); }   // black: the idle screen is off
      for (const [id, dim] of [['frost', .2], ['sheetFrost', .42]]) {
        const c = $('#' + id), g = c.getContext('2d');
        g.imageSmoothingQuality = 'high'; g.drawImage(tiny, -4, -4, c.width + 8, c.height + 8);
        g.fillStyle = `rgba(0,0,0,${dim})`; g.fillRect(0, 0, c.width, c.height);
      }
    };
  }

  // ---------- power ----------
  const cover = document.createElement('div');
  cover.id = 'power'; cover.innerHTML = neonP(); document.body.append(cover);

  // ---------- what the page is told ----------
  let told = '';
  SIGN.onchange = () => {
    const s = SIGN.state(), p = SIGN.power;
    cover.className = p === 'on' ? '' : p === 'starting' ? 'on boot' : 'on';
    if (p !== 'on') { closeSheet(); $$('.dialog').forEach(d => d.remove()); }
    const info = { power: p, sleeping: s.sleeping, brightness: s.settings.display.brightness, volume: s.settings.audio.muted ? 0 : s.settings.audio.volume,
      rotation: s.settings.screen.rotation, playing: SIGN.item()?.kind === 'video' };
    if (JSON.stringify(info) !== told) { told = JSON.stringify(info); tell('info', { info }); }
  };
  let frames = 0, sent = '', sentGrid = null;
  const night = new Uint8Array(FACTS.lights.cols * FACTS.lights.rows * 3);
  SIGN.onframe = f => {                                      // only what changed: steady lights cost nothing
    const grid = frames++ % 6 ? sentGrid : SIGN.power === 'on' && !SIGN.state().sleeping && (SIGN.item() || SIGN.state().settings.playback.idle_on) ? SIGN.picture()?.grid || sentGrid : night, now = f.join();
    if (now === sent && grid === sentGrid) return;
    tell('lights', { frame: now === sent ? null : f, grid: grid === sentGrid ? null : grid });
    sent = now; sentGrid = grid;
  };
  // Drum hits, a quarter of a second ahead so they land on time
  let list = [], next = 0, upTo = -1;
  setInterval(() => {
    if (!vid.show || vid.paused || vid.held || SIGN.item()?.kind !== 'video') { upTo = -1; return; }
    const at = vid.currentTime;
    if (list.show !== vid.show || upTo < 0 || Math.abs(at + .25 - upTo) > .4) {
      if (list.show !== vid.show) { list = SHOWS.drums(vid.show).sort((a, b) => a[0] - b[0]); list.show = vid.show; }
      next = list.findIndex(n => n[0] >= at); if (next < 0) next = list.length;
    }
    upTo = at + .25;
    const hits = [];
    while (next < list.length && list[next][0] < upTo) { const [t, drum, hard] = list[next++]; hits.push([Math.max(0, t - at), drum, hard]); }
    if (hits.length) tell('drums', { hits });
  }, 80);

  // ---------- tours: a finger that taps through the real app ----------
  const finger = document.createElement('div');
  finger.id = 'finger'; document.body.append(finger);
  const wait = ms => new Promise(r => setTimeout(r, ms));
  let tour = 0;
  const shown = el => el && el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
  async function tap(run, sel) {
    let el;
    for (let i = 0; i < 40 && !shown(el = $(sel)); i++) { await wait(100); if (run !== tour) throw 0; }
    if (!shown(el)) throw new Error('not there: ' + sel);
    if (el.id !== 'tapzone') el.scrollIntoView({ block: 'nearest' });
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = el.id === 'tapzone' ? 330 : r.top + Math.min(r.height / 2, 90);
    if (!finger.classList.contains('on')) {                 // it appears beside the first thing it taps, not from a corner
      finger.style.transition = 'none'; finger.style.translate = `${x + 70}px ${y + 90}px`; finger.offsetWidth; finger.style.transition = '';
    }
    finger.style.translate = `${x}px ${y}px`; finger.classList.add('on');
    await wait(520); if (run !== tour) throw 0;
    if (!el.isConnected) el = $(sel);                        // the page was drawn again meanwhile
    if (!el) throw new Error('gone: ' + sel);
    finger.classList.add('press');
    const at = { bubbles: true, clientX: x, clientY: y, pointerId: 99, isPrimary: true };
    el.dispatchEvent(new PointerEvent('pointerdown', at));
    await wait(110);
    el.dispatchEvent(new PointerEvent('pointerup', at)); finger.classList.remove('press');
    if (run !== tour) throw 0;
    el.click();
    await wait(520); if (run !== tour) throw 0;
  }
  const act = a => `[data-act="${a}"]`, OPEN = '#tapzone', show = ['.cc ' + act('videos'), '[data-play]'];
  const follow = mode => async t => {
    if (SIGN.item()?.kind !== 'video') { await t(OPEN, ...show); await wait(1800); }
    await t(OPEN, '.cc .lt', `[data-mode="${mode}"]`); await wait(1500); await t(act('close'));
  };
  const TOURS = {
    menu: t => t(OPEN),
    show: t => t(OPEN, ...show),
    sound: follow('sound'), screen: follow('screen'),
    photos: t => t(OPEN, '.cc ' + act('photos'), act('shufflePhotos')),
    idle: async t => { const now = S().playback.idle_screen; await t(OPEN, '.cc ' + act('settings'), act('idleScreens'), `[data-idle]:not([data-idle="${now}"])`); await wait(700);
      if (currentItem()) await t(act('back'), act('back'), '.cc ' + act('idle')); else await t(act('close')); },
    night: async t => { await t(OPEN, '.cc ' + act('sleep')); await wait(2600); await t('#sleepCover'); },
    networks: t => t(OPEN, '.cc ' + act('settings'), act('wifi'), '[data-netinfo]'),
    wifi: t => t(OPEN, '.cc ' + act('settings'), act('wifi'), act('wifiPhone')),
  };
  function endTour() { tour++; finger.classList.remove('on', 'press'); tell('tour', { name: null }); }
  async function startTour(name) {
    if (!app.state || !Object.hasOwn(TOURS, name)) return;
    const run = ++tour;
    finger.classList.remove('on', 'press'); tell('tour', { name });
    try {
      if (SIGN.power === 'off') SIGN.command({ type: 'power', action: 'on' });
      for (let i = 0; i < 80 && SIGN.power !== 'on'; i++) await wait(100);
      if (app.state.wifi_setup) cmd('wifi_setup', { on: false });
      if (app.state.sleeping) { cmd('sleep', { on: false }); await wait(1200); }
      for (let i = 0; i < 20 && app.state.wifi_setup; i++) await wait(100);
      $$('.dialog').forEach(d => d.remove()); app.libEdit = app.presetEdit = false;
      if (isOpen()) { closeSheet(); await wait(450); }
      if (run !== tour) return;
      await TOURS[name](async (...sels) => { for (const s of sels) await tap(run, s); });
    } catch (e) { if (e) console.warn(e.message); }
    if (run === tour) endTour();
  }
  // A real touch takes over from a tour
  addEventListener('pointerdown', e => { if (e.isTrusted && finger.classList.contains('on')) endTour(); }, true);

  addEventListener('message', e => {
    if (e.source !== page || page === window || !e.data) return;
    const m = e.data;
    if (typeof m.show === 'boolean') {
      SIGN.hold(!m.show);
      if (!m.show) { idleVid.pause(); pauseSlide(); } else if (app.state) applyPlayback();
    }
    if (typeof m.tour === 'string') startTour(m.tour);
    if (['library', 'lights', 'settings', 'wifi', 'schedule', 'idle'].includes(m.open) && app.state && SIGN.power === 'on') {
      endTour();
      const asleep = app.state.sleeping;
      if (asleep) cmd('sleep', { on: false });
      setTimeout(() => isOpen() ? go(m.open) : openSheet(m.open), asleep ? 600 : 0);
    }
    if (m.plugIn) SIGN.command({ type: 'power', action: 'on' });
  });
  tell('hello', { layout: FACTS.layout, cols: FACTS.lights.cols, rows: FACTS.lights.rows });
  const first = setInterval(() => { if (app.state) { clearInterval(first); told = ''; SIGN.onchange(); tell('ready'); } }, 50);
})();
