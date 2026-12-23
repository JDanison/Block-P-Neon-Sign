'use strict';
// Block P sign app, part 4 of 7: Home (phone and sign control centre), the library and one photo album.
// All parts share one scope, loaded in order by index.html (see core.js).

// ----- home on phones and computers -----
function remoteHomeView() {
  const sq = (act, ic, label) => `<button class="sq" data-act="${act}">${icon(ic)}<span>${label}</span></button>`;
  const night = app.state.sleeping ? `<div class="night">${icon('moon')}<div class="grow"><b>Night mode is on</b>
    <span>The sign’s screen and lights are off.</span></div><button class="btn gold" data-act="wake">Wake</button></div>` : '';
  return `${night}<div class="rhome">
    <div class="tile now" id="now"></div>
    <div class="tile ctl">
      <div class="lab">Screen brightness</div>
      <div class="hs" id="hsB"><div class="fill"></div><div class="lab">${icon('sun')}</div></div>
      <div class="lab">Volume</div>
      <div class="row" style="flex-wrap:nowrap"><button class="round" data-act="mute" id="muteBtn">${icon('volume-2')}</button>
        <div class="hs" id="hsV" style="min-width:0"><div class="fill"></div></div></div>
    </div>
    <div class="tile lt" data-act="lights"><canvas class="leds" id="ltMini"></canvas>
      <button class="pw" id="ltPower" data-act="lightsPower">${icon('power')}</button><div class="nm" id="ltName"></div></div>
    <div class="quick">${sq('videos', 'film', 'Videos')}${sq('photos', 'image', 'Photos')}${sq('sleep', 'moon', 'Night')}${sq('idle', 'house', 'Idle screen')}</div>
  </div>`;
}

// ----- home: control centre -----
function homeView() {
  if (!SCREEN) return remoteHomeView();
  const sq = (act, ic, label, extra = '') => `<button class="sq" data-act="${act}" ${extra}>${icon(ic)}<span>${label}</span></button>`;
  return `<div class="cc">
    <div class="tile now" id="now"></div>
    <div class="vs" id="vsBright"><div class="pct"></div><div class="fill"></div>${icon('sun')}</div>
    <div class="vs" id="vsVol"><div class="pct"></div><div class="fill"></div><span id="volIc">${icon('volume-2')}</span></div>
    <div class="tile lt" data-act="lights"><canvas class="leds" id="ltMini"></canvas>
      <button class="pw" id="ltPower" data-act="lightsPower">${icon('power')}</button><div class="nm" id="ltName"></div></div>
    ${sq('videos', 'film', 'Videos')}${sq('photos', 'image', 'Photos')}${sq('sleep', 'moon', 'Night')}
    ${sq('phone', 'smartphone', 'Phone')}${sq('settings', 'settings', 'Settings')}${sq('idle', 'house', 'Idle screen')}
  </div>`;
}

function updateNow() {
  const el = $('#now');
  if (!el || !app.state) return;
  const p = app.state.player, item = currentItem();
  const pr = SCREEN ? app.progress : (app.progress.duration ? app.progress : p);
  const frac = pr.duration ? Math.min(1, pr.position / pr.duration) : 0;
  const key = `${p.serial}:${p.paused}:${item ? '' : idleNow().name}`;
  if (el.dataset.key !== key) {
    el.dataset.key = key;
    if (!item) {
      el.innerHTML = `<div class="lbl">Idle screen</div><div class="t">${esc(idleNow().name)}</div>
        <div class="grow"></div><div class="row"><button class="btn primary" data-act="playAll">${icon('play')}Play videos</button>
        <button class="btn" data-act="shufflePhotos">${icon('shuffle')}Photos</button></div>`;
    } else {
      const kind = item.kind === 'photo' ? 'Photo slideshow' : 'Now playing';
      el.innerHTML = `${item.thumb_url ? `<div class="bg" style="background-image:url('${esc(item.thumb_url)}')"></div>` : ''}
        <div class="lbl">${kind} · ${p.index + 1} of ${p.queue.length}</div>
        <div class="t">${esc(item.title)}</div>${item.year ? `<div class="y">${item.year}</div>` : ''}<div class="grow"></div>
        <div class="bar" id="nowBar"><i></i></div><div class="times"><span id="tPos"></span><span id="tDur"></span></div>
        <div class="transport"><button data-act="prev" ${p.index === 0 ? 'disabled' : ''}>${icon('skip-back')}</button>
          <button class="pp" data-act="toggle">${icon(p.paused ? 'play' : 'pause')}</button>
          <button data-act="next">${icon('skip-forward')}</button></div>`;
      bindSeek($('#nowBar'));
    }
  }
  const bar = $('#nowBar i', el);
  if (bar) {
    bar.style.width = (frac * 100).toFixed(1) + '%';
    $('#tPos').textContent = fmt(pr.position);
    $('#tDur').textContent = pr.duration ? '-' + fmt(pr.duration - pr.position) : '';
  }
}

