'use strict';
// Block P sign app, part 5 of 7: The Lights page with its live LED preview, presets, and the schedule pages.
// All parts share one scope, loaded in order by index.html (see core.js).

// ----- lights -----
const MODE_NAMES = { solid: 'Solid', breathe: 'Breathe', shimmer: 'Shimmer', chase: 'Chase', wave: 'Wave',
  sparkle: 'Sparkle', march: 'March', rainbow: 'Rainbow',
  sound: 'Sound', screen: 'Match screen' };
const EXTRA_COLORS = { amber: '#ff7a00', red: '#ff2a1a', blue: '#2a7bff', purple: '#9b3dff', green: '#20d060' };
function lightsView() {
  const l = S().lights, lay = app.layout || { colors: {}, modes: Object.keys(MODE_NAMES) };
  const colors = { ...lay.colors, ...EXTRA_COLORS };
  return `<div class="lightsPage"><div class="prev"><canvas class="leds" id="ltBig"></canvas></div><div>
    <div class="row"><button class="btn ${l.on ? 'gold' : ''}" data-act="lightsPower" id="lpBtn">${icon('power')}<span>${l.on ? 'On' : 'Off'}</span></button>
      ${app.state.lights_connected ? '' : '<span style="color:var(--text-2);font-size:15px">Preview only: the LED strip isn’t connected yet</span>'}</div>
    ${presetsHtml()}
    <h3>Effect</h3><div class="chips">${lay.modes.map(m => `<button class="chip" data-mode="${m}">${MODE_NAMES[m] || m}</button>`).join('')}</div>
    <p class="note" id="ltNote"></p>
    <h3>Color</h3><div class="swatches">${Object.entries(colors).map(([k, hex]) =>
      `<button class="sw" data-color="${k in lay.colors ? k : hex}" style="background:${hex}"></button>`).join('')}</div>
    <h3>Brightness</h3><div class="row"><div class="hs" id="hsLB"><div class="fill"></div><div class="lab">${icon('sun')}</div></div></div>
    <h3>Speed</h3><div class="row"><div class="hs" id="hsLS"><div class="fill"></div><div class="lab">${icon('sparkles')}</div></div></div>
    <h3>Strip test</h3><div class="row">${app.state.led_test
      ? `<span style="color:var(--text-2);font-size:15px">${app.state.led_test.kind === 'white' ? 'Full white: measure the current now' : 'One section at a time; the white LED marks where each starts'}</span>
         <button class="btn" data-act="ledStop">${icon('x')}Stop</button>`
      : `<button class="btn" data-act="ledSections">Sections</button><button class="btn" data-act="ledWhite">Full white</button>`}</div>
  </div></div>`;
}
// Presets: saved light looks, applied with one tap and usable in the schedule. On a phone or PC you
// name one as you save it; on the sign it's numbered (rename it from a phone). Edit shows rename
// (phone/PC) and delete.
function presetsHtml() {
  const ps = S().presets, editing = app.presetEdit;
  const head = `<div class="row" style="margin:26px 4px 12px"><h3 style="margin:0;flex:1">Presets</h3>
    <button class="btn slim" data-act="schedule">${icon('clock')}Schedule</button>
    ${ps.length ? `<button class="btn slim ${editing ? 'gold' : ''}" data-act="presetEdit">${icon(editing ? 'check' : 'pencil')}${editing ? 'Done' : 'Edit'}</button>` : ''}</div>`;
  if (editing) return head + `<div class="group">${ps.map(p => `<div class="item">
      ${SCREEN ? `<div class="k">${esc(p.name)}</div>` : `<input type="text" value="${esc(p.name)}" data-presetname="${esc(p.id)}" style="flex:1;min-width:140px">`}
      <button class="round danger" data-act="presetDelete" data-id="${esc(p.id)}">${icon('trash-2')}</button></div>`).join('')}</div>`;
  return head + `<div class="chips">${ps.map(p => `<button class="chip" data-act="presetApply" data-id="${esc(p.id)}">${esc(p.name)}</button>`).join('')}
    <button class="chip add" data-act="presetSave">${icon('plus')}Save current</button></div>`;
}
// What the two effects that follow the video do, and how many videos they're ready for. Each video is
// worked out once, while nothing is playing (lightshow.py).
function followNote() {
  const mode = S().lights.mode, m = app.state.light_maps;
  if (mode !== 'sound' && mode !== 'screen') return '';
  const what = mode === 'sound' ? 'Follows the sound of the video, running up from the speakers. Speed sets how fast it runs.'
    : 'Follows the colors along the edge of the picture. Speed sets how quickly it changes. The color below shows when there’s nothing to match.';
  if (!m || m[mode] >= m.videos) return what;
  return `${what} Ready for ${m[mode]} of ${m.videos} videos. The rest get ready by themselves while no video is playing.`;
}
const presetMatches = (p, l) => Object.entries(p.lights).every(([k, v]) => l[k] === v);
function updateLights() {
  const l = S().lights;
  $$('[data-act=presetApply]').forEach(b => b.classList.toggle('on', presetMatches(S().presets.find(p => p.id === b.dataset.id) || { lights: { x: 1 } }, l)));
  $$('[data-mode]').forEach(b => b.classList.toggle('on', b.dataset.mode === l.mode));
  $$('[data-color]').forEach(b => b.classList.toggle('on', b.dataset.color === l.color));
  const note = $('#ltNote'), text = followNote();
  if (note && note.textContent !== text) { note.textContent = text; note.style.display = text ? '' : 'none'; }
  else if (note && !text) note.style.display = 'none';
  const pb = $('#lpBtn');
  if (pb) { pb.classList.toggle('gold', l.on); $('span', pb).textContent = l.on ? 'On' : 'Off'; }
  $('#hsLB')?._set?.(l.brightness);
  $('#hsLS')?._set?.(l.speed);
  // Draw the preview now, from the last frame: frames identical to the last one are skipped, so with
  // the lights off (or a still colour) no new frame would ever arrive to draw a freshly built page.
  drawLights($('#ltBig'));
}

