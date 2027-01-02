'use strict';
// Block P sign app, part 6 of 7: Settings, the phone (QR) and add pages, and Wi-Fi.
// All parts share one scope, loaded in order by index.html (see core.js).

// ----- settings -----
// Settings is built once (see render) and then patched by updateSettings: toggles, options, times
// and the brightness slider are set in place, and the few groups whose text depends on live system
// info ("parts") are rebuilt only when their text actually changed. Before, every state change and
// every system refresh rebuilt the whole page (~70 ms on the Pi).
const infoItem = (k, v) => `<div class="item"><div class="k">${k}</div><div class="v">${esc(v ?? '—')}</div></div>`;
const SET_PARTS = {
  idle: () => `<div class="item"><img class="idleMini" src="${esc(idleNow().thumb)}" alt=""><div class="k">${esc(idleNow().name)}<small>${S().playback.idle_on ? 'The picture it shows' : 'Hidden while this is off'}</small></div>
      <button class="btn" data-act="idleScreens">${icon('image')}Choose picture</button></div>`,
  sched: () => {
    const evs = S().events.filter(e => e.enabled), next = evs.map(e => nextRun(e)).filter(Boolean).sort((a, b) => a - b)[0];
    return `<div class="item"><div class="k">Scheduled events<small>${evs.length
      ? `${evs.length} on${next ? ` · next ${esc(next.toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit' }))}` : ''}`
      : 'Change the lights, play videos or turn the sign off and on at set times'}</small></div>
      <button class="btn" data-act="schedule">${icon('clock')}Schedule</button></div>`;
  },
  dl: () => `<div class="item"><div class="k">YouTube downloader<small>${esc(app.state.updater.message ||
      'YouTube changes often. If downloads start failing, update this.')}</small></div>
      <div class="v">${esc(app.sys?.ytdlp || '')}</div>
      <button class="btn" data-act="updateDl" ${app.state.updater.status === 'running' ? 'disabled' : ''}>
        ${app.state.updater.status === 'running' ? '<div class="spin" style="width:20px;height:20px"></div>Updating' : `${icon('download')}Update`}</button></div>`,
  backup: () => SCREEN ? `<div class="item"><div class="k">Back up from your phone or computer<small>Open ${esc((app.sys?.hostname || 'blockp') + '.local')}, go to Settings, then Backup. The backup has your settings and video list; restoring it re-downloads any missing videos.</small></div></div>`
    : `<div class="item"><div class="k">Settings and video list<small>A small file. Restoring it puts your settings back and re-downloads any missing videos from their links.</small></div>
        <a class="btn" href="/api/backup" download>${icon('download')}Download backup</a></div>
      <div class="item"><div class="k">All photos<small>Every album as one zip file</small></div>
        <a class="btn" href="/api/photos.zip" download>${icon('image')}Download photos</a></div>
      <div class="item"><div class="k">Restore from a backup<small id="restoreMsg">Choose a blockp-backup file</small></div>
        <label class="btn">${icon('rotate-cw')}Restore<input type="file" id="restoreFile" accept=".json,application/json" hidden></label></div>`,
  net: () => `<button class="item net" data-act="wifi">${icon('wifi')}<div class="k">Wi-Fi</div><div class="v">${esc(app.sys?.wifi || 'Not connected')}</div>${icon('chevron-right')}</button>
    ${infoItem('Address', 'http://' + (app.sys?.hostname || 'blockp') + '.local')}${infoItem('IP address', app.sys?.ip)}`,
  storage: () => {
    const s = app.sys?.storage;
    if (!s) return infoItem('Storage', null);
    const other = Math.max(0, s.total - s.free - s.videos.bytes - s.photos.bytes - s.cache);   // includes the space Linux reserves
    const pct = b => (100 * b / s.total).toFixed(2) + '%';
    const room = s.videos.avg ? Math.floor(Math.max(0, s.free - 1e9) / s.videos.avg) : null;   // keep 1 GB spare
    return `<div class="item storage"><div class="k" style="flex:1">
        <div class="stTop"><b>${fmtBytes(s.free)} free</b><span>of ${fmtBytes(s.total)}</span></div>
        <div class="stBar"><i class="v" style="width:${pct(s.videos.bytes)}"></i><i class="p" style="width:${pct(s.photos.bytes + s.cache)}"></i><i class="o" style="width:${pct(other)}"></i></div>
        <div class="stKey"><span><i class="v"></i>Videos ${fmtBytes(s.videos.bytes)} · ${s.videos.count}</span>
          <span><i class="p"></i>Photos ${fmtBytes(s.photos.bytes + s.cache)} · ${s.photos.count} in ${s.photos.albums} album${s.photos.albums === 1 ? '' : 's'}</span>
          <span><i class="o"></i>System ${fmtBytes(other)}</span></div>
        ${room != null ? `<small>Room for about ${room} more video${room === 1 ? '' : 's'} at your average of ${fmtBytes(s.videos.avg)} each.</small>` : ''}
        ${s.free < 2e9 ? '<small style="color:#ffb020">Space is running low. A bigger SD card would give room for more.</small>' : ''}</div></div>`;
  },
  sys: () => {
    const sys = app.sys;
    return `${infoItem('Temperature', sys?.temp_c != null ? sys.temp_c + ' °C' : null)}
      ${infoItem('Library', sys ? `${sys.videos} videos, ${sys.albums} photo albums` : null)}
      ${infoItem('Running for', sys ? sys.uptime_h + ' hours' : null)}
      ${infoItem('Software', 'Block P ' + app.state.version)}
      ${(app.state.alerts || []).map(a => `<div class="item"><div class="k" style="color:var(--warn,#ffb020)">${icon('thermometer')}${esc(a)}</div></div>`).join('')}
      ${sys?.checks ? `<div class="item"><div class="k">Self-check<small>${Object.entries(sys.checks).map(([k, c]) =>
        `${c.ok ? '✓' : '✗'} ${esc(k)}: ${esc(c.detail)}`).join('<br>')}</small></div></div>` : ''}
      <div class="item"><div class="row">
        <button class="btn" data-power="restart_screen">${icon('refresh-cw')}Restart screen</button>
        <button class="btn" data-power="reboot">${icon('rotate-cw')}Restart sign</button>
        <button class="btn danger" data-power="shutdown">${icon('power')}Shut down</button></div></div>`;
  },
};
const partHtml = {};
function fmtBytes(b) {
  if (!b) return '0 MB';
  return b >= 1e9 ? `${(b / 1e9).toFixed(b >= 1e10 ? 0 : 1)} GB` : `${Math.max(1, Math.round(b / 1e6))} MB`;
}
function setPart(name) {
  const h = SET_PARTS[name]();
  partHtml[name] = h;
  return `<div class="group" data-part="${name}">${h}</div>`;
}
function updateSettings() {
  $$('[data-tog]').forEach(b => b.classList.toggle('on', !!get(b.dataset.tog)));
  $$('[data-seg]').forEach(b => b.classList.toggle('on', String(get(b.dataset.seg)) === b.dataset.v));
  $$('.stepper').forEach(st => {
    const v = $('.v', st), t = String(get($('[data-step]', st).dataset.step));
    if (v.textContent !== t) v.textContent = t;
  });
  const mode = idleMode(), moves = !!idleNow().video;
  $$('[data-idlemode]').forEach(b => {
    b.classList.toggle('on', b.dataset.idlemode === mode);
    b.setAttribute('aria-pressed', b.dataset.idlemode === mode);
    if (b.dataset.idlemode === 'animated') b.disabled = !moves;
  });
  const note = $('#idleNote');
  if (note) note.textContent = mode === 'off' ? (S().playback.idle_clock ? 'A black screen with the time' : 'The screen stays black') : !moves ? 'This picture has no moving version'
    : mode === 'animated' ? 'The picture moves' : 'The picture holds still';
  $('#hsBright')?._set?.(S().display.brightness);
  $$('[data-part]').forEach(g => {
    const name = g.dataset.part, h = SET_PARTS[name]();
    if (h !== partHtml[name]) { partHtml[name] = h; g.innerHTML = h; }
  });
}
function settingsView() {
  const tog = (label, path, sub = '') => `<div class="item"><div class="k">${label}${sub ? `<small>${sub}</small>` : ''}</div>
    <button class="toggle ${get(path) ? 'on' : ''}" data-tog="${path}"></button></div>`;
  const seg = (label, path, opts, sub = '') => `<div class="item"><div class="k">${label}${sub ? `<small>${sub}</small>` : ''}</div>
    <div class="seg">${opts.map(([v, t]) => `<button class="${String(get(path)) === String(v) ? 'on' : ''}" data-seg="${path}" data-v="${v}">${t}</button>`).join('')}</div></div>`;
  const time = (label, path) => `<div class="item"><div class="k">${label}</div><div class="stepper">
    <button data-step="${path}" data-d="-30">−</button><span class="v">${esc(get(path))}</span><button data-step="${path}" data-d="30">+</button></div></div>`;
  return `
    <h3>Display</h3><div class="group">
      <div class="item"><div class="k">Brightness</div><div class="hs" id="hsBright" style="max-width:420px"><div class="fill"></div><div class="lab">${icon('sun')}</div></div></div>
      ${seg('Screen direction', 'screen.rotation', [[180, 'Mounted'], [0, 'Bench']], 'Mounted is upside down to match the sign')}
      ${seg('Close the menu after', 'screen.auto_close', [[10, '10 s'], [15, '15 s'], [30, '30 s'], [0, 'Never']])}
    </div>
    <h3>Idle screen</h3><div class="group">
      <div class="item"><div class="k">When nothing is playing<small id="idleNote"></small></div><div class="seg">${
        [['animated', 'Animated'], ['still', 'Still'], ['off', 'Off']].map(([v, t]) => `<button data-idlemode="${v}">${t}</button>`).join('')}</div></div>
      <div data-part="idle">${partHtml.idle = SET_PARTS.idle()}</div>
      ${tog('Show the time', 'playback.idle_clock')}
    </div>
    <h3>Playback</h3><div class="group">
      ${seg('When the sign starts', 'playback.startup', [['idle', 'Idle'], ['videos', 'Videos'], ['shuffle_videos', 'Shuffle'], ['photos', 'Photos']])}
      ${S().playback.startup === 'shuffle_videos' && shuffleSummary() ? `<p class="hint" style="margin:0 16px 12px">Shuffles ${esc(shuffleSummary())}, as picked under Shuffle in Videos.</p>` : ''}
      ${seg('Each photo shows for', 'playback.slide_seconds', [[5, '5 s'], [8, '8 s'], [12, '12 s'], [20, '20 s']])}
      ${tog('Slow pan and zoom on photos', 'playback.ken_burns')}
      ${tog('Show the title when a video starts', 'playback.show_titles')}
    </div>
    <h3>Night schedule</h3><div class="group">
      ${tog('Turn off at night', 'schedule.enabled', 'The screen and lights go dark, and wake on touch')}
      ${time('Turn off at', 'schedule.off')}${time('Turn on at', 'schedule.on')}
    </div>
    <h3>Schedule</h3>${setPart('sched')}
    <h3>Downloader</h3>${setPart('dl')}
    <h3>Backup</h3>${setPart('backup')}
    <h3>Network</h3>${setPart('net')}
    <h3>Storage</h3>${setPart('storage')}
    <h3>System</h3>${setPart('sys')}
    <h3>About</h3><div class="group"><div class="item"><div class="k"><small style="font-size:15px;line-height:1.5">
      Built for the Purdue “All-American” Marching Band keepsake sign. Inter typeface and Pinyon Script (SIL Open Font License),
      Lucide icons (ISC license). Formation and 1921 drum photos: Wikimedia Commons, public domain.</small></div></div></div>
    <div style="height:20px"></div>`;
}

