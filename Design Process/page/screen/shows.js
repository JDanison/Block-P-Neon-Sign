'use strict';
// The sample videos. The sign plays real recordings; here each one is a drill drawn as it plays, a band
// of 220 moving between shapes on a field at night, so nothing of anyone's is on the page.
// A FakeVideo has the parts of a <video> that the sign's app uses.
const FACTS = JSON.parse(document.getElementById('facts').textContent);

const SHOWS = (() => {
  const N = 220, W = 1280, H = 720, HOLD = 4.5, MOVE = 5.5, STEP = HOLD + MOVE, BPM = 132;
  const LIST = [
    { id: 'show-fall-finale', title: 'Halftime: Season finale', year: 2025, kind: 'halftime', shapes: ['block', 'P', 'PURDUE', 'star', 'ring', 'P'], hues: [42, 20, 210, 46] },
    { id: 'show-night-lights', title: 'Halftime: Night lights', year: 2025, kind: 'halftime', shapes: ['ring', 'wave', 'star', 'USA', 'diamond'], hues: [265, 200, 330, 46] },
    { id: 'show-pregame-25', title: 'Pregame: Run-on and Block P', year: 2025, kind: 'pregame', shapes: ['lines', 'block', 'P', 'PURDUE'], hues: [46, 38] },
    { id: 'show-brass', title: 'Halftime: Brass and drums', year: 2024, kind: 'halftime', shapes: ['diamond', 'drum', 'wave', 'P', 'lines'], hues: [12, 46, 190] },
    { id: 'show-rally', title: 'Fountain run rally', year: 2024, kind: 'other', shapes: ['ring', 'star', 'PU', 'wave'], hues: [180, 46, 300] },
    { id: 'show-homecoming', title: 'Halftime: Homecoming', year: 2023, kind: 'halftime', shapes: ['block', 'HOME', 'ring', 'P'], hues: [46, 350, 30] },
    { id: 'show-pregame-23', title: 'Pregame: Opening night', year: 2023, kind: 'pregame', shapes: ['lines', 'PU', 'P', 'block'], hues: [46, 210] },
    { id: 'show-first', title: 'Halftime: First show', year: 2022, kind: 'halftime', shapes: ['block', 'diamond', 'PURDUE', 'P'], hues: [46, 130, 46] },
  ];
  for (const s of LIST) s.duration = s.shapes.length * 2 * STEP;
  const ease = t => t * t * (3 - 2 * t);
  // The same "random" numbers each time, so a show looks the same whenever it plays
  const rng = seed => () => ((seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9e3779b9 | 0) >>> 0) / 4294967296;

  // ---------- shapes: N places on a field 100 x 53 yards, y from the near side ----------
  const make = {
    block: () => grid(20, 11, 3.1, 3.5),
    lines: () => Array.from({ length: N }, (_, i) => [8 + (i % 44) * 1.95, 8 + Math.floor(i / 44) * 9.3]),
    ring: () => Array.from({ length: N }, (_, i) => {
      const k = i < 110 ? [22, 110, i] : i < 180 ? [14.5, 70, i - 110] : [7.5, 40, i - 180], a = k[2] / k[1] * 2 * Math.PI;
      return [50 + k[0] * 1.5 * Math.cos(a), 26.5 + k[0] * Math.sin(a)];
    }),
    drum: () => Array.from({ length: N }, (_, i) => {
      if (i < 120) { const a = i / 120 * 2 * Math.PI; return [50 + 24 * Math.cos(a), 26.5 + 23 * Math.sin(a)]; }
      const a = (i - 120) / 50 * 2 * Math.PI;
      if (i < 170) return [50 + 15 * Math.cos(a), 26.5 + 14.5 * Math.sin(a)];
      const k = (i - 170) % 10 / 9, b = Math.floor((i - 170) / 10) / 5 * 2 * Math.PI + .3;
      return [50 + (15 + 9 * k) * Math.cos(b), 26.5 + (14.5 + 8.5 * k) * Math.sin(b)];
    }),
    wave: () => Array.from({ length: N }, (_, i) => {
      const c = i % 44, r = Math.floor(i / 44);
      return [7 + c * 2, 26.5 + (r - 2) * 5 + 8 * Math.sin(c / 44 * 4 * Math.PI)];
    }),
    diamond: () => Array.from({ length: N }, (_, i) => {
      const ring = i < 100 ? [25, 100, i] : i < 170 ? [17, 70, i - 100] : [9, 50, i - 170], t = ring[2] / ring[1] * 4, k = t % 1;
      const c = [[1, 0], [0, 1], [-1, 0], [0, -1], [1, 0]], a = c[Math.floor(t)], b = c[Math.floor(t) + 1];
      return [50 + 1.6 * ring[0] * (a[0] + (b[0] - a[0]) * k), 26.5 + ring[0] * (a[1] + (b[1] - a[1]) * k)];
    }),
    star: () => {
      const p = Array.from({ length: 11 }, (_, i) => { const a = Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 10 : 25; return [50 + 1.25 * r * Math.cos(a), 25 + r * Math.sin(a)]; });
      return along(p, 150).concat(along(p.map(([x, y]) => [50 + (x - 50) * .55, 25 + (y - 25) * .55]), N - 150));
    },
    P: () => {
      // The sign's own outline, with its screen left open
      const o = FACTS.layout.outline, s = FACTS.layout.screen, a = FACTS.layout.aspect;
      const inside = (x, y) => {
        if (x > s[0] && x < s[0] + s[2] && y > s[1] && y < s[1] + s[3]) return false;
        let hit = false;
        for (let i = 0, j = o.length - 1; i < o.length; j = i++)
          if ((o[i][1] > y) !== (o[j][1] > y) && x < (o[j][0] - o[i][0]) * (y - o[i][1]) / (o[j][1] - o[i][1]) + o[i][0]) hit = !hit;
        return hit;
      };
      return fill(inside, 1, 1, (x, y) => [50 + (x - .5) * 50 * a * 1.25, 51 - y * 49]);
    },
  };
  function grid(c, r, dx, dy) { return Array.from({ length: N }, (_, i) => [50 + (i % c - (c - 1) / 2) * dx, 26.5 + (Math.floor(i / c) - (r - 1) / 2) * dy]); }
  function along(p, n) {
    const len = p.slice(1).map((q, i) => Math.hypot(q[0] - p[i][0], q[1] - p[i][1])), all = len.reduce((a, b) => a + b, 0);
    return Array.from({ length: n }, (_, i) => {
      let d = i / n * all, k = 0;
      while (k < len.length - 1 && d > len[k]) d -= len[k++];
      const t = d / len[k];
      return [p[k][0] + (p[k + 1][0] - p[k][0]) * t, p[k][1] + (p[k + 1][1] - p[k][1]) * t];
    });
  }
  // As even a fill as N people can make: the finest grid that still fits N, thinned to exactly N
  function fill(inside, w, h, place) {
    let best = [];
    for (let cell = .2 * Math.max(w, h); cell > .004; cell *= .97) {
      const pts = [];
      for (let y = cell / 2; y < h; y += cell) for (let x = cell / 2; x < w; x += cell) if (inside(x, y)) pts.push([x, y]);
      best = pts;
      if (pts.length >= N) break;
    }
    return Array.from({ length: N }, (_, i) => place(...best[Math.floor(i * best.length / N)]));
  }
  function word(t) {
    const c = document.createElement('canvas'), g = c.getContext('2d', { willReadFrequently: true });
    c.width = 600; c.height = 200;
    g.font = '900 170px Inter, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
    const wide = g.measureText(t).width, k = Math.min(1, 580 / wide);
    g.setTransform(k, 0, 0, 1, 300, 105); g.fillText(t, 0, 0);
    const d = g.getImageData(0, 0, 600, 200).data, w = Math.min(600, wide * k);
    return fill((x, y) => d[(Math.floor(y) * 600 + Math.floor(x)) * 4 + 3] > 128, 600, 200,
      (x, y) => [50 + (x - 300) * Math.min(.155, 88 / w), 26.5 - (y - 100) * .26]);
  }
  const shapes = new Map();
  const shape = name => { if (!shapes.has(name)) shapes.set(name, (make[name] || (() => word(name)))()); return shapes.get(name); };

  // Each show: where everyone stands at every stop. People take the nearest free place, so paths stay short.
  const plans = new Map();
  function plan(show) {
    if (plans.has(show.id)) return plans.get(show.id);
    const names = [...show.shapes, ...show.shapes.slice(0, -1).reverse(), show.shapes[0]];
    const stops = [shape(names[0])];
    for (const name of names.slice(1)) {
      const from = stops.at(-1), free = shape(name).slice(), to = new Array(N);
      const r = rng(name.length * 977 + stops.length), order = from.map((_, i) => [r(), i]).sort((a, b) => a[0] - b[0]);
      for (const [, i] of order) {
        let best = 0, d = Infinity;
        for (let j = 0; j < free.length; j++) { const e = (free[j][0] - from[i][0]) ** 2 + (free[j][1] - from[i][1]) ** 2; if (e < d) { d = e; best = j; } }
        to[i] = free[best]; free[best] = free.at(-1); free.pop();
      }
      stops.push(to);
    }
    plans.set(show.id, stops);
    return stops;
  }

  // ---------- picture ----------
  // From the press box: the far side is smaller and higher up
  const project = (x, y) => { const z = 1 / (1 + y * .0135), k = 14.6 * z; return [W / 2 + (x - 50) * k, 690 - y * 15.2 * z, k]; };
  let field = null;
  function drawField() {
    field = document.createElement('canvas'); field.width = W; field.height = H;
    const g = field.getContext('2d'), r = rng(7);
    g.fillStyle = '#07080d'; g.fillRect(0, 0, W, H);
    for (let i = 0; i < 2600; i++) {                         // the crowd
      const y = r() * 205, c = r();
      g.fillStyle = c < .25 ? '#5d4c22' : c < .5 ? '#3b3b46' : c < .6 ? '#7c7466' : '#1b1c25';
      g.globalAlpha = .35 + .5 * y / 205; g.fillRect(r() * W, y, 3, 4);
    }
    g.globalAlpha = 1;
    const quad = (x0, y0, x1, y1, fill) => {
      g.beginPath(); [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].forEach(([x, y], i) => { const p = project(x, y); i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); });
      g.closePath(); g.fillStyle = fill; g.fill();
    };
    quad(-40, -6, 140, 62, '#123017');
    for (let i = -10; i < 110; i += 10) quad(i, 0, i + 10, 53.3, i < 0 || i >= 100 ? '#2b2414' : i / 10 % 2 ? '#1c4a24' : '#20552a');
    for (let i = 0; i <= 100; i += 5) quad(i - .12, 0, i + .12, 53.3, 'rgba(235,240,235,.55)');
    quad(-10, -.5, 110, 0, '#cfd6cf'); quad(-10, 53.3, 110, 53.9, '#aab0aa');
    for (let i = 1; i < 100; i++) { quad(i - .1, 20, i + .1, 21, 'rgba(235,240,235,.4)'); quad(i - .1, 32.5, i + .1, 33.5, 'rgba(235,240,235,.4)'); }
    g.textAlign = 'center'; g.fillStyle = 'rgba(235,240,235,.6)';
    for (let i = 10; i < 100; i += 10) for (const y of [7, 44]) {
      const p = project(i, y); g.font = `800 ${p[2] * 2.9}px Inter, sans-serif`; g.fillText(String(50 - Math.abs(50 - i)), p[0], p[1]);
    }
  }
  const person = (() => {
    const c = document.createElement('canvas'), g = c.getContext('2d'); c.width = 24; c.height = 48;
    g.fillStyle = 'rgba(0,0,0,.35)'; g.beginPath(); g.ellipse(12, 45, 10, 3, 0, 0, 7); g.fill();
    g.fillStyle = '#0c0c0f'; g.fillRect(7, 28, 4, 17); g.fillRect(13, 28, 4, 17); g.fillRect(5, 14, 14, 16);
    g.fillStyle = '#e8be5f'; g.beginPath(); g.moveTo(5, 14); g.lineTo(9, 14); g.lineTo(19, 27); g.lineTo(19, 30); g.lineTo(16, 30); g.fill();
    g.fillStyle = '#d9a37a'; g.fillRect(9, 9, 6, 5);
    g.fillStyle = '#111'; g.fillRect(8, 4, 8, 6); g.fillStyle = '#fff'; g.fillRect(10, 0, 4, 5);
    g.fillStyle = '#f4d98a'; g.fillRect(1, 17, 5, 5);
    return c;
  })();
  const spots = new Map();
  function spot(hue) {                                       // one coloured spotlight pool, kept
    if (!spots.has(hue)) {
      const c = document.createElement('canvas'), g = c.getContext('2d'); c.width = c.height = 128;
      const f = g.createRadialGradient(64, 64, 0, 64, 64, 64);
      f.addColorStop(0, `hsla(${hue},100%,60%,1)`); f.addColorStop(.5, `hsla(${hue},100%,52%,.55)`); f.addColorStop(1, `hsla(${hue},95%,50%,0)`);
      g.fillStyle = f; g.fillRect(0, 0, 128, 128); spots.set(hue, c);
    }
    return spots.get(hue);
  }
  function draw(g, show, t, w = W, h = H, near = 1) {
    if (!field) drawField();
    const stops = plan(show), k = Math.min(stops.length - 2, Math.floor(t / STEP)), in_ = t - k * STEP;
    const go = ease(Math.min(1, Math.max(0, (in_ - HOLD) / MOVE))), a = stops[Math.max(0, k)], b = stops[k + 1];
    const zoom = near * (1.04 + .05 * Math.sin(t / 9)), pan = 26 * Math.sin(t / 13);
    g.save();
    g.scale(w / W, h / H);
    g.translate(W / 2 + pan, H * .56); g.scale(zoom, zoom); g.translate(-W / 2, -H * .56);
    g.drawImage(field, 0, 0);
    // Spotlights: each move brings the next colour, and they sweep along the sides
    g.globalCompositeOperation = 'screen';
    const hue = show.hues[Math.max(0, k) % show.hues.length], next = show.hues[(k + 1) % show.hues.length];
    const beat = .75 + .25 * Math.exp(-(t * BPM / 60 % 1) * 4);
    for (const [hu, al] of [[hue, 1 - go], [next, go]]) {
      if (al < .01) continue;
      g.globalAlpha = al * beat; const s = spot(hu);
      g.drawImage(s, -420 + 120 * Math.sin(t / 2.3), 60, 800, 800); g.drawImage(s, 900 + 120 * Math.cos(t / 2.7), 60, 800, 800);
      g.globalAlpha = al * .8; g.drawImage(s, 200, -260, 880, 460);
    }
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1;
    const ppl = a.map((p, i) => [p[0] + (b[i][0] - p[0]) * go, p[1] + (b[i][1] - p[1]) * go]).sort((p, q) => q[1] - p[1]);
    const moving = go > 0 && go < 1, step = t * BPM / 60 * Math.PI;
    ppl.forEach(([x, y], i) => {
      const [px, py, z] = project(x, y), s = z * 1.85;
      g.drawImage(person, px - s * .5, py - s * 1.95 - (moving ? Math.abs(Math.sin(step + (i & 1) * .2)) * z * .22 : 0), s, s * 2);
    });
    g.restore();
  }

  // ---------- drums ----------
  // What's hit when, as [seconds, drum, how hard]. The lights and the sound are both made from this.
  function drums(show) {
    const beat = 60 / BPM, out = [], r = rng(show.id.length * 31);
    for (let i = 0; i * beat < show.duration; i++) {
      const t = i * beat, bar = Math.floor(i / 4) % 4, soft = Math.floor(t / STEP) % 3 === 2 ? .6 : 1;
      if (i % 2 === 0 || bar === 3) out.push([t, 'bass', soft]);
      if (i % 2) out.push([t, 'snare', .9 * soft]);
      if (i % 4 === 0 && bar === 0) out.push([t, 'cymbal', .8 * soft]);
      for (let k = 1; k < 4; k++) if (r() < (bar === 3 ? .85 : .45)) out.push([t + k * beat / 4, 'snare', (.25 + .3 * r()) * soft]);
    }
    return out;
  }
  // (levels, hits) 100 times a second, as lightmap.py works out from a real recording
  const maps = new Map();
  function soundMap(show) {
    if (!maps.has(show.id)) {
      const hz = FACTS.lights.soundHz, n = Math.floor(show.duration * hz), lv = new Float32Array(n), hit = new Float32Array(n);
      for (const [t, d, v] of drums(show)) {
        const i = Math.min(n - 1, Math.round(t * hz));
        lv[i] = Math.max(lv[i], v * (d === 'bass' ? 1 : d === 'cymbal' ? .95 : .7)); if (d === 'bass') hit[i] = Math.max(hit[i], v);
      }
      const fall = (a, s) => { const keep = Math.exp(-1 / (hz * s)); let now = 0; return Uint8Array.from(a, x => 255 * (now = Math.max(x, now * keep)) + .5); };
      maps.set(show.id, { levels: fall(lv, .16), hits: fall(hit, .13) });
    }
    return maps.get(show.id);
  }
  return { LIST, W, H, draw, drums, soundMap, byId: id => LIST.find(s => s.id === id) };
})();