// Live LED preview. Kept cheap so video under the frosted menu never drops frames: the P shape is
// drawn once into a cached canvas, and each LED's glow is a small gradient fill (canvas shadow blur
// measured at 22% dropped video frames on the Pi; this costs almost nothing).
function drawLights(c) {
  const lay = app.layout;
  if (!c || !lay) return;
  const dpr = devicePixelRatio || 1, W = c.clientWidth, H = c.clientHeight;
  if (!W || !H) return;
  if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); c._bg = null; }
  const pad = 10, h = Math.min(H - 2 * pad, (W - 2 * pad) / lay.aspect), w = h * lay.aspect;
  const ox = (W - w) / 2, oy = (H - h) / 2, X = x => ox + x * w, Y = y => oy + y * h;
  if (!c._bg) {
    const bg = c._bg = document.createElement('canvas');
    bg.width = c.width; bg.height = c.height;
    const b = bg.getContext('2d');
    b.setTransform(dpr, 0, 0, dpr, 0, 0);
    b.beginPath();
    lay.outline.forEach(([x, y], i) => i ? b.lineTo(X(x), Y(y)) : b.moveTo(X(x), Y(y)));
    b.closePath();
    b.fillStyle = '#0d0d0f'; b.fill();
    b.strokeStyle = 'rgba(255,255,255,.10)'; b.lineWidth = 1; b.stroke();
    const [sx, sy, sw, sh] = lay.screen;
    b.fillStyle = '#1d1d22';
    b.beginPath(); b.roundRect(X(sx), Y(sy), sw * w, sh * h, 3); b.fill();
  }
  const ctx = c.getContext('2d');
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, c.width, c.height);
  ctx.drawImage(c._bg, 0, 0);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const f = app.frame, r = Math.max(1.6, w / 95), gr = r * 3.2;
  glowBudget = GLOW_NEW_PER_FRAME;
  warmGlows(r, gr, dpr);
  lay.positions.forEach(([x, y], i) => {
    const R = f ? f[i * 3] : 40, G = f ? f[i * 3 + 1] : 30, B = f ? f[i * 3 + 2] : 10;
    const lum = Math.max(R, G, B), px = X(x), py = Y(y);
    if (!lum) { ctx.fillStyle = '#2a2a2e'; ctx.fillRect(px - r, py - r, 2 * r, 2 * r); return; }
    ctx.globalAlpha = lum / 255;
    const s = glowSprite(R, G, B, lum, r, gr, dpr);
    if (s) ctx.drawImage(s, px - gr, py - gr, 2 * gr, 2 * gr);
    else { ctx.fillStyle = `rgb(${R},${G},${B})`; ctx.globalAlpha = 1; ctx.fillRect(px - r, py - r, 2 * r, 2 * r); }
  });
  ctx.globalAlpha = 1;
}
// Unchanged frames aren't redrawn, so redraw the previews when the window changes size (a phone
// turning sideways), or they'd keep the old size until the lights next change
let resizeTimer;
addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => $$('canvas.leds').forEach(c => drawLights(c)), 150); });
// Each LED's glow, drawn once per colour and size and then stamped, instead of building 200
// gradients every frame. The colour is the LED's hue at full level; the level is applied with
// globalAlpha.
//
// On the Pi, making a sprite (a canvas plus a gradient) is slow, and switching effects used to make
// hundreds at once: the 0.5 s crossfade gives nearly every LED its own in-between colour, and the
// old cache (steps of 8, emptied at 600) kept throwing them away and rebuilding them. That made
// effect changes stutter on the sign only (measured: frames up to 270 ms with the CPU slowed 6x).
// Now hues snap to steps of 32, which is invisible in a soft glow and caps the whole set at about
// 250 sprites that are never thrown away, and at most GLOW_NEW_PER_FRAME new ones are made per
// frame; any LED still waiting for its sprite is drawn as a plain dot for that frame.
const glows = new Map();
const GLOW_NEW_PER_FRAME = 6;
// Every sprite for a preview size is also built ahead of time, a few at a time while the page is
// idle, so by the time you switch effects they all exist: 217 hues (each channel in steps of 32,
// the brightest at full).
const warmed = new Set();
function warmGlows(r, gr, dpr) {
  const size = `${gr.toFixed(2)}|${dpr}`;
  if (warmed.has(size)) return;
  warmed.add(size);
  const V = [0, 32, 64, 96, 128, 160, 192, 224, 255], todo = [];
  for (const a of V) for (const b of V) for (const c of V) if (Math.max(a, b, c) === 255) todo.push([a, b, c]);
  const idle = window.requestIdleCallback || (f => setTimeout(() => f({ timeRemaining: () => 8 }), 50));
  const step = d => {
    while (todo.length && d.timeRemaining() > 2) {
      const [a, b, c] = todo.pop(), key = `${a},${b},${c}|${size}`;
      if (!glows.has(key)) glows.set(key, makeGlow(`${a},${b},${c}`, r, gr, dpr));
    }
    if (todo.length) idle(step);
  };
  idle(step);
}
let glowBudget = GLOW_NEW_PER_FRAME;
function glowSprite(R, G, B, lum, r, gr, dpr) {
  const k = 255 / lum, q = v => Math.min(255, Math.round(v * k / 32) * 32);
  const rgb = `${q(R)},${q(G)},${q(B)}`, key = `${rgb}|${gr.toFixed(2)}|${dpr}`;
  let s = glows.get(key);
  if (s) return s;
  if (glowBudget <= 0) return null;
  glowBudget--;
  if (glows.size > 2000) glows.clear();          // only after many preview sizes (window resizes)
  s = makeGlow(rgb, r, gr, dpr);
  glows.set(key, s);
  return s;
}
function makeGlow(rgb, r, gr, dpr) {
  const s = document.createElement('canvas');
  s.width = s.height = Math.ceil(2 * gr * dpr);
  const g = s.getContext('2d');
  g.setTransform(s.width / (2 * gr), 0, 0, s.width / (2 * gr), 0, 0);
  const grad = g.createRadialGradient(gr, gr, 0, gr, gr, gr);
  grad.addColorStop(0, `rgba(${rgb},0.9)`);
  grad.addColorStop(0.35, `rgba(${rgb},0.35)`);
  grad.addColorStop(1, `rgba(${rgb},0)`);
  g.fillStyle = grad; g.fillRect(0, 0, 2 * gr, 2 * gr);
  g.fillStyle = 'rgba(255,255,255,0.6)';
  g.beginPath(); g.arc(gr, gr, r * 0.55, 0, Math.PI * 2); g.fill();
  return s;
}