function bindSeek(bar) {
  if (!bar) return;
  bar.addEventListener('click', e => {
    const item = currentItem(), d = (SCREEN ? app.progress : app.state.player).duration;
    if (item?.kind !== 'video' || !d) return;
    const r = bar.getBoundingClientRect();
    cmd('seek', { t: (e.clientX - r.left) / r.width * d });
  });
}

function updateHome() {
  const st = app.state, s = S();
  $('#vsBright')?._set?.(s.display.brightness);
  $('#vsVol')?._set?.(s.audio.muted ? 0 : s.audio.volume);
  $('#hsB')?._set?.(s.display.brightness);
  $('#hsV')?._set?.(s.audio.muted ? 0 : s.audio.volume);
  const volIcon = icon(s.audio.muted || s.audio.volume === 0 ? 'volume-x' : 'volume-2');
  const vi = $('#volIc');
  if (vi) vi.innerHTML = volIcon;
  const mb = $('#muteBtn');
  if (mb) mb.innerHTML = volIcon;
  $('#ltPower')?.classList.toggle('on', s.lights.on);
  const nm = $('#ltName');
  if (nm) nm.textContent = s.lights.on ? MODE_NAMES[s.lights.mode] || s.lights.mode : 'Off';
  const status = $('#status');
  if (status && app.sys) status.innerHTML = `<span>${icon('wifi')}${esc(app.sys.wifi || 'Wi-Fi')}</span>
    <span>${icon('thermometer')}${app.sys.temp_c ?? '--'}°C</span>`;
  drawLights($('#ltMini'));
}

