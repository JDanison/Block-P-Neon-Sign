'use strict';
// The sign's light effects: the same sums as render() and pattern() in Software/blockp-app/lights.py.
// Design Process/tests/test_screen.py runs both side by side, so a change there that isn't made here is caught.
class SimLights {
  constructor(source, random = Math.random) {
    const F = this.F = FACTS.lights;
    this.source = source; this.random = random;
    this.seed = Array.from({ length: F.n }, () => random());
    this.rate = this.seed.map(s => .3 + s * .5);
    this.sparks = new Array(F.n).fill(0);
    this.phase = 0; this.speed = null; this.bright = null; this.level = 0; this.live = 0;
    this.look = null; this.fadeFrom = null; this.fadeT = 1; this.test = null;
    this.colors = this.all([0, 0, 0]); this.zones = this.seenLast = this.aim = null;
    this.mix = Array.from({ length: 256 }, (_, i) => (i / 255) ** F.gamma);
    this.lev = Array.from({ length: 256 }, (_, i) => 255 * (i / 255) ** 1.4);
  }
  all(c) { return new Array(this.F.n).fill(c); }
  startTest(kind) {
    if (!(kind in this.F.tests)) kind = null;
    if (!kind && !this.test) return;
    this.fadeFrom = this.colors; this.fadeT = 0;
    this.test = kind ? { kind, t: 0 } : null;
  }
  testStatus() {
    const t = this.test;
    if (!t) return null;
    const out = { kind: t.kind, left: +Math.max(0, this.F.tests[t.kind] - t.t).toFixed(1) };
    if (t.kind === 'sections') out.section = Math.floor(t.t / 1.5) % this.F.sectionCount + 1;
    return out;
  }
  testFrame(dt) {
    const t = this.test, F = this.F;
    t.t += dt;
    if (t.t >= F.tests[t.kind]) { this.startTest(null); this.onStatus?.(); return null; }
    if (t.kind === 'white') return [this.all([255, 255, 255]), 1];
    const cur = Math.floor(t.t / 1.5) % F.sectionCount, first = F.sections.indexOf(cur);
    return [F.sections.map((s, i) => s !== cur ? [0, 0, 0] : i === first ? [255, 255, 255] : F.colors.gold), .6];
  }
  color(st) {
    const c = st.color ?? 'gold';
    return this.F.colors[c] || (c[0] === '#' ? [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)) : this.F.colors.gold);
  }
  ledColour(r, g, b) {
    const top = Math.max(r, g, b);
    if (!top) return [0, 0, 0];
    const k = 255 / top, f = v => this.lev[top] * this.mix[Math.min(255, Math.floor(v * k))];
    return [f(r), f(g), f(b)];
  }
  pattern(mode, rgb, dt) {
    const n = this.F.n, p = this.phase, [r, g, b] = rgb, TAU = 2 * Math.PI, of = v => [r * v, g * v, b * v];
    const each = f => Array.from({ length: n }, (_, i) => f(i)), mod = (a, m) => (a % m + m) % m;
    switch (mode) {
      case 'breathe': return this.all(of(.2 + .8 * (.5 - .5 * Math.cos(TAU * p / 4))));
      case 'shimmer': return each(i => of(.55 + .45 * (.5 + .5 * Math.sin(TAU * (p * this.rate[i] + this.seed[i] * 7)))));
      case 'chase': {
        const head = mod(p * n / 3, n);
        return each(i => {
          let v = Math.max(.06, Math.exp(-mod(head - i, n) / 6));
          const ahead = mod(i - head, n);
          if (ahead < 1.5) v = Math.max(v, .06 + .94 * (1 - ahead / 1.5));
          return of(v);
        });
      }
      case 'wave': return each(i => of(.15 + .85 * (.5 + .5 * Math.sin(TAU * (2 * i / n - p / 2)))));
      case 'sparkle': {
        const chance = .6 * this.speed * dt, keep = Math.exp(-3.84 * this.speed * dt), sp = this.sparks;
        for (let i = 0; i < n; i++) { if (this.random() < chance) sp[i] = 1; sp[i] *= keep; }
        return sp.map(s => of(.18 + .82 * s));
      }
      case 'march': { const step = Math.floor(p * 2); return each(i => Math.floor((i + step) / 4) % 2 === 0 ? rgb : [60, 60, 60]); }
      case 'rainbow': return each(i => {
        const h = (i / n + p / 8) % 1 * 6, f = h - Math.floor(h), q = 255 * (1 - f), t = 255 * f;
        return [[255, t, 0], [q, 255, 0], [0, 255, t], [0, q, 255], [t, 0, 255], [255, 0, q]][Math.floor(h) % 6];
      });
      case 'sound': return this.sound(rgb, dt);
      case 'screen': return this.screen(rgb, dt);
      default: return this.all(rgb);
    }
  }
  sound([r, g, b], dt) {
    const F = this.F, heard = this.source.heard();
    this.live = SimLights.ease(this.live, heard ? 1 : 0, dt, .25);
    const rest = F.rest + .08 * Math.sin(2 * Math.PI * this.phase / 6);
    if (!heard) { const v = rest * (1 - this.live) + .1 * this.live; return this.all([r * v, g * v, b * v]); }
    const { levels, hits, now } = heard, reach = Math.min(F.waveLongest, F.waveSeconds / Math.max(this.speed, .01)) * F.soundHz;
    const live = this.live, still = rest * (1 - live), past = [];
    for (let i = now; i > now - Math.floor(reach) - 2; i--) {
      const v = i < 0 ? .1 * live + still : (.1 + .9 * levels[i] / 255) * live + still, w = i < 0 ? 0 : .45 * live * hits[i] / 255;
      past.push([r * v + (255 - r * v) * w, g * v + (255 - g * v) * w, b * v + (255 - b * v) * w]);
    }
    return F.fromSpeakers.map(d => past[Math.floor(d * reach)]);
  }
  screen(rgb, dt) {
    const F = this.F, blend = .12 / Math.max(this.speed, .1), seen = this.source.seen();
    if (!seen) { this.seenLast = null; this.aim = F.ring.map(() => rgb.map(c => c * F.rest)); }
    else if (seen !== this.seenLast) { this.seenLast = seen; this.aim = F.ring.map((_, i) => this.ledColour(seen[3 * i], seen[3 * i + 1], seen[3 * i + 2])); }
    this.zones ??= this.aim;
    const k = 1 - Math.exp(-dt / blend), z = this.zones = this.zones.map((a, i) => a.map((v, c) => v + (this.aim[i][c] - v) * k));
    return F.edgeSpots.map(([i, j, w]) => z[i].map((v, c) => v + (z[j][c] - v) * w));
  }
  static ease(cur, target, dt, tau) { return target + (cur - target) * Math.exp(-dt / tau); }
  render(dt, st) {
    const F = this.F, E = SimLights.ease, mode = st.mode, rgb = this.color(st);
    const speed = Math.max(0, st.speed), bright = Math.max(0, Math.min(100, st.brightness)) / 100;
    this.speed ??= speed; this.bright ??= bright;
    this.speed = E(this.speed, speed, dt, F.ease.speed);
    this.bright = E(this.bright, bright, dt, F.ease.brightness);
    this.level = E(this.level, st.on ? 1 : 0, dt, F.ease.level);
    this.phase += dt * this.speed;
    if (mode !== 'screen') this.zones = null;
    const look = mode + rgb;
    if (look !== this.look) { if (this.look !== null) { this.fadeFrom = this.colors; this.fadeT = 0; } this.look = look; }
    let cols = this.pattern(mode, rgb, dt), k = this.level * this.bright;
    if (this.test) { const t = this.testFrame(dt); if (t) [cols, k] = t; }
    if (this.fadeT < 1) {
      this.fadeT = Math.min(1, this.fadeT + dt / F.crossfade);
      const w = this.fadeT * this.fadeT * (3 - 2 * this.fadeT), from = this.fadeFrom;
      cols = cols.map((c, i) => c.map((v, j) => from[i][j] + (v - from[i][j]) * w));
    }
    this.colors = cols;
    const out = new Uint8Array(3 * F.n);
    if (k < .002) return out;
    const sk = k ** F.gamma, amps = cols.reduce((a, c) => a + c[0] + c[1] + c[2], 0) * sk / 255 * F.ma / 1000;
    const pk = k * (amps > 0 ? Math.min(1, F.budget / amps) : 1) ** (1 / F.gamma);
    cols.forEach((c, i) => { for (let j = 0; j < 3; j++) out[3 * i + j] = Math.floor(c[j] * pk + .5); });
    return out;
  }
}
