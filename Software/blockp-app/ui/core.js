'use strict';
// Block P sign app. The same page runs on the sign's touch screen (/?screen=1: plays media, menu drops
// down on touch) and on phones/PCs (/: remote control). Everything goes through the server, so all
// screens stay in sync.
//
// The app is split by page into plain scripts that share one global scope, loaded in this order by
// index.html: icons.js, core.js, playback.js, menu.js, pages-home.js, pages-lights.js,
// pages-settings.js, controls.js. A later file can use anything an earlier one defines; code that
// runs at load time (not inside a function) may only use names from its own or earlier files.

const SCREEN = new URLSearchParams(location.search).has('screen');
document.body.classList.add(SCREEN ? 'screen' : 'remote');
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const sheet = $('#sheet'), sheetIn = $('#sheetIn');   // the menu; its pages render into sheetIn

const app = {
  state: null, lib: { videos: [], albums: [] }, sys: null, layout: null, frame: null,
  view: 'home', libTab: 'videos', addKind: 'video', progress: { position: 0, duration: 0 },
};
let dragging = 0;            // sliders being dragged: don't redraw under the finger
let ledTick = 0;

// ---------- connection ----------
let ws, wsReady = false;
function connect() {
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`);
  ws.onopen = () => { wsReady = true; watching = menuTold = false; syncLightWatch(); setConn(); };
  const me = ws;
  ws.onclose = () => { if (ws !== me) return; wsReady = false; setConn(); setTimeout(connect, 1500); };
  ws.binaryType = 'arraybuffer';
  ws.onmessage = e => e.data instanceof ArrayBuffer ? onFrame(new Uint8Array(e.data)) : onMessage(JSON.parse(e.data));
}
// A phone that was asleep or in another app can come back to a connection that died without
// saying so, and would keep showing old state (a slideshow that already stopped). Coming back after
// more than a few seconds, it reconnects at once and gets the whole state fresh.
let hiddenAt = 0;
function freshen() {
  if (SCREEN || !hiddenAt || Date.now() - hiddenAt < 3000) { hiddenAt = 0; return; }
  hiddenAt = 0;
  const old = ws;
  connect();
  try { old?.close(); } catch { /* already gone */ }
}
document.addEventListener('visibilitychange', () => { if (document.hidden) hiddenAt = Date.now(); else freshen(); });
window.addEventListener('pageshow', e => { if (e.persisted) { hiddenAt = hiddenAt || 1; freshen(); } });
const send = obj => { if (wsReady) ws.send(JSON.stringify(obj)); };
const cmd = (type, extra = {}) => send({ type: 'cmd', cmd: { type, ...extra } });
// The sign's screen asks for the full preview rate ("fast") whenever no video is showing: the
// throttling only exists to protect video frames under the menu.
let watching = false, watchFast = null;
let menuTold = false;
function syncLightWatch() {
  // The server puts off background work while someone is using the sign's menu
  if (SCREEN && isOpen() !== menuTold) send({ type: 'menu', open: menuTold = isOpen() });
  const want = isOpen() && (app.view === 'home' || app.view === 'lights');
  const fast = !SCREEN || !videoBusy();
  if (want !== watching || (want && fast !== watchFast) || !wsReady) {
    watching = want; watchFast = fast;
    send({ type: 'watch_lights', on: want, screen: SCREEN, fast });
  }
}

// The server sends the full state when a screen connects, then only the parts that changed
// ("patch"): top-level parts whole, and settings section by section.
function mergePatch(p) {
  for (const [k, v] of Object.entries(p)) {
    if (k === 'settings') Object.assign(app.state.settings, v); else app.state[k] = v;
  }
}

function onMessage(m) {
  if (m.type === 'state' || (m.type === 'patch' && app.state)) {
    const first = !app.state;
    const wasConnecting = app.state?.wifi?.status === 'connecting';
    if (m.type === 'state') { app.state = m.state; idleBroken.clear(); } else mergePatch(m.state);
    if (wasConnecting && app.state.wifi.status !== 'connecting') { loadSystem(); if (app.view === 'wifi') loadWifi(); }
    applyPlayback();
    document.body.classList.toggle('sleeping', !!app.state.sleeping);
    if (first) render(); else stateChanged();
    syncApproval();
    syncSetup();
    if (first) offerZone();
  } else if (m.type === 'library') {
    app.lib = m.library;
    if (app.view === 'settings') loadSystem();        // storage numbers follow new uploads
    if ((app.view === 'library' || app.view === 'album') && !dragging) render(); else update();
  } else if (m.type === 'progress') {
    if (!SCREEN) { app.progress = m; updateNow(); }
  } else if (m.type === 'seek') {
    if (SCREEN && vid.src) vid.currentTime = m.t;
  } else if (m.type === 'lights') {
    onFrame(m.f);
  } else if (m.type === 'asked') {
    waitBox();
  } else if (m.type === 'toast') {
    toast(m.text);
  }
}

// On the sign, pages that redraw in full on every change (Wi-Fi, an album) would redraw about 11
// times a second while someone drags a slider on a phone, costing video frames under the menu.
// There they redraw at most every 300 ms, always ending on the latest state. Everywhere else,
// changes apply at once (those views only patch values; Settings does too now).
let updateTimer = null, updateLast = 0;
function stateChanged() {
  const full = SCREEN && ['wifi', 'album'].includes(app.view);
  if (!full) return update();
  const wait = updateLast + 300 - performance.now();
  if (wait <= 0) { updateLast = performance.now(); return update(); }
  if (!updateTimer) updateTimer = setTimeout(() => { updateTimer = null; updateLast = performance.now(); update(); }, wait);
}

// LED preview frame: r, g, b per LED. The server sends them as binary (600 bytes) at 30 fps to
// phones, PCs and the sign's screen with no video showing, and 15 fps to the sign while video plays.
// Frames are drawn on the next display refresh rather than the moment they arrive, so uneven
// network spacing doesn't show as stutter, and a burst of frames costs only one draw.
let framePending = false;
const sameFrame = (a, b) => a && b && a.length === b.length && a.every((v, i) => v === b[i]);
function onFrame(f) {
  if (sameFrame(f, app.frame)) return;         // lights off or a solid colour: nothing to redraw
  app.frame = f;
  ledTick++;
  if (framePending) return;
  framePending = true;
  requestAnimationFrame(() => {
    framePending = false;
    // The big preview on the Lights page draws every frame; while a video plays on the sign, the
    // small one in the control centre draws less often, because each redraw inside the frosted
    // sheet costs video frames there.
    const every = SCREEN && videoBusy() ? window.BLOCKP_LED_EVERY ?? 4 : 1;   // ~4 fps: under 1% dropped video frames, measured
    $$('canvas.leds').forEach(c => { if (c.id === 'ltBig' || ledTick % every === 0) drawLights(c); });
  });
}

// ---------- helpers ----------
const S = () => app.state.settings;
const get = path => path.split('.').reduce((o, k) => o?.[k], S());
function setSetting(path, value) {
  const patch = {};
  path.split('.').reduce((o, k, i, a) => (o[k] = i === a.length - 1 ? value : {}), patch);
  cmd('settings', { patch });
  // Show it at once rather than after the server's round trip; its state push confirms it a moment
  // later. This also lets quick repeat taps (a time stepper) build on each other.
  const keys = path.split('.');
  keys.slice(0, -1).reduce((o, k) => (o[k] ??= {}), S())[keys.at(-1)] = value;
  stateChanged();
}
const fmt = s => {
  s = Math.max(0, Math.floor(s || 0));
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`;
};
const clock = () => new Date().toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
// The sign's clock follows the time zone of a phone that's with it, when its owner says so. Two zones
// count as the same if their clocks agree all year (Detroit and New York).
const myZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
function zoneDiffers() {
  const sign = app.state.timezone;
  if (SCREEN || !sign || !/\//.test(myZone) || myZone.startsWith('Etc/')) return false;
  const at = (zone, days) => new Date(Date.now() + days * 864e5).toLocaleString('en-US', { timeZone: zone });
  try { return [0, 91, 182, 273].some(d => at(sign, d) !== at(myZone, d)); } catch { return false; }
}
function zoneName(zone) {
  try { return new Intl.DateTimeFormat('en-US', { timeZone: zone, timeZoneName: 'longGeneric' }).formatToParts().find(p => p.type === 'timeZoneName').value; }
  catch { return zone; }
}
async function offerZone() {
  const pair = `${app.state.timezone} ${myZone}`;
  if (!zoneDiffers() || localStorage.zoneKept === pair || document.querySelector('.dialog')) return;
  const mine = zoneName(myZone);
  if (await confirmBox(`Switch the sign to ${mine}?`, `This device is on ${mine}, but the sign is on ${zoneName(app.state.timezone)}. Its clock and schedule would follow.`, 'Switch')) cmd('timezone', { zone: myZone });
  else localStorage.zoneKept = pair;                       // asked once; Settings still has it
}
const today = () => new Date().toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
function currentItem() {
  const p = app.state?.player;
  return p && p.mode === 'playing' ? p.queue[p.index] : null;
}
let toastTimer;
function toast(text) {
  const t = $('#toast');
  t.textContent = text;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 3200);
}
function confirmBox(title, text, ok = 'OK', danger = false) {
  return new Promise(res => {
    const d = document.createElement('div');
    d.className = 'dialog';
    d.innerHTML = `<div class="box glass"><b>${esc(title)}</b><p>${esc(text)}</p><div class="row">
      <button class="btn" data-a="0">Cancel</button><button class="btn ${danger ? 'danger' : 'primary'}" data-a="1">${esc(ok)}</button></div></div>`;
    d.addEventListener('click', e => {
      const a = e.target.closest('[data-a]');
      if (a || e.target === d) { d.remove(); res(a?.dataset.a === '1'); }
    });
    document.body.append(d);
  });
}

