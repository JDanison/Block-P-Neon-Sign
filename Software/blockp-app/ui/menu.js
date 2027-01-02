'use strict';
// Block P sign app, part 3 of 7: The drop-down menu (open, close, swipe) and the page renderer with its kept pages.
// All parts share one scope, loaded in order by index.html (see core.js).

// ---------- the drop-down menu ----------
const isOpen = () => !SCREEN || document.body.classList.contains('open');
let autoTimer;
// Opening is split across the tap: on finger-down the menu is built and its frost snapshot drawn
// while it's still hidden, so on finger-up the only work left is the slide itself. (Building it on
// finger-up held the slide back ~25 ms and drew the snapshot during the first frames.)
let prepared = null;
function prepareSheet(view = 'home') {
  if (!SCREEN || app.state?.sleeping || document.body.classList.contains('open')) return;
  frost();
  go(view);
  freezeMini();
  prepared = view;
}
// While the menu slides, the Lights tile shows a still picture of its preview instead of the live
// canvas: a canvas inside the moving sheet cost a frame of the slide on the Pi, an image costs none.
// The canvas comes back once the sheet has landed.
function freezeMini() {
  const c = $('#ltMini');
  if (!c || !c.clientWidth) return;
  const img = new Image();
  img.className = 'ledsStill';
  img.style.cssText = `width:${c.clientWidth}px;height:${c.clientHeight}px;flex:none`;
  img.src = c.toDataURL();
  c.after(img);
  c.style.display = 'none';
}
function thawMini() {
  $$('.ledsStill').forEach(i => i.remove());
  const c = $('#ltMini');
  if (c && c.style.display) { c.style.display = ''; drawLights(c); }
}
function openSheet(view = 'home') {
  if (app.state?.sleeping || document.body.classList.contains('open')) return;
  if (prepared === view && app.view === view) {
    bumpAuto();
    slideOpen();                                // built and painted on finger-down: slide at once
  } else {
    frost();
    go(view);                                   // build the page while it's still hidden...
    requestAnimationFrame(slideOpen);           // ...then slide it down, so nothing rebuilds mid-animation
  }
  prepared = null;
}
function slideOpen() {
  document.body.classList.add('open');
  clearInterval(frostTimer);
  frostTimer = setInterval(frost, 4000);
  // Live LED frames start once the slide has landed: redrawing the tile's preview mid-slide cost
  // 2-3 of its 18 frames on the Pi. Until then the tile shows the last frame, drawn when it was built.
  setTimeout(() => { thawMini(); syncLightWatch(); }, 340);
  setTimeout(loadSystem, 400);                  // refresh Wi-Fi/temperature after the slide finishes
}
// Frozen frost (see app.css): what's showing, drawn into tiny 160x100 canvases with the blur and
// tint baked into the pixels. #frost fills the screen behind full pages; #sheetFrost is the
// drop-down's own glass and moves with it. Refreshed every 4 s while the menu is open.
// The blur is baked in rather than a CSS filter because the Pi's compositor re-applies a CSS filter
// every frame it draws: with a video playing, half the frames of a Settings scroll were slow and the
// video dropped 21 frames; baked in, 3% and none (measured). 1.5 px here is 12 px on screen (8x).
const FROST = { frost: 'blur(1.5px) saturate(130%) brightness(.8)', sheetFrost: 'blur(1.5px) saturate(170%) brightness(.58)' };
let frostTimer;
function frost() {
  if (!SCREEN) return;
  const photo = photos.find(p => p.classList.contains('show'));
  const src = vid.classList.contains('show') ? vid : photo?._img ? photo._img
    : idleVid.classList.contains('show') ? idleVid : idleImg.classList.contains('show') ? idleImg : null;
  for (const [id, filter] of Object.entries(FROST)) {
    const c = $('#' + id), ctx = c.getContext('2d');
    if (!src) { ctx.fillStyle = '#000'; ctx.fillRect(0, 0, c.width, c.height); continue; }   // the idle screen is off
    ctx.filter = filter;
    // drawn 4 px past each edge, so the blur doesn't fade the edges to black
    try { ctx.drawImage(src, -4, -4, c.width + 8, c.height + 8); } catch { /* nothing loaded yet */ }
    ctx.filter = 'none';
  }
}
function setFullPage(on) {
  if (!SCREEN) return;
  document.body.classList.toggle('fullpage', on);
}