// ----- idle screens -----
// The page is built once per list of screens; what's picked, and how an upload is going, are patched in
// place, so a file being sent from a phone isn't disturbed by other changes.
const idleNow = () => app.state.idle_screens.find(s => s.id === S().playback.idle_screen) || app.state.idle_screens[0];
// Animated, Still or Off, as it really looks: a picture with no moving version is always Still
const idleMode = () => !S().playback.idle_on ? 'off' : idleNow().video && S().playback.idle_style === 'animated' ? 'animated' : 'still';
const idleTitle = () => S().playback.idle_on ? idleNow().name : 'Off';
// Several idle settings in one message, so no screen ever shows half a change
function setIdle(changes) {
  cmd('settings', { patch: { playback: changes } });
  Object.assign(S().playback, changes);           // at once, as in setSetting
  stateChanged();
}
const idleKeyOf = () => app.state.idle_screens.map(s => s.id).join();
const IDLE_TYPES = 'image/jpeg,image/png,image/webp,video/mp4,video/quicktime,video/webm,.mkv,.mov,.m4v';
app.idleUp = null;                               // share of the file sent so far, while this phone is sending one
function idleView() {
  const card = s => `<div class="card idleCard" data-idle="${s.id}" role="button" tabindex="0"><div class="th" style="background-image:url('${esc(s.thumb)}')"><span class="playing">Picked</span></div>
    <div class="cap"><b>${esc(s.name)}</b><span>${s.video ? 'Moving' : 'Still picture'}</span></div>
    ${s.own ? `<button class="round danger idleDel" data-idledel="${s.id}" aria-label="Delete" title="Delete">${icon('trash-2')}</button>` : ''}</div>`;
  const all = app.state.idle_screens, own = all.filter(s => s.own);
  return `<p class="hint" id="idleHint" style="margin:0 0 18px"></p>
    <div class="grid">${all.filter(s => !s.own).map(card).join('')}</div>
    <h3>Your own</h3>
    ${SCREEN ? `<button class="btn" data-act="idlePhone">${icon('smartphone')}Add from your phone</button>`
    : `<label class="drop" id="idleDrop"><input type="file" id="idleFile" accept="${IDLE_TYPES}" hidden>
      <div class="dropEmpty">${icon('image')}<b>Add a photo or video</b><span>Videos show their first 30 seconds, without sound</span></div></label>`}
    <div id="idleJob" hidden><p class="hint"></p><div class="upBar"><div></div></div></div>
    ${own.length ? `<div class="grid" style="margin-top:18px">${own.map(card).join('')}</div>` : ''}
    <div style="height:20px"></div>`;
}
function updateIdle() {
  const now = idleNow(), job = app.state.idle_job, box = $('#idleJob');
  if (!box) return;
  $$('[data-idle]').forEach(c => c.classList.toggle('on', c.dataset.idle === now.id));
  const { idle_on: on, idle_style: style } = S().playback, hint = $('#idleHint');
  hint.textContent = !on ? 'The idle screen is off. Picking a picture turns it back on.'
    : style === 'still' ? 'Moving ones hold still, because Settings is on Still.' : '';
  hint.hidden = !hint.textContent;
  const sending = app.idleUp !== null, busy = sending || (job && job.status !== 'failed');
  const pct = sending ? app.idleUp : job?.progress || 0;
  box.hidden = !busy && !job;
  $('.hint', box).textContent = sending ? 'Sending it to the sign. Keep this page open…'
    : job?.status === 'receiving' ? 'Another phone is sending an idle screen…'
    : job?.status === 'converting' ? 'Getting it ready for the screen. A video can take a few minutes, and you can close this page.'
    : job?.message || '';
  $('.upBar', box).hidden = !busy;
  $('.upBar div', box).style.width = `${(100 * pct).toFixed(1)}%`;
  $('#idleDrop')?.classList.toggle('off', !!busy);
}
function uploadIdle(file) {
  if (!file || app.idleUp !== null) return;
  const max = file.type.startsWith('image/') ? 60 : 500;      // the server checks too; this saves sending it for nothing
  if (file.size > max * 1048576) return toast(`That file is too big. The most is ${max} MB`);
  const x = new XMLHttpRequest();
  const done = text => { app.idleUp = null; if (text) toast(text); update(); };
  x.open('POST', '/api/idle');
  x.upload.onprogress = e => { if (e.lengthComputable) { app.idleUp = e.loaded / e.total; if (app.view === 'idle') updateIdle(); } };
  x.upload.onload = () => { app.idleUp = null; update(); };   // all sent: the rest is the sign's work
  x.onload = () => { let r = {}; try { r = JSON.parse(x.responseText); } catch { /* not from the sign */ } done(r.ok ? '' : r.error || 'Upload failed. Try again.'); };
  x.onerror = () => done('Upload failed. Try again.');
  app.idleUp = 0;
  updateIdle();
  x.send(file);
}

