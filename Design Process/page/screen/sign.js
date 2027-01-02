'use strict';
// Stands in for the sign's server (Software/blockp-app/server.py), for the commands its own touchscreen
// can send. The app talks to it through the same WebSocket messages and addresses as on the sign; both
// are answered right here, and nothing leaves the page.
const SIGN = (() => {
  const MEDIA = JSON.parse(document.getElementById('media').textContent), clone = structuredClone, F = FACTS;
  const blob = uri => {                                      // iPhones won't play a video from a data: address
    const [head, body] = uri.split(','), raw = atob(body), b = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) b[i] = raw.charCodeAt(i);
    return URL.createObjectURL(new Blob([b], { type: head.slice(5).split(';')[0] }));
  };
  const wait = ms => new Promise(r => setTimeout(r, ms));
  let ids = 0;
  const newId = p => `${p}${Date.now()}x${ids++}`;

  // ---------- state ----------
  const settings = clone(F.defaults);
  settings.presets = [
    { id: 'p-gameday', name: 'Game day', lights: { on: true, mode: 'chase', color: 'gold', brightness: 90, speed: 1 } },
    { id: 'p-evening', name: 'Quiet evening', lights: { on: true, mode: 'breathe', color: 'warm_white', brightness: 40, speed: .5 } },
  ];
  settings.events = [{ id: 'e-saturday', enabled: true, time: '11:00', days: [5], action: { type: 'preset', preset: 'p-gameday' } }];
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { settings.playback.idle_style = 'still'; settings.playback.ken_burns = false; }
  const player = { mode: 'idle', queue: [], index: 0, paused: false, loop: false, position: 0, duration: 0, serial: 0 };
  const lib = { videos: [], albums: [] };
  const idle = Object.entries(F.idle).map(([id, name]) => ({ id, name, own: false, video: id === 'formation' ? blob(MEDIA['idle.mp4']) : null,
    image: id === 'formation' ? MEDIA['idle.jpg'] : MEDIA[`idle/${id}.jpg`], thumb: MEDIA[`idle/${id}.thumb.jpg`] }));
  // Made-up networks. Saved ones can be out of range, and "Upstairs" turns down every password
  const net = { current: 'Home', preferred: null, saved: ['Home', 'Home 2.4', 'Grandma’s house'], turnsDown: 'Upstairs',
    list: [['Home', 92, 'WPA2 WPA3', [5]], ['Home 2.4', 84, 'WPA2', [2.4]], ['Upstairs', 61, 'WPA2', [2.4, 5]], ['Neighbor', 48, 'WPA2', [2.4, 5]], ['Coffee shop guest', 30, '', [2.4]]] };
  const heard = ssid => net.list.find(n => n[0] === ssid), ghz = n => `${n} GHz`;
  let sleeping = false, wifi = { status: 'idle', ssid: null, message: null }, setup = null, setupRun = 0, failed = 0;
  let updater = { status: 'idle', message: null }, power = 'on';
  const started = Date.now() - 52.4 * 3600e3;

  const sizes = { video: 41e6, photo: 2.6e6 };
  const state = () => ({ player, settings, sleeping, wifi, downloads: [], version: F.version, lights_connected: true, led_test: lights.testStatus(),
    alerts: [], updater, approval: null, idle_screens: idle, idle_job: null, wifi_setup: setup,
    light_maps: { sound: lib.videos.length, screen: lib.videos.length, videos: lib.videos.length } });
  const library = () => ({ videos: lib.videos, albums: lib.albums.map(a => ({ ...a, count: a.photos.length, size: a.photos.length * sizes.photo, cover: a.photos[0]?.thumb_url || null })) });

  // ---------- what the lights follow ----------
  const small = document.createElement('canvas'), sg = small.getContext('2d', { willReadFrequently: true });
  small.width = F.lights.cols * 8; small.height = F.lights.rows * 8;
  // The picture averaged down to 12 x 8 colours, cropped the way the screen crops it
  function shrink(src, w, h) {
    const k = Math.max(small.width / w, small.height / h);
    sg.drawImage(src, (small.width - w * k) / 2, (small.height - h * k) / 2, w * k, h * k);
    return average();
  }
  function average() {
    const d = sg.getImageData(0, 0, small.width, small.height).data, C = F.lights.cols, sum = new Float32Array(C * F.lights.rows * 3);
    for (let y = 0, i = 0; y < small.height; y++) for (let x = 0; x < small.width; x++, i += 4) {
      const z = 3 * ((y >> 3) * C + (x >> 3));
      sum[z] += d[i]; sum[z + 1] += d[i + 1]; sum[z + 2] += d[i + 2];
    }
    const grid = Uint8Array.from(sum, v => v / 64), ring = new Uint8Array(F.lights.ring.length * 3);
    F.lights.ring.forEach((z, i) => { ring[3 * i] = grid[z]; ring[3 * i + 1] = grid[z + 1]; ring[3 * i + 2] = grid[z + 2]; });
    return { grid, ring };
  }
  const stills = new Map();
  function still(url) {
    if (!stills.has(url)) {
      stills.set(url, null);
      const img = new Image();
      img.onload = () => { try { stills.set(url, shrink(img, img.naturalWidth, img.naturalHeight)); } catch { /* the lights rest */ } };
      img.src = url;
    }
    return stills.get(url);
  }
  const vid = document.getElementById('vid');
  const item = () => player.mode === 'playing' ? player.queue[player.index] : null;
  let pic = null, picAt = -1;
  function picture() {
    const it = item();
    if (!it && !settings.playback.idle_on) return null;      // a black screen: the lights rest in their own colour
    if (it?.kind !== 'video') return still(it ? it.url : (idle.find(s => s.id === settings.playback.idle_screen) || idle[0]).image);
    if (!vid.show) return null;
    if (!pic || Math.abs(vid.currentTime - picAt) >= .1) { picAt = vid.currentTime; const w = small.height * SHOWS.W / SHOWS.H; sg.save(); sg.translate((small.width - w) / 2, 0); SHOWS.glance(sg, vid.show, picAt, w, small.height); sg.restore(); pic = average(); }
    return pic;
  }
  const lights = new SimLights({
    heard: () => {
      if (item()?.kind !== 'video' || !vid.show || vid.paused || vid.held) return null;
      const m = SHOWS.soundMap(vid.show), now = Math.floor(vid.currentTime * F.lights.soundHz);
      return now < m.levels.length ? { ...m, now } : null;
    },
    seen: () => picture()?.ring || null,
  });
  lights.onStatus = () => push();

  // ---------- the connection ----------
  let socket = null, sent = {}, watching = false;
  const say = m => { const s = socket, d = JSON.stringify(m); setTimeout(() => s?.onmessage?.({ data: d })); };
  const toast = text => say({ type: 'toast', text });
  // As state_patch() in server.py: only what changed, settings section by section
  function push(force = []) {
    const out = {};
    for (const [k, v] of Object.entries(state())) for (const [sub, val] of k === 'settings' ? Object.entries(v) : [[null, v]]) {
      const key = `${k}.${sub}`, js = JSON.stringify(val);
      if (sent[key] === js && !(sub && force.includes(sub))) continue;
      sent[key] = js;
      if (sub === null) out[k] = val; else (out.settings ??= {})[sub] = val;
    }
    if (Object.keys(out).length) say({ type: 'patch', state: out });
    SIGN.onchange?.();
  }
  window.WebSocket = class {
    constructor() {
      socket = this; watching = false;
      ready.then(() => { if (socket !== this) return; sent = {}; this.onopen?.(); say({ type: 'state', state: state() }); say({ type: 'library', library: library() }); SIGN.onchange?.(); });
    }
    send(text) {
      const m = JSON.parse(text);
      if (m.type === 'watch_lights') watching = m.on;
      else if (m.type === 'cmd') Promise.resolve().then(() => command(m.cmd)).catch(e => { console.error(e); toast('Something went wrong'); });
    }
    close() { /* nothing to close */ }
  };
  const storage = () => {
    const nv = lib.videos.length, np = lib.albums.reduce((a, b) => a + b.photos.length, 0), total = 62.3e9, cache = np * 4e5;
    return { total, free: total - 9.4e9 - nv * sizes.video - np * sizes.photo - cache, videos: { count: nv, bytes: nv * sizes.video, avg: nv ? sizes.video : 0 },
      photos: { count: np, albums: lib.albums.length, bytes: np * sizes.photo }, cache };
  };
  const ok = detail => ({ ok: true, detail });
  const pages = {
    '/api/lights/layout': () => F.layout,
    '/api/system': () => ({ hostname: 'blockp', ip: null, wifi: net.current, temp_c: 51.2, uptime_h: +((Date.now() - started) / 3600e3).toFixed(1), ytdlp: 'sample',
      videos: lib.videos.length, albums: lib.albums.length, storage: storage(),
      checks: { 'LED strip': ok('connected'), Audio: ok('USB audio found'), Microphones: ok('none: audio input is blocked'), Touch: ok('touch screen found'), Clock: ok('synced'), Power: ok('no low-voltage events'), Temperature: ok('51.2 °C') } }),
    '/api/wifi': async url => {
      if (!/[?&]scan=0\b/.test(url)) await wait(900);
      const networks = net.list.map(([ssid, signal, security, bands]) => ({ ssid, signal, secure: !!security, security, bands: bands.map(ghz), connected: ssid === net.current, saved: net.saved.includes(ssid) }))
        .sort((a, b) => b.connected - a.connected || b.signal - a.signal);
      // The addresses are ones set aside for examples (RFC 5737), and no real device has this MAC
      const link = net.current ? { ip: '192.0.2.24', router: '192.0.2.1', dns: '192.0.2.1', mac: '02:00:00:00:00:01', band: ghz(Math.max(...(heard(net.current)?.[3] || [2.4]))) } : null;
      return { networks, saved: net.saved.map(ssid => ({ ssid, default: ssid === net.preferred })), current: net.current, link };
    },
    '/api/setup': () => ({ ssid: 'BlockP-DEMO', password: 'sample-only', page: 'http://the-sign/setup' }),
  };
  window.fetch = async url => {
    const page = pages[String(url).split('?')[0]];
    if (!page) throw new TypeError('not on this page: ' + url);
    const body = clone(await page(String(url)));
    return { ok: true, json: async () => body };
  };

  // ---------- playback ----------
  const videoItem = v => ({ kind: 'video', id: v.id, url: v.url, title: v.title, year: v.year, thumb_url: v.thumb_url });
  const rotation = () => lib.videos.filter(v => v.rotation !== false);
  const mixed = () => rotation().filter(v => settings.shuffle.kinds.includes(v.kind) && (!settings.shuffle.seasons.length || settings.shuffle.seasons.includes(v.year)));
  const all = () => rotation().map(videoItem), mix = () => mixed().map(videoItem);
  const photoItems = albums => albums.flatMap(a => a.photos.map(p => ({ kind: 'photo', id: p.id, url: p.url, title: a.name, thumb_url: p.thumb_url })));
  function play(items, { start = 0, loop = true, shuffle = false } = {}) {
    items = [...items];
    if (shuffle) for (let i = items.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [items[i], items[j]] = [items[j], items[i]]; }
    if (!items.length) return toast('Nothing to play yet');
    Object.assign(player, { mode: 'playing', queue: items, index: start % items.length, paused: false, loop, position: 0, duration: 0, serial: player.serial + 1 });
    push();
  }
  function stop() { Object.assign(player, { mode: 'idle', queue: [], index: 0, paused: false, position: 0, duration: 0, serial: player.serial + 1 }); push(); }
  function step(d) {
    if (player.mode !== 'playing') return;
    let i = player.index + d;
    if (i >= player.queue.length) { if (!player.loop) return stop(); i = 0; }
    Object.assign(player, { index: Math.max(0, i), paused: false, position: 0, duration: 0, serial: player.serial + 1 });
    push();
  }
  // After something was deleted: as rescan() and prune_queue() in server.py
  function changed() {
    say({ type: 'library', library: library() });
    if (player.mode === 'playing') {
      const have = new Set([...lib.videos.map(v => v.id), ...lib.albums.flatMap(a => a.photos.map(p => p.id))]);
      const keep = player.queue.filter(i => have.has(i.id)), cur = player.queue[player.index];
      if (!keep.length) return stop();
      if (keep.length < player.queue.length) {
        const gone = !have.has(cur.id), index = gone ? player.queue.slice(0, player.index).filter(i => have.has(i.id)).length % keep.length : keep.indexOf(cur);
        Object.assign(player, { queue: keep, index }, gone ? { serial: player.serial + 1, paused: false } : {});
      }
    }
    push();
  }
  function startup() {
    const how = settings.playback.startup;
    if (how === 'videos' && rotation().length) play(all());
    else if (how === 'shuffle_videos' && rotation().length) play(mixed().length ? mix() : all(), { shuffle: true });
    else if (how === 'photos' && photoItems(lib.albums).length) play(photoItems(lib.albums), { shuffle: true });
  }
  const sleep = on => { if (on !== sleeping) { sleeping = on; push(); } };

  // ---------- commands ----------
  // As _merge() and RULES in settings.py: known keys with values of the right type, and in range
  const between = (lo, hi) => v => v >= lo && v <= hi, oneOf = (...a) => v => a.includes(v), time = v => /^([01]\d|2[0-3]):[0-5]\d$/.test(v);
  const RULES = { 'display.brightness': between(1, 100), 'audio.volume': between(0, 100), 'lights.mode': v => F.layout.modes.includes(v),
    'lights.color': v => v in F.lights.colors || /^#[0-9a-f]{6}$/i.test(v), 'lights.brightness': between(0, 100), 'lights.speed': between(0, 5),
    'playback.startup': oneOf('idle', 'videos', 'shuffle_videos', 'photos'), 'playback.slide_seconds': between(1, 3600), 'playback.idle_screen': v => /^[a-z0-9_]{1,40}$/.test(v),
    'playback.idle_style': oneOf('animated', 'still'), 'schedule.off': time, 'schedule.on': time, 'screen.rotation': oneOf(0, 180), 'screen.auto_close': between(0, 3600) };
  const kind = v => Array.isArray(v) ? 'list' : typeof v;
  function merge(base, extra, path = '') {
    for (const [k, v] of Object.entries(extra || {})) {
      const here = path + k;
      if (!Object.hasOwn(base, k) || kind(v) !== kind(base[k])) continue;
      if (kind(v) === 'object') merge(base[k], v, here + '.');
      else if (!RULES[here] || RULES[here](v)) base[k] = clone(v);
    }
  }
  const pad = n => String(n).padStart(2, '0');
  const isDate = v => { const [y, m, d] = String(v).split('-').map(Number), t = new Date(y, m - 1, d); return /^\d{4}-\d\d-\d\d$/.test(v) && t.getMonth() === m - 1 && t.getDate() === d; };
  function cleanEvent(e) {
    const a = e?.action;
    if (!time(e?.time) || !F.actions.includes(a?.type)) return null;
    if (a.type === 'preset' && !settings.presets.some(p => p.id === a.preset)) return null;
    const out = { id: e.id || newId('e'), enabled: e.enabled !== false, time: e.time, action: a.type === 'preset' ? { type: 'preset', preset: a.preset } : { type: a.type } };
    if (e.date) { if (!isDate(e.date)) return null; out.date = e.date; }
    else { out.days = [...new Set(e.days)].filter(d => d >= 0 && d <= 6).sort(); if (!out.days.length) return null; }
    return out;
  }
  function act(a) {
    const t = a.type;
    if (t !== 'sleep' && t !== 'lights_off') sleep(false);
    if (t === 'preset') Object.assign(settings.lights, settings.presets.find(p => p.id === a.preset)?.lights);
    else if (t === 'lights_on' || t === 'lights_off') settings.lights.on = t === 'lights_on';
    else if (t === 'sleep') sleep(true);
    else if (t === 'videos') play(all());
    else if (t === 'shuffle') play(mix(), { shuffle: true });
    else if (t === 'photos') play(photoItems(lib.albums), { shuffle: true });
    else if (t === 'idle') stop();
    push();
  }
  let minute = null;
  setInterval(() => {                                        // schedule_loop() in server.py
    const d = new Date(), hhmm = `${pad(d.getHours())}:${pad(d.getMinutes())}`, date = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    if (minute === null) minute = date + hhmm;               // not for the minute the page was opened in
    if (power !== 'on' || minute === date + hhmm) return;
    minute = date + hhmm;
    if (settings.schedule.enabled) { if (hhmm === settings.schedule.off) sleep(true); else if (hhmm === settings.schedule.on) sleep(false); }
    for (const e of settings.events.filter(e => e.enabled && e.time === hhmm && (e.date ? e.date === date : e.days.includes((d.getDay() + 6) % 7)))) {
      act(e.action);
      if (e.date) { settings.events = settings.events.filter(x => x.id !== e.id); push(); }
    }
  }, 5000);

  async function command(c) {
    const st = settings, t = c.type;
    if (t === 'play_video') { const i = lib.videos.findIndex(v => v.id === c.id); if (i >= 0) play(lib.videos.map(videoItem), { start: i, loop: !!c.continue }); return; }
    if (t === 'play_videos') {
      if (!c.shuffle) return play(all());
      if (c.kinds) st.shuffle.kinds = F.kinds.filter(k => c.kinds.includes(k));
      if (!st.shuffle.kinds.length) st.shuffle.kinds = [...F.kinds];
      if (c.seasons) st.shuffle.seasons = [...new Set(c.seasons)].sort((a, b) => b - a);
      if (!mixed().length) return toast('No videos match that shuffle');
      return play(mix(), { shuffle: true });
    }
    if (t === 'play_album') {
      const items = photoItems(c.name ? lib.albums.filter(a => a.name === c.name) : lib.albums);
      return play(items, { start: Math.max(0, items.findIndex(p => p.id === c.photo)), shuffle: c.shuffle && !c.photo });
    }
    if (t === 'next') return step(1);
    if (t === 'prev') return step(-1);
    if (t === 'stop') return stop();
    if (t === 'seek') return say({ type: 'seek', t: +c.t || 0 });
    if (t === 'progress') return;
    if (t === 'ended') {
      if (player.mode !== 'playing' || c.index !== player.index) return;
      failed = c.error ? failed + 1 : 0;
      if (failed >= player.queue.length) { failed = 0; stop(); return toast('None of these could be played'); }
      return step(1);
    }
    if (t === 'settings') { merge(st, c.patch); return push(Object.keys(c.patch || {})); }
    if (t === 'led_test') {
      lights.startTest(c.test);
      if (lights.test) toast('LED test: ' + (lights.test.kind === 'sections' ? 'one section at a time' : 'full white'));
    } else if (t === 'toggle') player.paused = !player.paused;
    else if (t === 'brightness') merge(st, { display: { brightness: Math.max(1, Math.min(100, Math.trunc(c.value))) } });
    else if (t === 'volume') merge(st, { audio: { volume: Math.max(0, Math.min(100, Math.trunc(c.value))), muted: false } });
    else if (t === 'mute') st.audio.muted = !st.audio.muted;
    else if (t === 'lights') merge(st, { lights: Object.fromEntries(F.lightKeys.filter(k => k in c).map(k => [k, c[k]])) });
    else if (t === 'preset_save') {
      if (st.presets.length >= F.maxPresets) return toast('That’s the most presets the sign can keep');
      let n = st.presets.length + 1;
      while (st.presets.some(p => p.name === `Preset ${n}`)) n++;
      st.presets.push({ id: newId('p'), name: `Preset ${n}`, lights: { ...st.lights, on: true } });
      toast(`Saved as Preset ${n}`);
    } else if (t === 'preset_apply') Object.assign(st.lights, st.presets.find(p => p.id === c.id)?.lights);
    else if (t === 'preset_delete') { st.presets = st.presets.filter(p => p.id !== c.id); st.events = st.events.filter(e => e.action.preset !== c.id); }
    else if (t === 'event_save') {
      const e = cleanEvent(c.event), i = st.events.findIndex(x => x.id === e?.id);
      if (!e) return toast('That event isn’t complete');
      if (i >= 0) st.events[i] = e;
      else if (st.events.length >= F.maxEvents) return toast('That’s the most events the sign can keep');
      else st.events.push(e);
    } else if (t === 'event_enable') { const e = st.events.find(e => e.id === c.id); if (e) e.enabled = !!c.on; }
    else if (t === 'event_delete') st.events = st.events.filter(e => e.id !== c.id);
    else if (t === 'sleep') return sleep(c.on ?? !sleeping);
    else if (t === 'rotate') st.screen.rotation = +c.degrees === 180 ? 180 : 0;
    else if (t === 'power') return setPower(c.action);
    else if (t === 'delete_video') { lib.videos = lib.videos.filter(v => v.id !== c.id); return changed(); }
    else if (t === 'video_rotation') { lib.videos = lib.videos.map(v => v.id === c.id ? { ...v, rotation: !!c.on } : v); return changed(); }
    else if (t === 'delete_photo') { for (const a of lib.albums) a.photos = a.photos.filter(p => p.id !== c.id); return changed(); }
    else if (t === 'delete_album') { lib.albums = lib.albums.filter(a => a.name !== c.name); return changed(); }
    else if (t === 'wifi_setup') return c.on ? setupStart() : setupStop();
    else if (t === 'wifi_connect') return joinWifi(c);
    else if (t === 'wifi_forget') return forgetWifi(c.ssid);
    else if (t === 'wifi_default') {
      if (!net.saved.includes(c.ssid)) return;
      if (c.on) net.preferred = c.ssid; else if (net.preferred === c.ssid) net.preferred = null;
      toast(c.on ? `${c.ssid} is now the default` : 'No default network now');
      return say({ type: 'wifi' });
    } else if (t === 'update_downloader') {
      if (updater.status === 'running') return;
      updater = { status: 'running', message: 'Checking for a newer downloader…' }; push();
      await wait(2500);
      updater = { status: 'done', message: 'Already up to date (sample)' };
    } else return;
    push();
  }

  // ---------- Wi-Fi ----------
  async function joinWifi({ ssid, password, hidden }) {
    ssid = String(ssid || '').trim();
    if (!ssid || new TextEncoder().encode(ssid).length > 32 || String(password || '').length > 128) return toast('That network name or password can’t be right');
    if (wifi.status === 'connecting') return;
    wifi = { status: 'connecting', ssid, message: null }; push();
    const before = net.current;
    await wait(2200);
    if (ssid === net.turnsDown) { net.current = before; wifi = { status: 'failed', ssid, message: 'Wrong password. Try again.' }; return push(); }
    net.current = ssid;
    if (!net.saved.includes(ssid)) net.saved.push(ssid);
    if (hidden && !net.list.some(n => n[0] === ssid)) net.list.push([ssid, 60, 'WPA2', [2.4]]);
    wifi = { status: 'connected', ssid, message: `Connected to ${ssid}` }; push(); toast(wifi.message);
  }
  // Without the network it was on, the sign joins another saved one it can hear: the default first, then the strongest
  async function forgetWifi(ssid) {
    if (!net.saved.includes(ssid)) return;
    net.saved = net.saved.filter(s => s !== ssid);
    if (net.preferred === ssid) net.preferred = null;
    toast(`Forgot ${ssid}`);
    if (net.current === ssid) net.current = null;
    say({ type: 'wifi' });
    if (net.current) return;
    const next = net.list.filter(n => net.saved.includes(n[0])).sort((a, b) => (b[0] === net.preferred) - (a[0] === net.preferred) || b[1] - a[1])[0];
    if (next) await joinWifi({ ssid: next[0] });
    else { wifi = { status: 'idle', ssid: null, message: null }; push(); }
  }
  // Setup with a phone, played through by itself: there's no phone here to scan the code
  async function setupStart() {
    const run = ++setupRun, alive = async (ms, status, more = {}) => {
      if (run !== setupRun) return false;
      setup = { status, message: null, network: null, phone: null, stays: false, ...more }; push();
      await wait(ms); return run === setupRun;
    };
    sleep(false);
    if (await alive(1800, 'starting') && await alive(7000, 'ready') && await alive(2200, 'ready', { phone: 'joined' }) && await alive(3500, 'ready', { phone: 'page' })
      && await alive(3000, 'joining', { network: 'Home', stays: true })) {
      net.current = 'Home'; if (!net.saved.includes(net.current)) net.saved.push(net.current);
      await alive(0, 'done', { network: 'Home', message: 'Connected to Home' });
    }
  }
  async function setupStop() {
    const run = ++setupRun;
    if (setup && setup.status !== 'done') { setup = { status: 'stopping', message: null, network: null, phone: null, stays: false }; push(); await wait(900); }
    if (run === setupRun) { setup = null; push(); }
  }

  // ---------- power ----------
  // The real sign takes about 20 seconds to start; here it takes 4
  async function setPower(what) {
    if (what === 'on' ? power !== 'off' : power !== 'on') return;
    setupRun++; setup = null; sleeping = false; lights.startTest(null); stop();
    power = what === 'on' || what === 'reboot' ? 'starting' : what === 'restart_screen' ? 'blank' : 'off'; push();
    if (power === 'off') return;
    await wait(power === 'blank' ? 1800 : 4000);
    power = 'on'; push(); startup();
  }

  // ---------- sample library ----------
  const jpeg = c => blob(c.toDataURL('image/jpeg', .82));
  const shot = (show, t, w, h, near) => { const c = document.createElement('canvas'); c.width = w; c.height = h; SHOWS.draw(c.getContext('2d', { alpha: false }), show, t, w, h, near); return c; };
  async function photosLater() {
    const at = [[0, 3, 1.5], [0, 13, 1.1], [1, 3, 1.3], [3, 14, 1.6], [4, 13, 1.2], [5, 13, 1.1], [6, 23, 1.4], [7, 22, 1.1]], photos = [];
    for (const [i, t, near] of at) {
      await wait(30);                                        // one at a time, so the screen stays smooth meanwhile
      const c = shot(SHOWS.LIST[i], t, 1280, 800, near), s = document.createElement('canvas'); s.width = 320; s.height = 200;
      s.getContext('2d').drawImage(c, 0, 0, 320, 200);
      photos.push({ id: `On the field/${photos.length + 1}.jpg`, url: jpeg(c), thumb_url: jpeg(s) });
    }
    const own = idle.slice(1).map(s => ({ id: `Keepsakes/${s.id}.jpg`, url: s.image, thumb_url: s.thumb }));
    lib.albums = [{ name: 'Keepsakes', photos: own }, { name: 'On the field', photos }];
    changed();
  }
  const ready = (async () => {
    await Promise.race([document.fonts.load('900 20px Inter', 'PURDUE').catch(() => {}), wait(1500)]);
    lib.videos = SHOWS.LIST.map(s => ({ id: s.id, title: s.title, year: s.year, kind: s.kind, duration: s.duration, size: Math.round(s.duration * 4.5e5), url: 'show:' + s.id,
      thumb_url: jpeg(shot(s, s.duration / 2 - 7, 400, 225, 1.1)), rotation: true }));
    setTimeout(photosLater, 400);
  })();

  // ---------- light frames, 30 a second while the page shows ----------
  const dark = { on: false, mode: 'solid', color: 'gold', brightness: 0, speed: 1 };
  let last = 0, due = 0, held = false;
  requestAnimationFrame(function frame(now) {
    requestAnimationFrame(frame);
    if (held || now < due - 4) return;
    due = Math.max(due + 1000 / 30, now - 15);
    const f = lights.render(Math.min(.25, (now - last) / 1000), power !== 'on' && power !== 'blank' ? dark : sleeping ? { ...settings.lights, on: false } : settings.lights);
    last = now;
    if (watching && power === 'on') socket?.onmessage?.({ data: f.slice().buffer });
    SIGN.onframe?.(f);
  });

  return { lights, state, library, command, picture, vid, item, get power() { return power; },
    hold(on) { held = on; vid.held = on; },
    qr: to => MEDIA[{ 'http://blockp.local/#add': 'qr-add', 'http://blockp.local/#idle': 'qr-idle', demo: 'qr-demo' }[to] || 'qr-home'] };
})();