// A choice of several buttons: choiceBox(title, text, [[value, label, cls], ...]). Resolves to the
// chosen value, or null if dismissed.
function choiceBox(title, text, choices) {
  return new Promise(res => {
    const d = document.createElement('div');
    d.className = 'dialog';
    d.innerHTML = `<div class="box glass"><b>${esc(title)}</b><p>${esc(text)}</p><div class="row" style="flex-wrap:wrap;justify-content:center">
      ${choices.map(([v, l, c], i) => `<button class="btn ${c || ''}" data-a="${i}">${esc(l)}</button>`).join('')}</div></div>`;
    d.addEventListener('click', e => {
      const a = e.target.closest('[data-a]');
      if (a || e.target === d) { d.remove(); res(a ? choices[+a.dataset.a][0] : null); }
    });
    document.body.append(d);
  });
}

// A text prompt (phones and PCs only: the sign has no keyboard here). Resolves to the text, or null.
function promptBox(title, text, ok = 'OK', value = '') {
  return new Promise(res => {
    const d = document.createElement('div');
    d.className = 'dialog';
    d.innerHTML = `<div class="box glass"><b>${esc(title)}</b><p>${esc(text)}</p>
      <input type="text" maxlength="60" style="margin-bottom:16px" value="${esc(value)}"><div class="row">
      <button class="btn" data-a="0">Cancel</button><button class="btn primary" data-a="1">${esc(ok)}</button></div></div>`;
    const input = $('input', d);
    const done = v => { d.remove(); res(v); };
    d.addEventListener('click', e => {
      const a = e.target.closest('[data-a]');
      if (a) done(a.dataset.a === '1' ? input.value.trim() : null);
      else if (e.target === d) done(null);
    });
    input.addEventListener('keydown', e => { if (e.key === 'Enter') done(input.value.trim()); });
    document.body.append(d);
    input.focus(); input.select();
  });
}