// ----- schedule -----
// Events run on the sign at a time, either every week on chosen days or once on a date (then they
// remove themselves). Days are numbered Monday = 0, as the server (Python) counts them.
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const ACTION_NAMES = { preset: 'Light preset', lights_on: 'Lights on', lights_off: 'Lights off', sleep: 'Night mode',
  wake: 'Wake the sign', videos: 'Play videos', shuffle: 'Shuffle videos', photos: 'Photo slideshow', idle: 'Idle screen' };
const pad2 = n => String(n).padStart(2, '0');
const isoDate = d => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
const todayIso = () => isoDate(new Date());
const parseDate = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
function fmtTime(hhmm) {
  const [h, m] = hhmm.split(':').map(Number);
  return `${(h + 11) % 12 + 1}:${pad2(m)} ${h < 12 ? 'AM' : 'PM'}`;
}
function fmtDate(s) {
  const d = parseDate(s), sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', ...(sameYear ? {} : { year: 'numeric' }) });
}
function fmtDays(days) {
  const k = days.join('');
  return k === '0123456' ? 'Every day' : k === '01234' ? 'Weekdays' : k === '56' ? 'Weekends' : days.map(i => DAYS[i]).join(', ');
}
function actionLabel(a) {
  if (a.type !== 'preset') return ACTION_NAMES[a.type] || a.type;
  return `Lights: ${S().presets.find(p => p.id === a.preset)?.name || 'a deleted preset'}`;
}
// The next time an event will run, or null if a one-date event's moment has passed (the sign was off)
function nextRun(e, from = new Date()) {
  const [h, m] = e.time.split(':').map(Number);
  if (e.date) { const d = parseDate(e.date); d.setHours(h, m, 0, 0); return d > from ? d : null; }
  for (let i = 0; i <= 7; i++) {
    const d = new Date(from); d.setDate(d.getDate() + i); d.setHours(h, m, 0, 0);
    if (d > from && e.days.includes((d.getDay() + 6) % 7)) return d;
  }
  return null;
}
const describeEvent = e => `${actionLabel(e.action)}, ${e.date ? fmtDate(e.date) : fmtDays(e.days)} at ${fmtTime(e.time)}`;
const schedKey = () => JSON.stringify([S().events, S().presets.map(p => [p.id, p.name])]);