function closeSheet() {
  if (!SCREEN) return;
  setFullPage(false);
  document.body.classList.remove('open');
  clearInterval(frostTimer);
  clearTimeout(autoTimer);
  prepared = null;
  syncLightWatch();
}
function bumpAuto() {
  clearTimeout(autoTimer);
  const secs = S().screen.auto_close;
  if (SCREEN && secs > 0) autoTimer = setTimeout(closeSheet, secs * 1000 * (app.view === 'home' ? 1 : 3));
}
function go(view) {
  app.view = view;
  setFullPage(view !== 'home');
  if (view === 'settings' || view === 'phone' || view === 'wifi') loadSystem();
  if (view === 'wifi' && !app.wifiLoading) loadWifi(true).then(() => { if (app.view === 'wifi') loadWifi(); });
  render();
  bumpAuto();
  syncLightWatch();
}
// Open on a tap (finger up). Opening on finger-down made the lift count as a tap on the close layer.
$('#tapzone').addEventListener('pointerdown', () => prepareSheet('home'));
$('#tapzone').addEventListener('click', () => openSheet('home'));
$('#scrim').addEventListener('click', closeSheet);
$('#sleepCover').addEventListener('click', () => cmd('sleep', { on: false }));
sheet.addEventListener('pointerdown', bumpAuto);
// swipe up on the sheet's handle (or anywhere near its bottom edge) to close
let swipe = null;
sheet.addEventListener('pointerdown', e => {
  const r = sheet.getBoundingClientRect();
  if (SCREEN && e.clientY > r.bottom - 50) swipe = { y: e.clientY, id: e.pointerId };
});
sheet.addEventListener('pointermove', e => {
  if (!swipe || e.pointerId !== swipe.id) return;
  const dy = Math.min(0, e.clientY - swipe.y);
  sheet.classList.add('dragging');
  sheet.style.transform = `translateY(${dy}px)`;
});
const endSwipe = e => {
  if (!swipe) return;
  const dy = e.clientY - swipe.y;
  swipe = null;
  sheet.classList.remove('dragging');
  sheet.style.transform = '';
  if (dy < -60) closeSheet();
};
sheet.addEventListener('pointerup', endSwipe);
sheet.addEventListener('pointercancel', endSwipe);

async function loadSystem() {
  try { app.sys = await (await fetch('/api/system')).json(); } catch { app.sys = null; }
  if (app.view === 'phone') render(); else update();
}

// ---------- rendering ----------
const TITLES = { library: 'Library', lights: 'Lights', settings: 'Settings', phone: 'Use your phone', add: 'Add',
  wifi: 'Wi-Fi', join: 'Join a network', net: 'Network details', album: 'Album', schedule: 'Schedule', event: 'Event',
  idle: 'Choose a picture' };
// Phones, tablets and computers: a header with the sign's name, a live connection badge and tabs
// (bottom tab bar on phones, top tabs on wider screens). Sub-pages keep a back button.
const TABS = [['home', 'house', 'Home'], ['library', 'film', 'Library'], ['lights', 'lightbulb', 'Lights'], ['settings', 'settings', 'Settings']];
const TAB_OF = { home: 'home', library: 'library', add: 'library', lights: 'lights', settings: 'settings', wifi: 'settings', join: 'settings', net: 'settings', phone: 'settings', album: 'library',
  schedule: 'settings', event: 'settings', idle: 'settings' };
function remoteHeader() {
  const tab = TAB_OF[app.view];
  const top = TABS.some(([v]) => v === app.view);
  return `<header class="rbar"><div class="brand"><img src="/ui/icons/icon-192.png" alt=""><b>Block P</b>
      <span class="conn ${wsReady ? 'ok' : ''}" id="conn">${wsReady ? 'Connected' : 'Reconnecting…'}</span></div>
    <nav class="tabs">${TABS.map(([v, ic, label]) => `<button data-go="${v}" class="${tab === v ? 'on' : ''}">${icon(ic)}<span>${label}</span></button>`).join('')}</nav></header>
    ${top ? (app.view === 'home' ? '' : `<h1 class="rtitle">${TITLES[app.view]}</h1>`)
      : `<div class="head"><button class="round" data-act="back">${icon('chevron-left')}</button><div class="title">${esc(app.view === 'album' ? app.album : TITLES[app.view] || '')}</div></div>`}`;
}
function setConn() {
  const c = $('#conn');
  if (c) { c.classList.toggle('ok', wsReady); c.textContent = wsReady ? 'Connected' : 'Reconnecting…'; }
}