// ----- phone (QR) and add -----
function phoneView() {
  const host = (app.sys?.hostname || 'blockp') + '.local';
  const [hash, title] = { 'qr-add': ['#add', 'Add from your phone'], 'qr-idle': ['#idle', 'Add an idle screen'] }[app.addKind] || ['', 'Control from your phone'];
  const target = `http://${host}/${hash}`;
  return `<div class="qrWrap"><div class="qr"><img src="/api/qr.svg?u=${encodeURIComponent(target)}" alt="QR code"></div>
    <div class="qrText"><b>${title}</b>
    <p>Point your phone’s camera at the code. Your phone needs to be on the same Wi-Fi as the sign.</p>
    <p>Or type <code>${esc(host)}</code></p>${app.sys?.ip ? `<p style="font-size:15px">If that doesn’t open, use http://${esc(app.sys.ip)}</p>` : ''}</div></div>`;
}
function addView() {
  return `<div class="seg" style="margin-bottom:22px"><button class="${app.addKind !== 'photos' ? 'on' : ''}" data-addk="video">Video link</button>
    <button class="${app.addKind === 'photos' ? 'on' : ''}" data-addk="photos">Photos</button></div>
    ${app.addKind === 'photos' ? `<div class="form"><input type="text" id="album" placeholder="Album name, for example 2024 Season" value="${esc(app.upAlbum || '')}">
      <label class="drop" id="drop"><input type="file" id="files" accept="image/*" multiple hidden>
        <div id="dropIn">${dropHtml()}</div></label>
      <button class="btn gold" data-act="upload">${icon('download')}Upload photos</button>
      <div class="upBar" id="upBar" hidden><div></div></div>
      <div id="upMsg" style="color:var(--text-2)"></div></div>`
    : `<div class="form"><input type="url" id="url" placeholder="YouTube link" value="${esc(app.addForm.url)}">
      <div id="vInfo">${videoInfoHtml()}</div>
      <input type="text" id="vtitle" placeholder="Title, for example 2023 Halftime: Hail Purdue" value="${esc(app.addForm.title)}">
      <div class="row seasonRow"><input type="number" id="vyear" placeholder="Season start year, for example 2022" value="${esc(app.addForm.year ?? '')}">
        <span class="seasonLab" id="vSeason">${esc(seasonLabel(app.addForm.year))}</span></div>
      <div class="seg kindSeg" id="vKind">${kindSegHtml(app.addForm.kind, 'addKindPick')}</div>
      <button class="btn gold" data-act="download">${icon('download')}Download to the sign</button>
      <div style="color:var(--text-2)">Paste a link and the title, season and kind fill in by themselves; change any of them first if you like. The video is saved on the sign, so it plays without the internet.</div></div>`}`;
}