function scheduleView() {
  const evs = S().events.map(e => ({ e, next: nextRun(e) }))
    .sort((a, b) => (a.next ?? Infinity) - (b.next ?? Infinity));
  const rows = evs.map(({ e, next }) => `<div class="item evrow" data-act="evEdit" data-id="${esc(e.id)}">
      <div class="k"><span class="evt">${fmtTime(e.time)}</span><span class="evw">${esc(e.date ? fmtDate(e.date) : fmtDays(e.days))}</span>
        <small>${esc(actionLabel(e.action))}${e.date && !next ? ' · missed (the sign was off)' : ''}</small></div>
      <button class="toggle ${e.enabled ? 'on' : ''}" data-act="evToggle" data-id="${esc(e.id)}"></button></div>`).join('');
  return `<div class="row"><button class="btn primary" data-act="evNew">${icon('plus')}Add event</button></div>
    ${rows ? `<div class="group" style="margin-top:18px">${rows}</div>`
      : `<div class="empty"><b>Nothing scheduled</b>Add an event to change the lights, play videos or turn the sign off and on at a set time, every week or on one date.</div>`}
    <p class="note">Times are the sign’s own clock. The night schedule in Settings still turns the sign off and on each night.</p>`;
}

function newEvent() {
  const d = new Date(); d.setHours(d.getHours() + 1, 0, 0, 0);
  const ps = S().presets;
  return { id: null, enabled: true, kind: 'repeat', days: [], date: isoDate(d), time: `${pad2(d.getHours())}:00`,
    action: ps.length ? { type: 'preset', preset: ps[0].id } : { type: 'lights_on' } };
}
function editEvent(e) {
  if (!e) return null;
  return { id: e.id, enabled: e.enabled, kind: e.date ? 'once' : 'repeat', days: [...(e.days || [])],
    date: e.date || todayIso(), time: e.time, action: { ...e.action } };
}
function eventOut(ev) {
  const out = { id: ev.id, enabled: ev.enabled, time: ev.time, action: { type: ev.action.type } };
  if (ev.action.type === 'preset') out.action.preset = ev.action.preset;
  if (ev.kind === 'once') out.date = ev.date; else out.days = ev.days;
  return out;
}
function eventProblem(ev) {
  if (!/^\d\d:\d\d$/.test(ev.time || '')) return 'Choose a time';
  if (ev.kind === 'repeat' && !ev.days.length) return 'Choose at least one day';
  if (ev.kind === 'once' && !/^\d{4}-\d\d-\d\d$/.test(ev.date || '')) return 'Choose a date';
  if (ev.kind === 'once' && !nextRun(eventOut(ev))) return 'Choose a date and time in the future';
  if (ev.action.type === 'preset' && !S().presets.some(p => p.id === ev.action.preset)) return 'Choose a preset';
  return '';
}
const shiftDate = (s, days) => { const d = parseDate(s); d.setDate(d.getDate() + days); const t = isoDate(d); return t < todayIso() ? todayIso() : t; };
function shiftTime(hhmm, mins) {
  const [h, m] = hhmm.split(':').map(Number), t = ((h * 60 + m + mins) % 1440 + 1440) % 1440;
  return `${pad2(t / 60 | 0)}:${pad2(t % 60)}`;
}