function header() {
  if (!SCREEN) return remoteHeader();
  const close = SCREEN ? `<button class="round" data-act="close">${icon('x')}</button>` : '';
  if (app.view === 'home') {
    const sys = app.sys;
    return `<div class="head"><div><div class="clock js-clock">${clock()}</div></div><div class="sub">${today()}</div>
      <div class="spacer"></div><div class="status" id="status"></div>${close}</div>`;
  }
  return `<div class="head"><button class="round" data-act="back">${icon('chevron-left')}</button>
    <div class="title">${esc(app.view === 'album' ? app.album : TITLES[app.view] || '')}</div><div class="spacer"></div>
    <div class="clock js-clock" style="font-size:20px;color:var(--text-2)">${clock()}</div>${close}</div>`;
}

// On the sign, Home, Lights and Settings are built once and kept: going back to one re-attaches the
// built page and patches its values, instead of rebuilding it. Rebuilding Settings cost ~45 ms of
// script plus ~25 ms of layout per visit on the Pi. Each kept page has a key of whatever its markup
// depends on beyond the values its update function patches; a changed key rebuilds it.
const viewCache = new Map();
// The Lights page's markup depends on these (anything else it shows is patched by updateLights)
const lightsKey = () => `${!!app.layout}|${app.state.lights_connected}|${app.state.led_test?.kind}|${app.presetEdit}|${JSON.stringify(S().presets.map(p => [p.id, p.name]))}`;
const CACHED = SCREEN ? { home: () => '', settings: () => '', lights: lightsKey } : {};
function render() {
  if (!app.state) return;
  const scroll = app.shown === app.view ? $('.body', sheet)?.scrollTop || 0 : 0;   // a new page opens at its top
  if (!SCREEN && app.shown !== app.view) document.body.scrollTop = 0;
  app.shown = app.view;
  const views = { home: homeView, library: libraryView, lights: lightsView, settings: settingsView, phone: phoneView, add: addView,
    wifi: wifiView, net: netView, join: joinView, album: albumView, schedule: scheduleView, event: eventView, idle: idleView };
  sheet.classList.toggle('full', app.view !== 'home' && SCREEN);
  const key = CACHED[app.view]?.();
  let body = key === undefined ? null : viewCache.get(app.view);
  if (body && body._key !== key) body = null;
  if (!body) {
    body = document.createElement('div');
    body.className = 'body';
    body.innerHTML = (views[app.view] || homeView)();
    if (key !== undefined) { body._key = key; viewCache.set(app.view, body); }
  }
  if (app.view === 'lights') app.lightsKey = lightsKey();
  if (app.view === 'schedule') app.schedKey = schedKey();
  if (app.view === 'idle') app.idleKey = idleKeyOf();
  if (app.view === 'wifi' || app.view === 'net') wifiShown = (app.view === 'wifi' ? wifiView : netView)();
  sheetIn.innerHTML = header();
  sheetIn.append(body);
  sheetIn.insertAdjacentHTML('beforeend', '<div class="handle"></div>');
  body.scrollTop = scroll;
  bind();
  update(true);
}

// fromRender: called at the end of render(), so only patch values; never re-render (that would loop)
function update(fromRender = false) {
  if (!app.state || dragging) return;
  if (app.view === 'home') { updateNow(); updateHome(); }
  else if (app.view === 'lights') { if (!fromRender && lightsKey() !== app.lightsKey) render(); else updateLights(); }
  else if (app.view === 'schedule') { if (!fromRender && schedKey() !== app.schedKey) render(); }
  else if (app.view === 'idle') { if (!fromRender && idleKeyOf() !== app.idleKey) render(); else updateIdle(); }
  else if (app.view === 'settings') updateSettings();
  else if (app.view === 'library' || app.view === 'album') { if (!fromRender) updateLibrary(); }
  else if (app.view === 'wifi' || app.view === 'net') { if (!fromRender) wifiChanged(); }
  else if (app.view === 'album') { if (!fromRender) render(); }
}