// ----- video details: season and kind -----
// Seasons are named by the year they start (2022 = the 2022-2023 season); the server's meta.py
// guesses them, and the kind (halftime, pregame, other), from the YouTube link.
const KINDS = { halftime: 'Halftime', pregame: 'Pregame', other: 'Other' };
const seasonLabel = y => (y = parseInt(y, 10)) ? `${y}-${y + 1} season` : '';
const kindSegHtml = (cur, act) => Object.entries(KINDS).map(([k, n]) =>
  `<button class="${cur === k ? 'on' : ''}" data-act="${act}" data-v="${k}">${n}</button>`).join('');
app.addForm = { url: '', title: '', year: null, kind: 'other', info: null, status: '', touched: {} };
function videoInfoHtml() {
  const f = app.addForm;
  if (f.status === 'loading') return `<div class="vInfo"><div class="spin" style="width:22px;height:22px"></div><span>Reading the link…</span></div>`;
  if (f.status === 'failed') return `<div class="vInfo"><span>Couldn’t read that link. You can still fill in the details and download it.</span></div>`;
  const i = f.info;
  if (!i) return '';
  const d = i.upload_date ? `${i.upload_date.slice(0, 4)}-${i.upload_date.slice(4, 6)}-${i.upload_date.slice(6, 8)}` : '';
  return `<div class="vInfo">${i.thumbnail ? `<img src="${esc(i.thumbnail)}" alt="" referrerpolicy="no-referrer">` : ''}
    <div><b>${esc(i.title)}</b><span>${esc([i.uploader, d && 'uploaded ' + d, i.duration && fmt(i.duration)].filter(Boolean).join(' · '))}</span>
    ${i.existing ? `<span class="already">${icon('info')}Already on the sign as “${esc(i.existing.title)}”</span>` : ''}</div></div>`;
}
let infoTimer = null, infoFor = '';
function lookupVideo(url) {
  url = url.trim();
  if (!/^https?:\/\/\S+\.\S+/.test(url) || url === infoFor) return;
  infoFor = url;
  const f = app.addForm;
  f.status = 'loading'; f.info = null;
  const box = $('#vInfo'); if (box) box.innerHTML = videoInfoHtml();
  fetch('/api/video_info?url=' + encodeURIComponent(url)).then(r => r.json()).then(r => {
    if (infoFor !== url) return;                  // a newer link was pasted meanwhile
    if (!r.ok) { f.status = 'failed'; } else {
      f.status = ''; f.info = r;
      if (!f.touched.title) f.title = r.title || '';       // never overwrite what was typed
      if (!f.touched.year) f.year = r.year;
      if (!f.touched.kind) f.kind = r.kind || 'other';
    }
    fillAddForm();
  }).catch(() => { if (infoFor === url) { f.status = 'failed'; fillAddForm(); } });
}
function fillAddForm() {
  const f = app.addForm, box = $('#vInfo');
  if (!box) return;
  box.innerHTML = videoInfoHtml();
  $('#vtitle').value = f.title;
  $('#vyear').value = f.year ?? '';
  $('#vSeason').textContent = seasonLabel(f.year);
  $('#vKind').innerHTML = kindSegHtml(f.kind, 'addKindPick');
}