function eventView() {
  const ev = app.ev;
  if (!ev) return '';
  const ps = S().presets, [h, m] = ev.time.split(':').map(Number);
  const when = ev.kind === 'repeat'
    ? `<div class="item"><div class="k">Days</div><div class="days">${DAYS.map((n, i) =>
        `<button class="${ev.days.includes(i) ? 'on' : ''}" data-act="evDay" data-v="${i}">${n}</button>`).join('')}</div></div>`
    : `<div class="item"><div class="k">Date</div>${SCREEN
        ? `<div class="stepper"><button data-act="evDate" data-d="-1">−</button><span class="v wide">${esc(fmtDate(ev.date))}</span><button data-act="evDate" data-d="1">+</button></div>`
        : `<input type="date" data-evin="date" min="${todayIso()}" value="${esc(ev.date)}">`}</div>`;
  const time = SCREEN
    ? `<div class="stepper"><button data-act="evTime" data-d="-60">−</button><span class="v">${(h + 11) % 12 + 1} ${h < 12 ? 'AM' : 'PM'}</span><button data-act="evTime" data-d="60">+</button></div>
       <div class="stepper"><button data-act="evTime" data-d="-5">−</button><span class="v">:${pad2(m)}</span><button data-act="evTime" data-d="5">+</button></div>`
    : `<input type="time" data-evin="time" value="${esc(ev.time)}">`;
  const presetPick = ev.action.type !== 'preset' ? ''
    : ps.length ? `<h3>Preset</h3><div class="chips">${ps.map(p =>
        `<button class="chip ${ev.action.preset === p.id ? 'on' : ''}" data-act="evPreset" data-id="${esc(p.id)}">${esc(p.name)}</button>`).join('')}</div>`
    : '<p class="note">No presets yet. Set up the lights on the Lights page and tap Save current.</p>';
  return `<div class="group">
      <div class="item"><div class="k">Repeat</div><div class="seg">
        <button class="${ev.kind === 'repeat' ? 'on' : ''}" data-act="evKind" data-v="repeat">Every week</button>
        <button class="${ev.kind === 'once' ? 'on' : ''}" data-act="evKind" data-v="once">One date</button></div></div>
      ${when}
      <div class="item"><div class="k">Time</div>${time}</div>
    </div>
    <h3>Do this</h3><div class="chips">${Object.entries(ACTION_NAMES).map(([k, n]) =>
      `<button class="chip ${ev.action.type === k ? 'on' : ''}" data-act="evAction" data-v="${k}">${n}</button>`).join('')}</div>
    ${presetPick}
    <div class="row" style="margin-top:24px"><button class="btn primary" data-act="evSave">${icon('check')}Save</button>
      ${ev.id ? `<button class="btn danger" data-act="evDelete">${icon('trash-2')}Delete</button>` : ''}</div>
    <div style="height:20px"></div>`;
}
