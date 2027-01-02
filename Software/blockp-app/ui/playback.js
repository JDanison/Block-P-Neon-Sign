'use strict';
// Block P sign app, part 2 of 7: Playback on the sign's own screen: videos, photo slideshows and the idle screen.
// All parts share one scope, loaded in order by index.html (see core.js).

// ---------- playback (sign screen only) ----------
const vid = $('#vid'), idleVid = $('#idleVid'), idleImg = $('#idleImg'), photos = [$('#photoA'), $('#photoB')];
let loadedSerial = -1, photoFlip = 0, slide = { timer: null, left: 0, start: 0, index: -1 }, idleKey = null;

function applyPlayback() {
  if (!SCREEN) return;
  const p = app.state.player, item = currentItem();
  if (p.serial !== loadedSerial) { loadedSerial = p.serial; load(item); }
  if (!item && idleKey !== idleWanted().key) showIdle();
  if (item?.kind === 'video') { if (p.paused || app.state.sleeping) vid.pause(); else vid.play().catch(() => {}); }
  if (item?.kind === 'photo') { if (p.paused || app.state.sleeping) pauseSlide(); else resumeSlide(); }
  if (!item) { if (app.state.sleeping) idleVid.pause(); else if (idleVid.classList.contains('show')) idleVid.play().catch(() => {}); }
  $('#idleClock').classList.toggle('show', !item && S().playback.idle_clock);
}

function load(item) {
  clearTimeout(slide.timer); slide.timer = null;
  if (!item) {
    vid.classList.remove('show'); vid.pause(); vid.removeAttribute('src'); vid.load();
    photos.forEach(p => p.classList.remove('show'));
    showIdle();
    return;
  }
  if (item.kind === 'video') {
    photos.forEach(p => p.classList.remove('show'));
    vid.src = item.url;
    vid.play().catch(() => {});
    caption(item);
  } else {
    vid.classList.remove('show'); vid.pause(); vid.removeAttribute('src');
    showPhoto(item);
  }
}

// Which idle screen to show, and the file for it: none when it's turned off. One that was deleted or won't
// play falls back to the band formation, and that to its still picture, so there's always something to show.
const idleBroken = new Set();                    // files that wouldn't load; tried again when the sign's server restarts
function idleWanted() {
  const all = app.state.idle_screens, pb = S().playback;
  if (!pb.idle_on) return { key: 'off', url: null, video: false };
  const file = s => (pb.idle_style === 'animated' && s.video) || s.image;
  const main = all[0], pick = all.find(s => s.id === pb.idle_screen);
  const s = pick && !idleBroken.has(file(pick)) ? pick : main;
  const url = idleBroken.has(file(s)) ? s.image : file(s);
  return { key: url, url, video: url === s.video };
}
function showIdle() {
  const w = idleWanted();
  idleKey = w.key;
  if (!w.url) {
    idleVid.classList.remove('show'); idleImg.classList.remove('show'); idleVid.pause();
  } else if (w.video) {
    if (idleVid.getAttribute('src') !== w.url || idleVid.error) idleVid.src = w.url;
    if (!app.state.sleeping) idleVid.play().catch(() => {});
    idleVid.classList.add('show'); idleImg.classList.remove('show');
  } else {
    if (idleImg.getAttribute('src') !== w.url || (idleImg.complete && !idleImg.naturalWidth)) idleImg.src = w.url;
    idleImg.classList.add('show'); idleVid.classList.remove('show'); idleVid.pause();
  }
}
function idleFailed(url) {
  if (!url || idleBroken.has(url)) return;
  idleBroken.add(url);
  if (app.state && !currentItem()) showIdle();
}
// Night mode switches the HDMI output off, which can hide the page; when it's visible again,
// re-apply playback so the video or idle loop picks up where it should
document.addEventListener('visibilitychange', () => { if (!document.hidden && app.state) applyPlayback(); });
for (const el of [idleVid, idleImg]) el.addEventListener('error', () => idleFailed(el.getAttribute('src')));

vid.addEventListener('playing', () => {
  vid.classList.add('show');
  idleVid.classList.remove('show'); idleImg.classList.remove('show'); idleVid.pause();
});
// A video (playlist or animated idle loop) is on screen and moving: the LED previews throttle
// themselves to protect its frames. Re-ask the server for the right preview rate when that changes.
function videoBusy() {
  return [vid, idleVid].some(v => v.classList.contains('show') && !v.paused && !v.ended);
}
if (SCREEN) for (const v of [vid, idleVid]) for (const e of ['playing', 'pause', 'ended', 'emptied'])
  v.addEventListener(e, () => syncLightWatch());