// ---------- big actions need a tap on the sign ----------
// Changing the Wi-Fi, restoring a backup or updating the downloader from a phone waits for a tap on
// the sign itself. The server decides (server.py, Sign.ask); this only shows the question on the
// sign and "go and tap Allow" on the phone that asked.
let askShown = null;
function syncApproval() {
  const a = app.state.approval;
  if (askShown === (a?.id ?? null)) return;
  askShown = a?.id ?? null;
  $$(a ? '.dialog.approve' : '.dialog.approve, .dialog.waiting').forEach(d => d.remove());
  if (!a) { if (app.view === 'wifi') setTimeout(loadWifi, 1000); return; }
  if (!SCREEN) return;
  const d = document.createElement('div'), born = performance.now();
  d.className = 'dialog approve';
  d.innerHTML = `<div class="box glass"><b>${esc(a.title)}</b><p>${esc(a.text)} Only allow this if you know who asked.</p><div class="row">
    <button class="btn" data-a="0">Don’t allow</button><button class="btn primary" data-a="1">Allow</button></div></div>`;
  d.addEventListener('click', e => {
    const b = e.target.closest('[data-a]');
    // It can pop up under a finger that was about to tap something else, so the first second doesn't count
    if (b && performance.now() - born > 1000) cmd('approve', { id: a.id, ok: b.dataset.a === '1' });
  });
  document.body.append(d);
}
function waitBox() {
  if (SCREEN || $('.dialog.waiting')) return;
  const d = document.createElement('div');
  d.className = 'dialog waiting';
  d.innerHTML = `<div class="box glass"><b>Now tap Allow on the sign</b><p>To keep the sign safe, this needs a tap on its own screen within 2 minutes.</p>
    <div class="row"><button class="btn" data-a="0">OK</button></div></div>`;
  d.addEventListener('click', e => { if (e.target.closest('[data-a]') || e.target === d) d.remove(); });
  document.body.append(d);
}
