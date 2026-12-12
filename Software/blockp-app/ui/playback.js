'use strict';
// Block P sign app, part 2 of 7: Playback on the sign's own screen: videos, photo slideshows and the idle screen.
// All parts share one scope, loaded in order by index.html (see core.js).

// ---------- playback (sign screen only) ----------
const vid = $('#vid'), idleVid = $('#idleVid'), idleImg = $('#idleImg'), photos = [$('#photoA'), $('#photoB')];
let loadedSerial = -1, photoFlip = 0, slide = { timer: null, left: 0, start: 0, index: -1 }, idleStyle = null;

function applyPlayback() {
  if (!SCREEN) return;
  const p = app.state.player, item = currentItem();
  if (p.serial !== loadedSerial) { loadedSerial = p.serial; load(item); }
  if (!item && idleStyle !== S().playback.idle_style) showIdle();
  if (item?.kind === 'video') { if (p.paused || app.state.sleeping) vid.pause(); else vid.play().catch(() => {}); }
  if (item?.kind === 'photo') { if (p.paused || app.state.sleeping) pauseSlide(); else resumeSlide(); }
  if (!item) { if (app.state.sleeping) idleVid.pause(); else if (idleStyle === 'animated') idleVid.play().catch(() => {}); }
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

function showIdle() {
  idleStyle = S().playback.idle_style;
  if (idleStyle === 'animated') {
    if (!idleVid.src.endsWith('/idle.mp4')) idleVid.src = '/idle.mp4';
    idleVid.play().catch(() => {});
    idleVid.classList.add('show'); idleImg.classList.remove('show');
  } else {
    idleImg.src = '/idle.png';
    idleImg.classList.add('show'); idleVid.classList.remove('show'); idleVid.pause();
  }
}
// Night mode switches the HDMI output off, which can hide the page; when it's visible again,
// re-apply playback so the video or idle loop picks up where it should
document.addEventListener('visibilitychange', () => { if (!document.hidden && app.state) applyPlayback(); });
idleVid.addEventListener('error', () => { idleStyle = 'still'; idleImg.src = '/idle.png'; idleImg.classList.add('show'); });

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
  if (item?.kind === 'video' && vid.duration) {
    app.progress = { position: vid.currentTime, duration: vid.duration };
    cmd('progress', app.progress);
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