// ----- library -----
function libraryView() {
  const tab = app.libTab;
  const seg = `<div class="seg"><button class="${tab === 'videos' ? 'on' : ''}" data-tab="videos">Videos</button>
    <button class="${tab === 'photos' ? 'on' : ''}" data-tab="photos">Photos</button></div>`;
  if (tab === 'videos') {
    const vids = app.lib.videos;
    const dls = app.state.downloads.map(d => `<div class="dl">${icon(d.status === 'failed' ? 'x' : 'download')}<div class="grow">
      <b>${esc(d.title)}</b><span>${d.status === 'failed' ? esc('Failed. If downloads keep failing, update the downloader in Settings.') : `${esc(d.status)} ${Math.round(d.progress * 100)}%`}</span>
      ${d.status !== 'failed' ? `<div class="bar"><i style="width:${(d.progress * 100).toFixed(0)}%"></i></div>` : ''}</div>
      ${d.status === 'failed' ? `<button class="round" data-clear="${d.key}">${icon('x')}</button>` : ''}</div>`).join('');
    // Filter by kind of performance (halftime, pregame, other); the chips only show when there's a choice
    const counts = { halftime: 0, pregame: 0, other: 0 };
    vids.forEach(v => counts[v.kind || 'other']++);
    const kinds = Object.keys(counts).filter(k => counts[k]);
    if (!kinds.includes(app.libKind)) app.libKind = 'all';
    const shown = app.libKind === 'all' ? vids : vids.filter(v => (v.kind || 'other') === app.libKind);
    const filter = kinds.length > 1 ? `<div class="chips kindChips"><button class="chip ${app.libKind === 'all' ? 'on' : ''}" data-act="libKind" data-v="all">All <i>${vids.length}</i></button>
      ${kinds.map(k => `<button class="chip ${app.libKind === k ? 'on' : ''}" data-act="libKind" data-v="${k}">${KINDS[k]} <i>${counts[k]}</i></button>`).join('')}</div>` : '';
    let groups = '';
    const byYear = {};
    shown.forEach(v => (byYear[v.year || 'Other'] ||= []).push(v));
    for (const y of Object.keys(byYear).sort((a, b) => (a === 'Other') - (b === 'Other') || b - a)) {
      groups += `<h3>${esc(y === 'Other' ? 'Season not set' : `${y}-${+y + 1}`)}</h3><div class="grid">${byYear[y].map(videoCard).join('')}</div>`;
    }
    const empty = !vids.length ? `<div class="empty"><b>No videos yet</b>Add show videos from your phone: open Use your phone, or tap Add.</div>` : '';
    const editing = app.libEdit;
    return `<div class="row">${seg}<div class="spacer" style="flex:1"></div>
      ${vids.length && !editing ? `<button class="btn primary" data-act="playAll">${icon('play')}Play all</button>
      <button class="btn" data-act="shuffleAll">${icon('shuffle')}Shuffle${shuffleSummary() ? `<small class="mixSum">${esc(shuffleSummary())}</small>` : ''}</button>` : ''}
      ${editing ? '' : `<button class="btn" data-act="addVideo">${icon('plus')}Add</button>`}
      ${vids.length ? `<button class="btn ${editing ? 'gold' : ''}" data-act="libEdit">${icon(editing ? 'check' : 'pencil')}${editing ? 'Done' : 'Edit'}</button>` : ''}</div>
      ${editing ? '<p class="hint">Each season lists its newest video first, by YouTube upload date. Videos switched off are skipped by Play all and at startup, but you can still play them by tapping.</p>' : ''}
      <div style="height:18px"></div>${dls}${empty}${filter}${groups}`;
  }
  const albums = app.lib.albums, editing = app.libEdit;
  const nPhotos = n => `${n} photo${n === 1 ? '' : 's'}`;
  const cards = albums.map(a => {
    const name = esc(a.name);
    const th = `<div class="th" style="background-image:url('${esc(a.cover || '')}')">${a.cover ? '' : icon('image')}</div>
      <div class="cap"><b>${name}</b><span>${nPhotos(a.count)}${a.size ? ' · ' + fmtBytes(a.size) : ''}</span></div>`;
    return editing ? `<div class="card albumCard">${th}<div class="editbar">
        <button class="round" data-albumact="add" data-name="${name}" aria-label="Add photos" title="Add photos">${icon('plus')}</button>
        ${SCREEN ? '' : `<button class="round" data-albumact="rename" data-name="${name}" aria-label="Rename" title="Rename">${icon('pencil')}</button>`}
        <button class="round danger" data-albumact="delete" data-name="${name}" aria-label="Delete" title="Delete album">${icon('trash-2')}</button></div></div>`
      : `<button class="card albumCard" data-openalbum="${name}">${th}</button>`;
  }).join('');
  return `<div class="row">${seg}<div class="spacer" style="flex:1"></div>
    ${albums.some(a => a.count) && !editing ? `<button class="btn primary" data-act="shufflePhotos">${icon('shuffle')}Shuffle all</button>` : ''}
    ${editing ? '' : `<button class="btn" data-act="addPhotos">${icon('plus')}Add</button>`}
    ${albums.length ? `<button class="btn ${editing ? 'gold' : ''}" data-act="libEdit">${icon(editing ? 'check' : 'pencil')}${editing ? 'Done' : 'Edit'}</button>` : ''}</div>
    ${albums.length && !editing ? `<p class="hint">Press and hold an album${SCREEN ? '' : ' (or right-click it)'} to add photos${SCREEN ? '' : ', rename it'} or delete it, or tap Edit.</p>` : ''}
    <div style="height:18px"></div>
    ${albums.length ? `<div class="grid">${cards}</div>` : `<div class="empty"><b>No photos yet</b>Add photos from your phone: open Use your phone, or tap Add.</div>`}`;
}
function videoCard(v) {
  const cur = currentItem();
  const playing = cur?.kind === 'video' && cur.id === v.id;
  const id = esc(v.id), off = v.rotation === false;
  const edit = app.libEdit ? `<div class="editbar">
      <button class="rot ${off ? '' : 'on'}" data-rot="${id}">${off ? `${icon('x')}Skipped` : `${icon('check')}Play all`}</button>
      <button class="round danger" data-del="${id}">${icon('trash-2')}</button></div>` : '';
  return `<div class="card ${off ? 'dim' : ''}" data-play="${id}" role="button"><div class="th" style="background-image:url('${esc(v.thumb_url || '')}')">
    ${v.duration ? `<span class="badge">${fmt(v.duration)}</span>` : ''}${playing ? '<span class="playing">PLAYING</span>' : ''}</div>
    <div class="cap"><b>${esc(v.title)}</b><span>${esc(KINDS[v.kind] || 'Other')}${v.size ? ' · ' + fmtBytes(v.size) : ''}${off ? ' · not in Play all' : ''}</span></div>
    ${app.libEdit ? '' : `<button class="more" data-more="${id}">${icon('pencil')}</button>`}${edit}</div>`;
}