// Turns a <canvas> into something the app can use as its <video>
function fakeVideo(el) {
  let show = null, at = 0, paused = true, ended = false, last = 0, drawnAt = -1;
  const g = el.getContext('2d', { alpha: false });
  const say = e => setTimeout(() => el.dispatchEvent(new Event(e)));
  const paint = () => { if (show) { SHOWS.draw(g, show, at); drawnAt = at; } };
  const tick = now => {
    requestAnimationFrame(tick);
    const dt = Math.min(.25, (now - last) / 1000); last = now;
    if (!show || paused || ended || el.held) return;
    at += dt;
    if (at >= show.duration) { at = show.duration; ended = true; paused = true; paint(); say('ended'); return; }
    if (at - drawnAt > 1 / 32 || at < drawnAt) paint();
  };
  requestAnimationFrame(tick);
  const load = url => {
    show = SHOWS.byId(String(url).replace(/^show:/, '')) || null; at = 0; ended = false; paused = true;
    if (show) paint(); else if (url) say('error');
  };
  const removeAttribute = el.removeAttribute.bind(el);
  Object.defineProperties(el, {
    src: { get: () => el.getAttribute('src') || '', set: v => { el.setAttribute('src', v); load(v); } },
    currentTime: { get: () => at, set: v => { if (!show) return; at = Math.max(0, Math.min(show.duration - .05, +v || 0)); ended = false; paint(); say('seeked'); } },
    duration: { get: () => show ? show.duration : NaN }, paused: { get: () => paused }, ended: { get: () => ended },
    readyState: { get: () => show ? 4 : 0 }, show: { get: () => show },
  });
  el.removeAttribute = n => { removeAttribute(n); if (n === 'src') { const had = show; load(''); if (had) say('emptied'); } };
  el.load = () => {};
  el.play = () => { if (!show) return Promise.reject(new Error('no video')); if (paused) { paused = false; say('playing'); } return Promise.resolve(); };
  el.pause = () => { if (!paused) { paused = true; say('pause'); } };
}
fakeVideo(document.getElementById('vid'));
