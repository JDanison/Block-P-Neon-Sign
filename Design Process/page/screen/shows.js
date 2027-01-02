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
  let field = null, lens = null;
  const paper = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; };
  function drawField() {
    let g; const r = rng(7); [field, g] = paper(W, H);
    const sky = g.createLinearGradient(0, 0, 0, 215); sky.addColorStop(0, '#05060b'); sky.addColorStop(1, '#10131d');
    g.fillStyle = sky; g.fillRect(0, 0, W, H);
    for (let i = 0; i < 5200; i++) {                         // the crowd, tier by tier, with a phone light here and there
      const y = 26 + r() * 172, c = r(), lit = c > .985;
      g.fillStyle = lit ? '#fff4d8' : c < .22 ? '#8a7344' : c < .5 ? '#3d4150' : c < .58 ? '#8d8a86' : '#1d212d';
      g.globalAlpha = lit ? .9 : (.16 + .42 * y / 200) * (Math.floor(y / 29) % 2 ? 1 : .72); g.beginPath(); g.arc(r() * W, y, lit ? 1.3 : 1.2 + y / 190, 0, 7); g.fill();
    }
    g.globalAlpha = 1;
    const quad = (x0, y0, x1, y1, fill) => {
      g.beginPath(); [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].forEach(([x, y], i) => { const p = project(x, y); i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); });
      g.closePath(); g.fillStyle = fill; g.fill();
    };
    quad(-60, -6, 160, 62, '#0c1d14');
    for (let i = -10; i < 110; i += 5) quad(i, 0, i + 5.05, 53.3, i < 0 || i >= 100 ? '#1d1a12' : i / 5 % 2 ? '#123322' : '#163b28');
    for (let i = 0; i <= 100; i += 5) quad(i - .09, 0, i + .09, 53.3, `rgba(226,234,228,${i % 10 ? .24 : .42})`);
    quad(-10, -.4, 110, 0, '#aab3ac'); quad(-10, 53.3, 110, 53.8, '#8d958f');
    for (let i = 1; i < 100; i++) { quad(i - .08, 20, i + .08, 20.8, 'rgba(226,234,228,.28)'); quad(i - .08, 32.5, i + .08, 33.3, 'rgba(226,234,228,.28)'); }
    g.textAlign = 'center'; g.fillStyle = 'rgba(226,234,228,.34)';
    for (let i = 10; i < 100; i += 10) for (const y of [7, 44]) {
      const p = project(i, y); g.font = `700 ${p[2] * 2.5}px Inter, sans-serif`; g.fillText(String(50 - Math.abs(50 - i)), p[0], p[1]);
    }
    // The floodlights: a pool of light on the middle of the field, and the glare of each bank of lamps
    const glow = (x, y, w, h, c) => { g.save(); g.translate(x, y); g.scale(w, h); const f = g.createRadialGradient(0, 0, 0, 0, 0, 1); f.addColorStop(0, `rgba(${c},1)`); f.addColorStop(.35, `rgba(${c},.36)`); f.addColorStop(1, `rgba(${c},0)`); g.fillStyle = f; g.fillRect(-1, -1, 2, 2); g.restore(); };
    g.globalCompositeOperation = 'screen';
    g.globalAlpha = .2; glow(W / 2, 440, 760, 330, '214,232,214');
    for (const x of [150, 430, 850, 1130]) {
      g.globalAlpha = .34; glow(x, 30, 210, 120, '196,214,255');
      g.globalAlpha = .95; for (let i = 0; i < 7; i++) glow(x - 39 + i * 13, 26, 9, 9, '250,250,255');
    }
    // What the lens does: darker towards the corners
    [lens, g] = paper(W / 4, H / 4);
    const v = g.createRadialGradient(W / 8, H / 7, H / 11, W / 8, H / 7, W / 6.4); v.addColorStop(0, 'rgba(2,3,8,0)'); v.addColorStop(1, 'rgba(2,3,8,.74)');
    g.fillStyle = v; g.fillRect(0, 0, W, H);
  }
  // One marcher, drawn large and shrunk: black uniform, gold sash and cuffs, white plume, a horn that catches the light
  const person = (() => {
    const [big, g] = paper(96, 192), part = (c, ...p) => { g.fillStyle = c; g.beginPath(); g.moveTo(p[0], p[1]); for (let i = 2; i < p.length; i += 2) g.lineTo(p[i], p[i + 1]); g.closePath(); g.fill(); };
    const pill = (c, x, y, w, h, r) => { g.fillStyle = c; g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.fill(); };
    const ground = g.createRadialGradient(0, 0, 0, 0, 0, 1); ground.addColorStop(0, 'rgba(0,0,0,.6)'); ground.addColorStop(1, 'rgba(0,0,0,0)');
    g.save(); g.translate(50, 180); g.scale(44, 11); g.fillStyle = ground; g.fillRect(-1, -1, 2, 2); g.restore();
    pill('#08080b', 31, 104, 15, 76, 5); pill('#08080b', 50, 104, 15, 76, 5); pill('#e9e6df', 30, 172, 17, 9, 4); pill('#e9e6df', 49, 172, 17, 9, 4);
    pill('#15151b', 25, 52, 46, 66, 13); pill('#3a3a46', 27, 53, 42, 9, 4.5); pill('#101016', 17, 58, 13, 42, 6); pill('#101016', 66, 58, 13, 42, 6);
    part('#d6b264', 29, 58, 41, 54, 69, 104, 69, 116, 60, 116);
    pill('#d6b264', 17, 90, 13, 8, 3); pill('#d6b264', 66, 90, 13, 8, 3);
    pill('#c99873', 37, 32, 22, 20, 9); pill('#0b0b0f', 34, 14, 28, 23, 5); pill('#d6b264', 34, 30, 28, 4, 2); pill('#f6f4ee', 43, 0, 10, 20, 5);
    const horn = g.createLinearGradient(0, 62, 0, 84); horn.addColorStop(0, '#fff0bf'); horn.addColorStop(1, '#a87c2c'); pill(horn, 6, 64, 30, 15, 7);
    const [c, q] = paper(48, 96); q.imageSmoothingQuality = 'high'; q.drawImage(big, 0, 0, 48, 96);
    return c;
  })();
  const spots = new Map();
  function spot(hue) {                                       // one coloured spotlight pool, kept
    if (!spots.has(hue)) {
      const [c, g] = paper(128, 128), f = g.createRadialGradient(64, 64, 0, 64, 64, 64);
      for (const [at, a] of [[0, 1], [.25, .8], [.5, .42], [.75, .12], [1, 0]]) f.addColorStop(at, `hsla(${hue},92%,55%,${a})`);
      g.fillStyle = f; g.fillRect(0, 0, 128, 128); spots.set(hue, c);
    }
    return spots.get(hue);
  }
  const moment = (show, t) => { const stops = plan(show), k = Math.max(0, Math.min(stops.length - 2, Math.floor(t / STEP))); return [stops, k, ease(Math.min(1, Math.max(0, (t - k * STEP - HOLD) / MOVE)))]; };
  // The field and its lights, without the band
  function scene(g, show, t, w, h, near) {
    if (!field) drawField();
    const [, k, go] = moment(show, t), zoom = near * (1.04 + .05 * Math.sin(t / 9)), pan = 26 * Math.sin(t / 13);
    g.scale(w / W, h / H);
    g.translate(W / 2 + pan, H * .56); g.scale(zoom, zoom); g.translate(-W / 2, -H * .56);
    g.drawImage(field, 0, 0);
    // Spotlights: each move brings the next colour, and they sweep along the sides
    g.globalCompositeOperation = 'screen';
    const beat = .8 + .2 * Math.exp(-(t * BPM / 60 % 1) * 4);
    const hue = i => spot(show.hues[i % show.hues.length]);
    for (const [i, al] of [[k, 1 - go], [k + 1, go]]) {
      if (al < .01) continue;
      const side = hue(i), ends = hue(i + 1);                // one colour from the sides, another from behind and in front
      g.globalAlpha = al * beat; g.drawImage(side, -430 + 90 * Math.sin(t / 2.3), 0, 900, 900); g.drawImage(side, 810 + 90 * Math.cos(t / 2.7), 0, 900, 900);
      g.globalAlpha = al * .85; g.drawImage(ends, 40, -250, 1200, 480); g.drawImage(ends, 40, 480, 1200, 480);
    }
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1;
  }
  function draw(g, show, t, w = W, h = H, near = 1) {
    const [stops, k, go] = moment(show, t), a = stops[k], b = stops[k + 1];
    g.save();
    scene(g, show, t, w, h, near);
    const ppl = a.map((p, i) => [p[0] + (b[i][0] - p[0]) * go, p[1] + (b[i][1] - p[1]) * go]).sort((p, q) => q[1] - p[1]);
    const moving = go > 0 && go < 1, step = t * BPM / 60 * Math.PI;
    ppl.forEach(([x, y], i) => {
      const [px, py, z] = project(x, y), s = z * 1.85;
      g.drawImage(person, px - s * .5, py - s * 1.95 - (moving ? Math.abs(Math.sin(step + (i & 1) * .2)) * z * .22 : 0), s, s * 2);
    });
    g.restore();
    g.drawImage(lens, 0, 0, w, h);
  }
  // A glance at the picture, for the lights: reading the large one back from the graphics chip would make it stutter
  function glance(g, show, t, w, h) { g.save(); scene(g, show, t, w, h, 1); g.restore(); }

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
  return { LIST, W, H, draw, glance, drums, soundMap, byId: id => LIST.find(s => s.id === id) };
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