// The photo picker: a drop zone instead of the browser's own "Choose Files" button. Tap it to pick
// photos, or drag them onto it on a computer; picked photos show as thumbnails, and more can be added.
app.upFiles = [];
const upThumbs = new Map();                      // File -> object URL for its thumbnail
function thumbUrl(f) {
  if (!upThumbs.has(f)) upThumbs.set(f, URL.createObjectURL(f));
  return upThumbs.get(f);
}
function dropHtml() {
  const f = app.upFiles, n = f.length, MAX = 11;
  if (!n) return `<div class="dropEmpty">${icon('image')}<b>Choose photos</b>
    <span>${SCREEN ? 'Tap to pick photos' : 'Tap to pick, or drag photos here'}</span></div>`;
  const size = f.reduce((a, x) => a + x.size, 0) / 1e6;
  return `<div class="dropHead"><b>${n} photo${n === 1 ? '' : 's'}</b><span>${size < 1 ? '<1' : size.toFixed(size < 10 ? 1 : 0)} MB</span>
      <span class="dropMore">${icon('plus')}Add more</span>
      <button class="dropClear" data-act="upClear" aria-label="Clear">${icon('x')}</button></div>
    <div class="thumbs">${f.slice(0, n > MAX + 1 ? MAX : MAX + 1).map(x => `<img src="${thumbUrl(x)}" alt="">`).join('')}
      ${n > MAX + 1 ? `<div class="moreN">+${n - MAX}</div>` : ''}</div>`;
}
function setUpFiles(list) {
  for (const u of upThumbs.values()) URL.revokeObjectURL(u);
  upThumbs.clear();
  app.upFiles = list;
  const el = $('#dropIn');
  if (el) el.innerHTML = dropHtml();
}
function addUpFiles(files) {
  const seen = new Set(app.upFiles.map(f => f.name + '|' + f.size));
  const add = [...files].filter(f => f.type.startsWith('image/') && !seen.has(f.name + '|' + f.size));
  const keep = app.upFiles;                       // keep the existing thumbnails' URLs
  app.upFiles = [...keep, ...add];
  const el = $('#dropIn');
  if (el) el.innerHTML = dropHtml();
}