// Where the video is: once a second for the phones' progress bars, and at once when it starts, stops or
// jumps, so lights that follow it stay with it. The server keeps time in between; nothing runs here.
function reportProgress() {
  if (currentItem()?.kind !== 'video' || !vid.duration || app.state.player.serial !== loadedSerial) return;
  app.progress = { position: vid.currentTime, duration: vid.duration };
  cmd('progress', { ...app.progress, serial: loadedSerial, moving: !vid.paused && !vid.ended && vid.readyState > 2 });
}
if (SCREEN) for (const e of ['playing', 'pause', 'seeked', 'waiting']) vid.addEventListener(e, reportProgress);
vid.addEventListener('ended', () => cmd('ended', { index: app.state.player.index }));
vid.addEventListener('error', () => {
  if (!vid.getAttribute('src')) return;
  toast('This video could not be played');
  cmd('ended', { index: app.state.player.index, error: true });
});

function showPhoto(item) {
  const el = photos[photoFlip], other = photos[1 - photoFlip];
  photoFlip = 1 - photoFlip;
  const img = new Image();
  const serial = app.state.player.serial;
  img.onload = () => {
    if (app.state.player.serial !== serial) return;   // stopped or changed while it loaded: don't show it
    el._img = img;                                // kept for the frozen-frost snapshot
    el.style.backgroundImage = `url("${item.url}")`;
    const kb = S().playback.ken_burns, secs = S().playback.slide_seconds;
    el.classList.remove('kb');
    if (kb) {
      const r = (a, b) => (a + Math.random() * (b - a)).toFixed(3);
      el.style.setProperty('--kb-s0', r(1.0, 1.04)); el.style.setProperty('--kb-s1', r(1.1, 1.15));
      el.style.setProperty('--kb-x0', r(-2, 2) + '%'); el.style.setProperty('--kb-x1', r(-2, 2) + '%');
      el.style.setProperty('--kb-y0', r(-2, 2) + '%'); el.style.setProperty('--kb-y1', r(-2, 2) + '%');
      el.style.setProperty('--kb-dur', (secs + 2) + 's');
      void el.offsetWidth;
      el.classList.add('kb');
    }
    el.classList.add('show'); other.classList.remove('show');
    idleVid.classList.remove('show'); idleImg.classList.remove('show'); idleVid.pause();
    slide = { timer: null, left: secs * 1000, start: 0, index: app.state.player.index };
    if (!app.state.player.paused && !app.state.sleeping) resumeSlide();
  };
  img.onerror = () => { if (app.state.player.serial === serial) cmd('ended', { index: app.state.player.index, error: true }); };
  img.src = item.url;
}
function resumeSlide() {
  if (slide.timer || slide.left <= 0) return;
  slide.start = performance.now();
  slide.timer = setTimeout(() => { slide.timer = null; slide.left = 0; cmd('ended', { index: slide.index }); }, slide.left);
}
function pauseSlide() {
  if (!slide.timer) return;
  clearTimeout(slide.timer); slide.timer = null;
  slide.left -= performance.now() - slide.start;
}

let capTimer;
function caption(item) {
  if (!S().playback.show_titles) return;
  const c = $('#caption');
  $('.yr', c).textContent = item.year || '';
  $('.tt', c).textContent = item.title;
  c.classList.add('show');
  clearTimeout(capTimer);
  capTimer = setTimeout(() => c.classList.remove('show'), 5000);
}

if (SCREEN) setInterval(() => {
  const item = currentItem();
  if (item?.kind === 'video') {
    reportProgress();
  } else if (item?.kind === 'photo') {
    const total = S().playback.slide_seconds;
    const left = slide.timer ? slide.left - (performance.now() - slide.start) : slide.left;
    app.progress = { position: total - left / 1000, duration: total };
  }
  updateNow();
}, 1000);
// Pixel shift (see app.css): pick a new spot within 8 px every 4 minutes
function pixelShift() {
  const r = () => (Math.random() * 16 - 8).toFixed(1);
  const x = r(), y = r();
  $('#idleVid').style.transform = $('#idleImg').style.transform = `scale(1.02) translate(${x}px, ${y}px)`;
  $('#idleClock').style.transform = `translate(${x}px, ${y}px)`;
}
if (SCREEN) setInterval(pixelShift, 4 * 60 * 1000);
setInterval(() => {
  $('#idleClock').textContent = clock();
  $$('.js-clock').forEach(e => e.textContent = clock());
}, 1000);