// ----- one photo album -----
function albumView() {
  const a = app.lib.albums.find(x => x.name === app.album);
  if (!a) { setTimeout(() => { app.libTab = 'photos'; app.libEdit = false; go('library'); }); return ''; }  // deleted or renamed elsewhere
  const editing = app.libEdit;
  const cur = currentItem();
  const photos = a.photos.map(p => {
    const id = esc(p.id);
    return `<div class="ph ${cur?.kind === 'photo' && cur.id === p.id ? 'on' : ''}" style="background-image:url('${esc(p.thumb_url)}')"
      ${editing ? '' : `data-photo="${id}" role="button"`}>
      ${editing ? `${SCREEN ? '' : `<button class="round ren" data-renphoto="${id}" aria-label="Rename">${icon('pencil')}</button>`}
        <button class="round danger" data-delphoto="${id}" aria-label="Delete">${icon('trash-2')}</button>
        ${SCREEN ? '' : `<span class="phName">${esc(p.id.split('/').pop())}</span>`}` : ''}</div>`;
  }).join('');
  return `<div class="row">${a.count ? `<button class="btn primary" data-act="albumPlay">${icon('play')}Play</button>
      <button class="btn" data-act="albumShuffle">${icon('shuffle')}Shuffle</button>` : ''}<div style="flex:1"></div>
      <button class="btn" data-albumact="add" data-name="${esc(a.name)}">${icon('plus')}Add photos</button>
      ${a.count ? `<button class="btn ${editing ? 'gold' : ''}" data-act="libEdit">${icon(editing ? 'check' : 'pencil')}${editing ? 'Done' : 'Edit'}</button>` : ''}</div>
    ${editing ? `<p class="hint">${SCREEN ? 'Tap the bin on a photo to delete it.' : 'Tap the pencil on a photo to rename it, or the bin to delete it.'} To rename or delete the whole album, use Edit on the album list.</p>` : ''}
    ${a.count ? `<div class="phgrid">${photos}</div>` : `<div class="empty"><b>No photos in this album yet</b>Tap Add photos to put some in.
      <div class="row" style="justify-content:center;margin-top:16px"><button class="btn danger" data-albumact="delete" data-name="${esc(a.name)}">${icon('trash-2')}Delete empty album</button></div></div>`}`;
}
let libKey = '';
function updateLibrary() {
  const k = JSON.stringify([app.state.downloads, currentItem()?.id]);
  if (k !== libKey) { libKey = k; render(); }
}