// ----- Wi-Fi -----
app.wifiData = null;
app.join = { ssid: '', password: '', hidden: false, field: 'password', show: false };
app.kb = 'lower';
let wifiAsked = 0;
// quick: what the sign already knows, without a new scan. Opening the page shows that at once, then scans.
async function loadWifi(quick = false) {
  const mine = ++wifiAsked;
  app.wifiLoading = !quick;
  wifiChanged();
  let d = null;
  try { const r = await fetch('/api/wifi' + (quick ? '?scan=0' : '')); if (r.ok) d = await r.json(); } catch { /* keep the last list */ }
  if (mine !== wifiAsked) return;                 // a newer one is on its way
  app.wifiData = d || app.wifiData;
  app.wifiLoading = false;
  wifiChanged();
}
// These pages redraw only when something on them changed, and never under a finger: its tap would be lost
let wifiShown = '', wifiTouch = false;
sheet.addEventListener('pointerdown', () => { wifiTouch = true; });
for (const t of ['pointerup', 'pointercancel']) window.addEventListener(t, () => { wifiTouch = false; setTimeout(wifiChanged, 50); });
let wifiHeld = 0;
function holdWifi(ms) { wifiHeld = performance.now() + ms; setTimeout(wifiChanged, ms + 20); }     // lets an animation finish
function wifiChanged() {
  if (wifiTouch || performance.now() < wifiHeld) return;
  if (app.view === 'net' && app.wifiData && !wifiNet(app.net)) return go('wifi');      // forgotten, or out of range
  if (app.view === 'wifi' && wifiView() !== wifiShown || app.view === 'net' && netView() !== wifiShown) render();
}
// Everything known about one network, in range or only saved
function wifiNet(ssid) {
  const d = app.wifiData, near = d?.networks.find(n => n.ssid === ssid), saved = d?.saved.find(s => s.ssid === ssid);
  return near || saved ? { ssid, secure: true, ...near, near: !!near, saved: !!saved, isDefault: !!saved?.default } : null;
}
const wifiBars = n => `<span class="bars" role="img" aria-label="${n.near ? `Signal: ${wifiSignal(n)}` : 'Not in range'}" data-n="${!n.near ? 0 : n.signal > 66 ? 3 : n.signal > 33 ? 2 : 1}">${icon('wifi')}</span>`;
const wifiSignal = n => n.signal > 66 ? 'Strong' : n.signal > 33 ? 'Fair' : 'Weak';
const wifiSpinner = '<div class="spin" style="width:22px;height:22px"></div>';
function wifiRow(n) {
  const w = app.state.wifi, joining = w.status === 'connecting' && w.ssid === n.ssid;
  const notes = [joining ? 'Connecting…' : n.connected ? '<span class="ok">Connected</span>' : n.saved && !n.near ? 'Not in range' : '', n.isDefault ? 'Default' : ''].filter(Boolean);
  return `<div class="item wrow ${n.near ? '' : 'away'}"><button class="net" data-net="${esc(n.ssid)}">
      <span class="tick">${joining ? wifiSpinner : n.connected ? icon('check') : ''}</span>
      <div class="k"><span class="name">${esc(n.ssid)}</span>${notes.length ? `<small>${notes.join(' · ')}</small>` : ''}</div>
      ${n.near && n.secure ? `<span class="tag" role="img" aria-label="Needs a password">${icon('lock')}</span>` : ''}${wifiBars(n)}</button>
    <button class="round info" data-netinfo="${esc(n.ssid)}" aria-label="Details for ${esc(n.ssid)}">${icon('info')}</button></div>`;
}
function wifiView() {
  const w = app.state.wifi, d = app.wifiData, rows = list => list.map(wifiRow).join('');
  const group = (title, html, extra = '') => html ? `<div class="whead"><h3>${title}</h3>${extra}</div><div class="group">${html}</div>` : '';
  const names = [...new Set([...(d?.networks || []), ...(d?.saved || [])].map(n => n.ssid))], all = names.map(wifiNet);
  const now = all.filter(n => n.connected), mine = all.filter(n => n.saved && !n.connected), other = all.filter(n => !n.saved && !n.connected);
  const top = !d ? `<div class="item">${wifiSpinner}<div class="k">Looking for networks…</div></div>` : rows(now)
    || `<div class="item"><div class="k">${w.status === 'connecting' ? `Connecting to ${esc(w.ssid)}…` : 'Not connected'}<small>Everything on the sign still works. Phones need Wi-Fi to reach it.</small></div></div>`;
  return `${w.status === 'failed' ? `<div class="wstat bad" role="alert"><div class="k"><b>${esc(w.ssid)}</b><br>${esc(w.message)}</div><button class="btn" data-act="wifiRetry">Try again</button></div>` : ''}
    ${group('Current network', top)}
    ${group('Saved networks', rows(mine))}
    ${group('Other networks', `${rows(other)}${d && !other.length && !app.wifiLoading ? '<div class="item"><div class="k" style="color:var(--text-2)">No others nearby</div></div>' : ''}
      <button class="item net" data-act="wifiOther"><span class="tick">${icon('plus')}</span><div class="k">Other network…<small>For a network that hides its name</small></div>${icon('chevron-right')}</button>`,
      `<button class="btn slim" data-act="wifiRefresh" ${app.wifiLoading ? 'disabled' : ''}>${app.wifiLoading ? `${wifiSpinner}Looking` : `${icon('refresh-cw')}Refresh`}</button>`)}
    ${SCREEN ? group('From your phone', `<button class="item net" data-act="wifiPhone"><span class="tick">${icon('smartphone')}</span><div class="k">Set up with a phone<small>Scan a code and type the password there. The sign leaves its Wi-Fi meanwhile.</small></div>${icon('chevron-right')}</button>`)
    : '<p class="hint">Your phone may lose the sign while it changes networks. Changes wait for a tap on the sign’s screen.</p>'}<div style="height:20px"></div>`;
}
// One network: what there is to know about it, and what can be done with it
function netView() {
  const n = wifiNet(app.net), d = app.wifiData, l = n?.connected ? d.link : null, busy = app.state.wifi.status === 'connecting';
  if (!n) return '';
  const info = (k, v) => v ? infoItem(k, v) : '';
  return `<div class="netTop">${wifiBars(n)}<div><b>${esc(n.ssid)}</b><span class="${n.connected ? 'ok' : ''}">${
      busy && app.state.wifi.ssid === n.ssid ? 'Connecting…' : n.connected ? 'Connected' : !n.near ? 'Saved, not in range' : n.saved ? 'Saved' : 'Not saved'}${n.isDefault ? ' · Default' : ''}</span></div>
      ${n.near && !n.connected ? `<button class="btn primary" data-act="netJoin" ${busy ? 'disabled' : ''}>Join</button>` : ''}</div>
    ${n.saved ? `<div class="group"><div class="item"><div class="k" id="defLab">Default network<small>The sign picks this one whenever it has a choice, such as after a restart.</small></div>
      <button class="toggle ${n.isDefault ? 'on' : ''}" data-act="netDefault" role="switch" aria-checked="${n.isDefault}" aria-labelledby="defLab"></button></div></div>` : ''}
    <h3>Details</h3><div class="group">
      ${n.near ? infoItem('Signal', `${wifiSignal(n)} (${n.signal}%)`) + info(n.bands?.length > 1 && !l ? 'Bands' : 'Band', l?.band || n.bands?.join(' and '))
        + infoItem('Security', n.secure ? n.security?.replace(/ /g, ', ') || 'Password' : 'Open, no password') : infoItem('Signal', 'Not in range')}
      ${l ? info('IP address', l.ip) + info('Router', l.router) + info('DNS', l.dns) + info('The sign’s Wi-Fi address', l.mac) : ''}</div>
    ${n.saved ? `<h3>Saved network</h3><div class="group">
      ${n.near && n.secure ? `<button class="item net" data-act="netPassword"><div class="k">Type a new password</div>${icon('chevron-right')}</button>` : ''}
      <button class="item net danger" data-act="netForget"><div class="k">Forget this network</div></button></div>` : ''}<div style="height:20px"></div>`;
}
async function forgetNet() {
  const n = wifiNet(app.net);
  if (!n) return;
  const others = app.wifiData.saved.length > 1;
  const text = `The sign will delete its password and stop joining it. ${!n.connected ? '' : others ? 'The sign is using it now, so it will switch to another saved network if one is in range. '
    : 'It’s the only saved network, so phones can’t reach the sign until it joins another. '}To use it again, you’ll need the password.`;
  if (!await confirmBox(`Forget “${n.ssid}”?`, text, 'Forget', true)) return;
  cmd('wifi_forget', { ssid: n.ssid });
  go('wifi');
}

// Setup by phone (wifi_setup.py): the sign's screen shows a code for its own temporary Wi-Fi. Phones on
// the normal Wi-Fi don't see this, since the sign has left it.
let setupShown = null, setupPhone = null;
let setupPick = null;                             // 'code' or 'help' after a tap on one of those buttons, until the phone gets further
async function syncSetup() {
  const s = app.state.wifi_setup;
  if (s?.phone !== setupPhone) { setupPhone = s?.phone; setupPick = null; }
  // Which picture the "ready" screen shows: the code, that the phone is on its way, or help with the page
  const view = s?.status === 'ready' ? setupPick || (s.phone ? 'phone' : 'code') : '';
  const key = SCREEN && s ? [s.status, s.message, s.network, view, view === 'phone' && s.phone].join('|') : null;
  if (key === setupShown) return;
  setupShown = key;
  if (s?.status !== 'ready') setupPick = null;
  let net = null;
  if (key && s.status === 'ready') { try { net = await (await fetch('/api/setup')).json(); } catch { /* it just closed */ } }
  if (key !== setupShown) return;                 // changed while that loaded
  if (!key) { $('#setup')?.remove(); if (app.view === 'wifi') loadWifi(); return; }
  if (s.status === 'ready' && !net) return;
  const host = `${app.sys?.hostname || 'blockp'}.local`, btn = (label, to, cls = '') => `<button class="btn ${cls}" data-setup="${to}">${label}</button>`;
  const say = (title, text, top = '', buttons = '') => `<div class="setupMsg">${top}<b>${title}</b><p>${text}</p>${buttons && `<div class="row">${buttons}</div>`}</div>`;
  const qr = (src, alt) => `<div class="qr"><img src="${src}" alt="${alt}"></div>`;
  const problem = s.message ? `<div class="setupBad">${esc(s.message)}</div>` : '';
  const ready = {
    code: () => say('Scan this with your phone’s camera', `Tap to join <code>${esc(net.ssid)}</code> · Password: <code>${esc(net.password)}</code>`,
      (problem || '<h2>Connect the sign to your Wi-Fi</h2>') + qr(`/api/setup?code=wifi&n=${encodeURIComponent(net.ssid)}`, 'Code for the sign’s Wi-Fi'),
      btn('Cancel', 'stop') + btn('Page not loading?', 'help')),
    phone: () => (s.phone === 'page' ? say(s.message ? 'Type it again on your phone' : 'Now pick your Wi-Fi on your phone', 'The page is open there.', problem + neonP('still'), btn('Cancel', 'stop') + btn('Show the code again', 'code'))
      : say('Phone connected', 'Opening the page on your phone. This can take a few seconds.', problem + neonP(), btn('Cancel', 'stop') + btn('Page not loading?', 'help'))),
    help: () => say('Page not loading? Scan this', `Your phone has to be on <code>${esc(net.ssid)}</code> first. You can also open <code>${esc(net.page.replace('http://', ''))}</code> there.`,
      qr('/api/setup?code=page', 'Code for the setup page'), btn('Cancel', 'stop') + btn('Back to the first code', 'code')),
  };
  const html = {
    starting: () => say(s.message ? esc(s.message) : 'Getting ready…', s.message ? 'The code comes back in a moment.' : 'The sign is looking for Wi-Fi nearby and making its own for your phone.', neonP()),
    ready: () => ready[view](),
    stopping: () => say('Going back…', 'The sign is closing its own Wi-Fi.', neonP()),
    joining: () => say(`Joining ${esc(s.network)}…`, `This ${s.stays ? 'can take up to 30' : 'usually takes about 10'} seconds.<span class="slow">Still trying. It can take up to a minute.</span>`, neonP()),
    done: () => say(esc(s.message), 'Once your phone is on the same Wi-Fi, scan this to control the sign.', qr(`/api/qr.svg?u=${encodeURIComponent(`http://${host}/`)}`, 'Code for the sign’s page'), btn('Done', 'stop', 'primary')),
    expired: () => say('Wi-Fi setup has closed', 'It turns off after 10 minutes to keep the sign safe. Everything on the sign works without Wi-Fi.', '', btn('Not now', 'stop') + btn('Start again', 'start', 'primary')),
    failed: () => say('That didn’t work', esc(s.message), '', btn('Close', 'stop') + btn('Try again', 'start', 'primary')),
  }[s.status]();
  let d = $('#setup');
  if (!d) {
    d = document.createElement('div');
    d.id = 'setup';
    d.addEventListener('click', e => {
      const to = e.target.closest('[data-setup]')?.dataset.setup;
      if (to === 'code' || to === 'help') { setupPick = to; syncSetup(); } else if (to) cmd('wifi_setup', { on: to === 'start' });
    });
    document.body.append(d);
  }
  d.dataset.view = view || s.status;
  d.innerHTML = html;
}

const KB = {
  lower: [[...'qwertyuiop'], [...'asdfghjkl'], ['shift', ...'zxcvbnm', 'back'], ['123', 'space', 'join']],
  upper: [[...'QWERTYUIOP'], [...'ASDFGHJKL'], ['shift', ...'ZXCVBNM', 'back'], ['123', 'space', 'join']],
  num: [[...'1234567890'], ['-', '/', ':', ';', '(', ')', '$', '&', '@', '"'], ['sym', '.', ',', '?', '!', "'", 'back'], ['abc', 'space', 'join']],
  sym: [[...'[]{}#%^*+='], ['_', '\\', '|', '~', '<', '>', '€', '£', '¥', '•'], ['123', '.', ',', '?', '!', "'", 'back'], ['abc', 'space', 'join']],
};
const KEY_LABEL = { shift: '⇧', back: '⌫', space: 'space', join: 'Join', '123': '123', sym: '#+=', abc: 'ABC' };
function keyboardHtml() {
  return KB[app.kb].map(row => `<div class="r">${row.map(k => {
    const cls = k === 'space' ? 'sp' : k === 'join' ? 'go' : KEY_LABEL[k] ? 'w2' : '';
    const on = k === 'shift' && app.kb === 'upper' ? ' on' : '';
    return `<button class="${cls}${on}" data-key="${esc(k)}">${esc(KEY_LABEL[k] || k)}</button>`;
  }).join('')}</div>`).join('');
}
function fieldHtml(name, label, placeholder) {
  const j = app.join, v = j[name];
  const shown = name === 'password' && !j.show ? '•'.repeat(v.length) : v;
  if (!SCREEN) return `<div class="field"><span class="lab">${label}</span>
    <input type="${name === 'password' && !j.show ? 'password' : 'text'}" data-input="${name}" value="${esc(v)}" placeholder="${esc(placeholder)}"
      style="border:0;background:none;padding:0;font-size:20px"></div>`;
  return `<div class="field ${j.field === name ? 'on' : ''}" data-field="${name}"><span class="lab">${label}</span>
    <span class="val">${v ? esc(shown) : `<span class="ph">${esc(placeholder)}</span>`}</span></div>`;
}
function joinView() {
  const j = app.join;
  return `<div class="join"><div class="fields">
    ${j.hidden ? fieldHtml('ssid', 'Network', 'Network name') : `<div class="field"><span class="lab">Network</span><span class="val"><b>${esc(j.ssid)}</b></span></div>`}
    ${fieldHtml('password', 'Password', j.secure === false ? 'No password needed' : 'Password')}
    <div class="row"><button class="btn" data-act="togglePw">${icon(j.show ? 'eye-off' : 'eye')}${j.show ? 'Hide password' : 'Show password'}</button>
      ${SCREEN ? '' : `<button class="btn gold" data-act="wifiJoin">${icon('wifi')}Join</button>`}</div></div>
    ${SCREEN ? `<div class="kb" id="kb">${keyboardHtml()}</div>` : ''}</div>`;
}
function refreshJoin() {
  const f = $('.join .fields');
  if (!f) return;
  const j = app.join;
  $$('[data-field]', f).forEach(el => {
    const name = el.dataset.field, v = j[name];
    el.classList.toggle('on', j.field === name);
    $('.val', el).innerHTML = v ? esc(name === 'password' && !j.show ? '•'.repeat(v.length) : v)
      : `<span class="ph">${esc(name === 'ssid' ? 'Network name' : 'Password')}</span>`;
  });
}
function pressKey(k) {
  const j = app.join, before = app.kb;
  if (k === 'shift') app.kb = app.kb === 'upper' ? 'lower' : 'upper';
  else if (k === '123') app.kb = 'num';
  else if (k === 'sym') app.kb = 'sym';
  else if (k === 'abc') app.kb = 'lower';
  else if (k === 'back') j[j.field] = j[j.field].slice(0, -1);
  else if (k === 'join') return joinWifi();
  else {
    j[j.field] += k === 'space' ? ' ' : k;
    if (app.kb === 'upper') app.kb = 'lower';          // shift applies to one letter, like a phone
  }
  if (app.kb !== before) $('#kb').innerHTML = keyboardHtml();
  refreshJoin();
}
function joinWifi() {
  const j = app.join;
  if (!j.ssid.trim()) return toast('Type the network name first');
  if (j.secure !== false && j.password.length < 8) return toast('Wi-Fi passwords are at least 8 characters');
  cmd('wifi_connect', { ssid: j.hidden ? j.ssid.trim() : j.ssid, password: j.password, hidden: j.hidden });
  j.password = '';
  go('wifi');
}
// n: a network from the list, or null to type a name. retype: ask for the password even if one is saved.
function startJoin(n, retype = false, ssid = '') {
  app.join = { ssid: n?.ssid || ssid, password: '', hidden: !n, field: n || ssid ? 'password' : 'ssid', show: false, secure: n ? n.secure : true };
  app.kb = 'lower';
  if (n && (!n.secure || n.saved && !retype)) { cmd('wifi_connect', { ssid: n.ssid }); return go('wifi'); }   // no typing needed
  go('join');
}
