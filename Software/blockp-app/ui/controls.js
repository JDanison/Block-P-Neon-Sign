'use strict';
// Block P sign app, part 7 of 7: Wiring up taps, sliders and keys for every page, then starting the app.
// All parts share one scope, loaded in order by index.html (see core.js).

// ---------- wiring up controls ----------
function bindSlider(el, { min = 0, max = 100, vertical = false, live, commit, tap, pct = true }) {
  if (!el || el._set) return;            // missing, or already bound (a kept page shown again)
  const fill = $('.fill', el), label = $('.pct', el);
  let drag = false, cur = 0, last = 0, moved = false, startX = 0, startY = 0, shown = min, startVal = min;
  // Whole-number scales (volume, brightness) send whole numbers, so the slider ends exactly where the
  // server's value lands (it truncates: 82.6 showed as 83, then settled back to 82)
  const out = v => (max - min >= 50 ? Math.round(v) : v);
  const show = v => {
    shown = v;
    const f = (v - min) / (max - min) * 100;
    if (vertical) fill.style.height = f + '%'; else fill.style.width = f + '%';
    if (label && pct) label.textContent = Math.round(v) + '%';
    el.classList.toggle('low', f < 18);
  };
  const move = e => {
    if (tap && !moved) return;            // could still be a tap: don't jump the value yet
    const r = el.getBoundingClientRect();
    if (vertical) {
      // The tall sliders on the sign move with the finger from wherever the value is, like a phone's
      // control centre, instead of jumping to where the finger landed. Volume used to sit still for
      // the first 6 px (waiting to see if it was a tap, which mutes) and then leap to the finger.
      cur = Math.max(min, Math.min(max, startVal + (startY - e.clientY) / r.height * (max - min)));
    } else {
      const f = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
      cur = min + f * (max - min);
    }
    show(cur);
    const now = performance.now();
    if (now - last > 90) { last = now; live?.(out(cur)); }
  };
  el.addEventListener('pointerdown', e => {
    drag = true; moved = false; startX = e.clientX; startY = e.clientY; startVal = shown; dragging++;
    el.setPointerCapture(e.pointerId); el.classList.add('drag'); move(e); e.stopPropagation();
  });
  el.addEventListener('pointermove', e => {
    if (!drag) return;
    if (Math.abs(e.clientX - startX) + Math.abs(e.clientY - startY) > 6) moved = true;
    move(e);
  });
  const end = () => {
    if (!drag) return;
    drag = false; dragging = Math.max(0, dragging - 1); el.classList.remove('drag');
    if (tap && !moved) tap(); else { show(out(cur)); commit?.(out(cur), moved); }
  };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
  el._set = v => { if (!drag) show(v); };
}

function bind() {
  const s = S();
  sheet.onclick = async e => {
    const t = e.target.closest('[data-act],[data-tab],[data-play],[data-more],[data-album],[data-mode],[data-color],[data-tog],[data-seg],[data-step],[data-power],[data-clear],[data-addk],[data-net],[data-forget],[data-field],[data-go],[data-move],[data-rot],[data-del],[data-openalbum],[data-delphoto],[data-photo],[data-albumact],[data-renphoto],[data-idledel],[data-idle]');
    if (!t) return;
    const d = t.dataset;
    if (d.go) { app.libEdit = false; return go(d.go); }
    if (d.rot) { const v = app.lib.videos.find(x => x.id === d.rot); return cmd('video_rotation', { id: d.rot, on: v?.rotation === false }); }
    if (d.del) {
      const v = app.lib.videos.find(x => x.id === d.del);
      if (await confirmBox('Delete this video?', v?.title || '', 'Delete', true)) cmd('delete_video', { id: d.del });
      return;
    }
    if (d.openalbum) {
      if (longPressed) { longPressed = false; return; }      // the hold opened the album menu instead
      app.album = d.openalbum; app.libEdit = false; return go('album');
    }
    if (d.albumact) return albumAction(d.albumact, d.name);
    if (d.delphoto) {
      const name = d.delphoto.split('/').pop();
      if (await confirmBox('Delete this photo?', `${name} will be removed from the sign.`, 'Delete', true)) cmd('delete_photo', { id: d.delphoto });
      return;
    }
    if (d.renphoto) {
      const file = d.renphoto.split('/').pop(), stem = file.replace(/\.[^.]+$/, '');
      const n = await promptBox('Rename photo', file, 'Rename', stem);
      if (n && n !== stem) cmd('rename_photo', { id: d.renphoto, new: n });
      return;
    }
    if (d.idledel) {
      if (await confirmBox('Delete this idle screen?', 'It will be removed from the sign.', 'Delete', true)) cmd('idle_delete', { id: d.idledel });
      return;
    }
    if (d.idle) {
      setSetting('playback.idle_screen', d.idle);
      return currentItem() ? toast('Saved. It shows when nothing is playing') : undefined;
    }
    if (d.play && app.libEdit) return;                // editing: taps on a card don't start it
    if (d.net) {
      const n = app.wifiData?.networks.find(x => x.ssid === d.net);
      if (n && !n.connected && app.state.wifi.status !== 'connecting') startJoin(n);
      return;
    }
    if (d.forget) {
      if (await confirmBox('Forget this network?', 'The sign won’t join it on its own anymore.', 'Forget', true)) {
        cmd('wifi_forget', { name: d.forget });
        setTimeout(loadWifi, 800);
      }
      return;
    }
    if (d.field) { app.join.field = d.field; return refreshJoin(); }
    if (d.more) { e.stopPropagation(); return videoMenu(d.more); }
    if (d.play) { cmd('play_video', { id: d.play, continue: true }); return closeSheet(); }
    if (d.album) { cmd('play_album', { name: d.album }); return closeSheet(); }
    if (d.photo) { cmd('play_album', { name: app.album, photo: d.photo }); return SCREEN ? closeSheet() : toast('Showing on the sign'); }
    if (d.tab) { app.libTab = d.tab; app.libEdit = false; return render(); }
    if (d.mode) return cmd('lights', { mode: d.mode, on: true });
    if (d.color) return cmd('lights', { color: d.color, on: true });
    if (d.tog) return setSetting(d.tog, !get(d.tog));
    if (d.seg) {
      const v = isNaN(+d.v) ? d.v : +d.v;
      if (d.seg === 'screen.rotation') { S().screen.rotation = v; stateChanged(); return cmd('rotate', { degrees: v }); }
      return setSetting(d.seg, v);
    }
    if (d.step) {
      const [h, m] = get(d.step).split(':').map(Number);
      const mins = ((h * 60 + m + +d.d) % 1440 + 1440) % 1440;
      return setSetting(d.step, `${String(mins / 60 | 0).padStart(2, '0')}:${String(mins % 60).padStart(2, '0')}`);
    }
    if (d.power) {
      const words = { restart_screen: ['Restart the screen?', 'The menu and video reload. It takes a few seconds.', 'Restart'],
        reboot: ['Restart the sign?', 'It comes back on its own in about 30 seconds.', 'Restart'],
        shutdown: ['Shut down the sign?', 'Unplug it and plug it back in to turn it on again.', 'Shut down'] }[d.power];
      if (await confirmBox(...words, d.power === 'shutdown')) cmd('power', { action: d.power });
      return;
    }
    if (d.clear) return cmd('clear_download', { key: d.clear });
    if (d.addk) { app.addKind = d.addk; return render(); }
    switch (d.act) {
      case 'close': return closeSheet();
      case 'back': app.libEdit = false; app.presetEdit = false;
        return go({ add: 'library', join: 'wifi', wifi: 'settings', album: 'library', event: 'schedule', idle: 'settings',
          phone: app.addKind === 'qr-idle' ? 'idle' : 'home',
          schedule: app.schedFrom || 'settings' }[app.view] || 'home');
      // ----- presets -----
      case 'presetApply': return cmd('preset_apply', { id: d.id });
      case 'ledSections': return cmd('led_test', { test: 'sections' });
      case 'ledWhite': return cmd('led_test', { test: 'white' });
      case 'ledStop': return cmd('led_test', { test: null });
      case 'presetEdit': app.presetEdit = !app.presetEdit; return render();
      case 'presetSave': {
        let name = null;
        if (!SCREEN) {
          name = await promptBox('Save this look', 'Name it, like “Game day”.', 'Save');
          if (name === null) return;
        }
        return cmd('preset_save', { name });
      }
      case 'presetDelete': {
        const p = S().presets.find(x => x.id === d.id), uses = S().events.filter(e => e.action.preset === d.id).length;
        if (await confirmBox(`Delete ${p?.name || 'this preset'}?`, uses ? `${uses} scheduled event${uses === 1 ? '' : 's'} that use${uses === 1 ? 's' : ''} it will be deleted too.` : 'The lights stay as they are now.', 'Delete', true))
          cmd('preset_delete', { id: d.id });
        return;
      }
      // ----- schedule -----
      case 'schedule': app.schedFrom = app.view; return go('schedule');
      case 'evNew': app.ev = newEvent(); return go('event');
      case 'evEdit': app.ev = editEvent(S().events.find(e => e.id === d.id)); return app.ev ? go('event') : undefined;
      case 'evToggle': {
        const ev = S().events.find(e => e.id === d.id);
        if (ev) { ev.enabled = !ev.enabled; t.classList.toggle('on', ev.enabled); cmd('event_enable', { id: d.id, on: ev.enabled }); }
        return;
      }
      case 'evKind': app.ev.kind = d.v; return render();
      case 'evDay': { const i = +d.v, days = app.ev.days; app.ev.days = days.includes(i) ? days.filter(x => x !== i) : [...days, i].sort(); return render(); }
      case 'evDate': app.ev.date = shiftDate(app.ev.date, +d.d); return render();
      case 'evTime': app.ev.time = shiftTime(app.ev.time, +d.d); return render();
      case 'evAction': app.ev.action = { type: d.v, preset: d.v === 'preset' ? (app.ev.action.preset || S().presets[0]?.id) : undefined }; return render();
      case 'evPreset': app.ev.action = { type: 'preset', preset: d.id }; return render();
      case 'evSave': {
        const problem = eventProblem(app.ev);
        if (problem) return toast(problem);
        cmd('event_save', { event: eventOut(app.ev) });
        return go('schedule');
      }
      case 'evDelete':
        if (await confirmBox('Delete this event?', describeEvent(eventOut(app.ev)), 'Delete', true)) { cmd('event_delete', { id: app.ev.id }); go('schedule'); }
        return;
      case 'libEdit': app.libEdit = !app.libEdit; return render();
      case 'albumPlay': cmd('play_album', { name: app.album }); return closeSheet();
      case 'albumShuffle': cmd('play_album', { name: app.album, shuffle: true }); return closeSheet();
      case 'wifi': return go('wifi');
      case 'idleScreens': return go('idle');
      case 'idlePhone': app.addKind = 'qr-idle'; return go('phone');
      case 'mute': return cmd('mute');
      case 'updateDl': return cmd('update_downloader');
      case 'undoChange':
        if (await confirmBox('Undo the last change?', 'The sign goes back to the version from before it. Videos, photos and settings stay.', 'Undo')) cmd('undo_change');
        return;
      case 'wake': return cmd('sleep', { on: false });
      case 'wifiRefresh': return loadWifi();
      case 'wifiOther': return startJoin(null);
      case 'wifiPhone': closeSheet(); return cmd('wifi_setup', { on: true });
      case 'wifiJoin': return joinWifi();
      case 'togglePw': app.join.show = !app.join.show; return render();
      case 'toggle': return cmd('toggle');
      case 'prev': return cmd('prev');
      case 'next': return cmd('next');
      case 'idle': cmd('stop'); return closeSheet();
      case 'playAll': cmd('play_videos'); return closeSheet();
      case 'shuffleAll': return shuffleBox();
      case 'shufflePhotos': cmd('play_album', { shuffle: true }); return closeSheet();
      case 'videos': app.libTab = 'videos'; return go('library');
      case 'photos': app.libTab = 'photos'; return go('library');
      case 'lights': return go('lights');
      case 'lightsPower': e.stopPropagation(); return cmd('lights', { on: !S().lights.on });   // live state: bind()'s copy goes stale
      case 'sleep': closeSheet(); return cmd('sleep', { on: true });
      case 'phone': app.addKind = 'qr'; return go('phone');
      case 'settings': return go('settings');
      case 'addVideo': app.addKind = SCREEN ? 'qr-add' : 'video'; return go(SCREEN ? 'phone' : 'add');
      case 'addPhotos': app.upAlbum = ''; app.addKind = SCREEN ? 'qr-add' : 'photos'; return go(SCREEN ? 'phone' : 'add');
      case 'addKindPick': app.addForm.kind = d.v; app.addForm.touched.kind = true;
        return $$('#vKind button').forEach(b => b.classList.toggle('on', b.dataset.v === d.v));
      case 'libKind': app.libKind = d.v; return render();
      case 'download': {
        const ex = app.addForm.info?.existing;
        if (ex && !d.again) {
          return confirmBox('This video is already on the sign',
            `“${ex.title}” is already in your library. Downloading it again replaces it, and its title, season and kind become what's filled in here.`,
            'Download again').then(ok => { if (ok) { t.dataset.again = '1'; t.click(); delete t.dataset.again; } });
        }
        const url = $('#url').value.trim();
        if (!url) return toast('Paste a video link first');
        cmd('download', { url, title: $('#vtitle').value.trim(), year: +$('#vyear').value || null, kind: app.addForm.kind });
        app.addForm = { url: '', title: '', year: null, kind: 'other', info: null, status: '', touched: {} };
        infoFor = '';
        app.libTab = 'videos'; return go('library');
      }
      case 'upload': return upload();
      case 'upClear': e.preventDefault(); return setUpFiles([]);
    }
  };
  bindSlider($('#vsBright'), { vertical: true, min: 1, live: v => cmd('brightness', { value: v }), commit: v => cmd('brightness', { value: v }) });
  bindSlider($('#vsVol'), { vertical: true, live: v => cmd('volume', { value: v }), commit: v => cmd('volume', { value: v }),
    tap: () => cmd('mute') });
  bindSlider($('#hsB'), { min: 1, pct: false, live: v => cmd('brightness', { value: v }), commit: v => cmd('brightness', { value: v }) });
  bindSlider($('#hsV'), { pct: false, live: v => cmd('volume', { value: v }), commit: v => cmd('volume', { value: v }) });
  bindSlider($('#hsBright'), { min: 1, pct: false, live: v => cmd('brightness', { value: v }), commit: v => cmd('brightness', { value: v }) });
  bindSlider($('#hsLB'), { pct: false, live: v => cmd('lights', { brightness: Math.round(v) }), commit: v => cmd('lights', { brightness: Math.round(v) }) });
  bindSlider($('#hsLS'), { min: 0.25, max: 3, pct: false, live: v => cmd('lights', { speed: +v.toFixed(2) }), commit: v => cmd('lights', { speed: +v.toFixed(2) }) });
  $('#hsBright')?._set?.(s.display.brightness);
  if (app.view === 'home' && !app.sys) loadSystem();
  // on-screen keyboard: act on finger-down so fast typing keeps up
  $('#kb')?.addEventListener('pointerdown', e => {
    const k = e.target.closest('[data-key]');
    if (!k) return;
    e.preventDefault();
    bumpAuto();
    pressKey(k.dataset.key);
  });
  $$('[data-input]').forEach(i => i.addEventListener('input', () => { app.join[i.dataset.input] = i.value; }));
  // phones and PCs: the event editor's date and time pickers, and renaming presets
  $$('[data-evin]').forEach(i => i.addEventListener('change', () => { if (app.ev) app.ev[i.dataset.evin] = i.value; }));
  $$('[data-presetname]').forEach(i => i.addEventListener('change', () => {
    if (i.value.trim()) cmd('preset_rename', { id: i.dataset.presetname, name: i.value.trim() });
  }));
  const urlIn = $('#url');
  if (urlIn) {
    const f = app.addForm;
    urlIn.addEventListener('input', () => { f.url = urlIn.value; clearTimeout(infoTimer); infoTimer = setTimeout(() => lookupVideo(urlIn.value), 500); });
    urlIn.addEventListener('change', () => lookupVideo(urlIn.value));
    $('#vtitle').addEventListener('input', e => { f.title = e.target.value; f.touched.title = true; });
    $('#vyear').addEventListener('input', e => { f.year = parseInt(e.target.value, 10) || null; f.touched.year = true; $('#vSeason').textContent = seasonLabel(f.year); });
  }
  const drop = $('#drop');
  if (drop) {
    $('#files').addEventListener('change', e => { addUpFiles(e.target.files); e.target.value = ''; });
    drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('over'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('over'));
    drop.addEventListener('drop', e => { e.preventDefault(); drop.classList.remove('over'); addUpFiles(e.dataTransfer.files); });
  }
  const idleDrop = $('#idleDrop');
  if (idleDrop) {
    $('#idleFile').addEventListener('change', e => { uploadIdle(e.target.files[0]); e.target.value = ''; });
    idleDrop.addEventListener('dragover', e => { e.preventDefault(); idleDrop.classList.add('over'); });
    idleDrop.addEventListener('dragleave', () => idleDrop.classList.remove('over'));
    idleDrop.addEventListener('drop', e => { e.preventDefault(); idleDrop.classList.remove('over'); uploadIdle(e.dataTransfer.files[0]); });
  }
  $('#restoreFile')?.addEventListener('change', async e => {
    const f = e.target.files[0], msg = $('#restoreMsg');
    if (!f) return;
    if (!await confirmBox('Restore this backup?', 'Your settings will be replaced, and missing videos will download again.', 'Restore')) return;
    msg.textContent = 'Restoring…';
    try {
      const r = await (await fetch('/api/restore', { method: 'POST', body: await f.text() })).json();
      if (r.waiting) waitBox();
      msg.textContent = r.waiting ? 'Tap Allow on the sign to restore it.' : r.ok ? `Restored${r.downloading ? `, downloading ${r.downloading} video${r.downloading === 1 ? '' : 's'}` : ''}.` : r.error;
    } catch { msg.textContent = 'Restore failed. Try again.'; }
  });
}

// A file with a change for this sign. Settings redraws parts of itself, so this listens on the whole page.
document.addEventListener('change', async e => {
  if (e.target.id !== 'changeFile') return;
  const f = e.target.files[0], say = t => { const m = $('#changeMsg'); if (m) m.textContent = t; };
  e.target.value = '';
  if (!f) return;
  if (f.size > 60 * 1048576) return say('That isn’t a file made for this sign');   // the server checks too
  say('Sending it to the sign…');
  try {
    const r = await (await fetch('/api/change', { method: 'POST', body: f })).json();
    if (r.waiting) waitBox();
    say(r.ok ? (r.waiting ? `“${r.title}”: ${r.text} Tap Allow on the sign to install it.` : 'Installing…') : r.error);
  } catch { say('The file didn’t reach the sign. Try again.'); }
});

// ----- Shuffle: pick which kinds of performance and which seasons to mix -----
// The picks are saved on the sign, so Shuffle at startup and scheduled shuffles use them too.
const shortSeason = y => `${y}-${String(y + 1).slice(2)}`;                // 2023 -> "2023-24"
function shuffleMix() {
  const m = S().shuffle || {};
  return { kinds: m.kinds?.length ? m.kinds : Object.keys(KINDS), seasons: m.seasons || [] };
}
function shuffleSummary() {
  const m = shuffleMix(), years = new Set(app.lib.videos.map(v => v.year).filter(Boolean));
  const seasons = m.seasons.filter(y => years.has(y));
  const parts = [];
  if (m.kinds.length < Object.keys(KINDS).length) parts.push(m.kinds.map(k => KINDS[k]).join(' + '));
  if (seasons.length) parts.push(seasons.length === 1 ? shortSeason(seasons[0]) : `${seasons.length} seasons`);
  return parts.join(' · ');
}
function shuffleBox() {
  const vids = app.lib.videos.filter(v => v.rotation !== false);
  const years = [...new Set(vids.map(v => v.year).filter(Boolean))].sort((a, b) => b - a);
  const mix = shuffleMix();
  const kinds = new Set(mix.kinds), seasons = new Set(mix.seasons.filter(y => years.includes(y)));
  const kindOk = v => kinds.has(v.kind || 'other'), seasonOk = v => !seasons.size || seasons.has(v.year);
  const d = document.createElement('div');
  d.className = 'dialog';
  const chip = (on, act, v, label, n) => `<button class="chip ${on ? 'on' : ''}" data-mix="${act}" data-v="${v}">${esc(label)} <i>${n}</i></button>`;
  const draw = () => {
    const n = vids.filter(v => kindOk(v) && seasonOk(v)).length;
    d.innerHTML = `<div class="box glass mix"><b>Shuffle videos</b><p>Pick what to mix. The sign remembers your picks.</p>
      <h4>Kind</h4><div class="mixChips">${Object.keys(KINDS).map(k =>
        chip(kinds.has(k), 'kind', k, KINDS[k], vids.filter(v => (v.kind || 'other') === k && seasonOk(v)).length)).join('')}</div>
      ${years.length > 1 ? `<h4>Season</h4><div class="mixChips">${chip(!seasons.size, 'season', 'all', 'All seasons', vids.filter(kindOk).length)}
        ${years.map(y => chip(seasons.has(y), 'season', y, shortSeason(y), vids.filter(v => v.year === y && kindOk(v)).length)).join('')}</div>` : ''}
      <div class="row"><button class="btn" data-a="cancel">Cancel</button>
        <button class="btn primary" data-a="go" ${n ? '' : 'disabled'}>${icon('shuffle')}${n ? `Shuffle ${n} video${n === 1 ? '' : 's'}` : 'No videos match'}</button></div></div>`;
  };
  d.addEventListener('click', e => {
    const m = e.target.closest('[data-mix]');
    if (m) {
      const v = m.dataset.v;
      if (m.dataset.mix === 'kind') {
        if (kinds.has(v)) { if (kinds.size > 1) kinds.delete(v); } else kinds.add(v);
      } else if (v === 'all') seasons.clear();
      else {
        const y = +v;
        seasons.has(y) ? seasons.delete(y) : seasons.add(y);
        if (seasons.size === years.length) seasons.clear();        // every season picked is the same as all
      }
      return draw();
    }
    const a = e.target.closest('[data-a]')?.dataset.a;
    if (!a && e.target !== d) return;
    if (a === 'go') {
      cmd('play_videos', { shuffle: true, kinds: [...kinds], seasons: [...seasons] });
      closeSheet();
    }
    d.remove();
  });
  draw();
  document.body.append(d);
}

// ----- albums: add photos, rename, delete (Edit on the album list, or press and hold an album) -----
async function albumAction(act, name) {
  const a = app.lib.albums.find(x => x.name === name);
  if (!a) return;
  if (act === 'open') { app.album = name; app.libEdit = false; return go('album'); }
  if (act === 'add') {
    app.upAlbum = name; app.addKind = SCREEN ? 'qr-add' : 'photos'; app.libEdit = false;
    return go(SCREEN ? 'phone' : 'add');
  }
  if (act === 'rename') {
    const n = await promptBox('Rename album', `${a.count} photo${a.count === 1 ? '' : 's'}`, 'Rename', name);
    const clean = (n || '').replace(/[^A-Za-z0-9 _-]/g, '').trim();
    if (!clean || clean === name) return;
    if (app.lib.albums.some(x => x.name === clean)) return toast('There’s already an album with that name');
    cmd('rename_album', { name, new: clean });
    if (app.album === name) app.album = clean;
    return;
  }
  if (act === 'delete') {
    const what = a.count ? `${name} and its ${a.count} photo${a.count === 1 ? '' : 's'} will be removed from the sign.` : `${name} is empty.`;
    if (await confirmBox('Delete this album?', what, 'Delete', true)) {
      cmd('delete_album', { name });
      if (app.view === 'album') { app.libEdit = false; app.libTab = 'photos'; go('library'); }
    }
  }
}
async function albumMenu(name) {
  const a = app.lib.albums.find(x => x.name === name);
  if (!a) return;
  const act = await choiceBox(name, `${a.count} photo${a.count === 1 ? '' : 's'}`, [
    ['open', 'Open'], ['add', 'Add photos'], ...(SCREEN ? [] : [['rename', 'Rename']]), ['delete', 'Delete', 'danger'], [null, 'Close']]);
  if (act) albumAction(act, name);
}
// Press and hold (or right-click) an album to get its menu
let longPressed = false, pressTimer = null, pressAt = null;
sheet.addEventListener('pointerdown', e => {
  const c = e.target.closest('[data-openalbum]');
  clearTimeout(pressTimer); longPressed = false;
  if (!c || e.button > 0) return;
  pressAt = [e.clientX, e.clientY];
  pressTimer = setTimeout(() => { longPressed = true; albumMenu(c.dataset.openalbum); }, 550);
});
sheet.addEventListener('pointermove', e => {
  if (pressAt && Math.hypot(e.clientX - pressAt[0], e.clientY - pressAt[1]) > 10) clearTimeout(pressTimer);
});
for (const ev of ['pointerup', 'pointercancel']) sheet.addEventListener(ev, () => { clearTimeout(pressTimer); pressAt = null; });
sheet.addEventListener('contextmenu', e => {
  const c = e.target.closest('[data-openalbum]');
  if (!c) return;
  e.preventDefault(); clearTimeout(pressTimer);
  if (!longPressed) { longPressed = true; albumMenu(c.dataset.openalbum); }
});

async function videoMenu(id) {
  const v = app.lib.videos.find(x => x.id === id);
  if (!v) return;
  const d = document.createElement('div');
  d.className = 'dialog';
  let kind = v.kind || 'other';
  d.innerHTML = `<div class="box glass"><b>${esc(v.title)}</b><p>${esc([seasonLabel(v.year), KINDS[kind]].filter(Boolean).join(' · '))}</p>
    ${SCREEN ? '' : `<div class="form" style="margin-bottom:16px;text-align:left"><input type="text" id="eTitle" value="${esc(v.title)}">
      <div class="row seasonRow"><input type="number" id="eYear" value="${esc(v.year || '')}" placeholder="Season start year">
        <span class="seasonLab" id="eSeason">${esc(seasonLabel(v.year))}</span></div>
      <div class="seg kindSeg" id="eKind">${kindSegHtml(kind, 'eKind')}</div></div>`}
    <div class="row"><button class="btn" data-a="cancel">Close</button>${SCREEN ? '' : '<button class="btn primary" data-a="save">Save</button>'}
    <button class="btn danger" data-a="del">${icon('trash-2')}Delete</button></div></div>`;
  $('#eYear', d)?.addEventListener('input', e => { $('#eSeason', d).textContent = seasonLabel(e.target.value); });
  d.addEventListener('click', async e => {
    const k = e.target.closest('[data-act="eKind"]');
    if (k) { e.stopPropagation(); kind = k.dataset.v; $$('#eKind button', d).forEach(b => b.classList.toggle('on', b === k)); return; }
    const a = e.target.closest('[data-a]')?.dataset.a;
    if (!a && e.target !== d) return;
    if (a === 'save') cmd('edit_video', { id, title: $('#eTitle', d).value, year: $('#eYear', d).value, kind });
    if (a === 'del') { d.remove(); if (await confirmBox('Delete this video?', v.title, 'Delete', true)) cmd('delete_video', { id }); return; }
    d.remove();
  });
  document.body.append(d);
}

async function upload() {
  let files = app.upFiles;
  const msg = $('#upMsg'), bar = $('#upBar'), album = $('#album').value.trim() || 'Photos';
  if (!files.length) return toast('Choose photos first');
  // Ask first if any are already in this album
  try {
    const c = await (await fetch('/api/upload/check', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ album, files: files.map(f => ({ name: f.name, size: f.size })) }) })).json();
    const nd = c.duplicates.length, nc = c.conflicts.length;
    if (nd || nc) {
      const parts = [];
      if (nd) parts.push(`${nd} of these ${nd === 1 ? 'is' : 'are'} already in “${album}”${nd <= 3 ? ` (${c.duplicates.join(', ')})` : ''}.`);
      if (nc) parts.push(`${nc} ${nc === 1 ? 'has' : 'have'} the same name as a different photo already there; ${nc === 1 ? 'it' : 'they'}'ll be saved alongside it with “(2)” added, never over it.`);
      const choice = await choiceBox('Some photos are already there', parts.join(' '), [
        ['cancel', 'Cancel'], ...(nd && nd < files.length ? [['skip', 'Skip duplicates']] : []), ['all', nd ? 'Upload all anyway' : 'Upload', 'primary']]);
      if (!choice || choice === 'cancel') return;
      if (choice === 'skip') { const dup = new Set(c.duplicates); files = files.filter(f => !dup.has(f.name)); }
    }
  } catch { /* the check is a courtesy: upload anyway if it fails */ }
  const fd = new FormData();
  fd.append('album', album);
  files.forEach(f => fd.append('file', f, f.name));
  msg.textContent = `Uploading ${files.length} photo${files.length === 1 ? '' : 's'}…`;
  bar.hidden = false; bar.firstElementChild.style.width = '0%';
  // XMLHttpRequest rather than fetch, for the progress bar
  const x = new XMLHttpRequest();
  x.open('POST', '/api/upload');
  x.upload.onprogress = e => { if (e.lengthComputable) bar.firstElementChild.style.width = `${(100 * e.loaded / e.total).toFixed(1)}%`; };
  x.onload = () => {
    bar.hidden = true;
    try {
      const n = JSON.parse(x.responseText).saved, name = album.replace(/[^A-Za-z0-9 _-]/g, '').trim() || 'Photos';
      app.upAlbum = album;
      msg.innerHTML = `Added ${n} photo${n === 1 ? '' : 's'} to ${esc(name)}. <button class="btn sm" data-openalbum="${esc(name)}">Open album</button>`;
      setUpFiles([]);
    }
    catch { msg.textContent = 'Upload failed. Try again.'; }
  };
  x.onerror = () => { bar.hidden = true; msg.textContent = 'Upload failed. Try again.'; };
  x.send(fd);
}

// ---------- start ----------
fetch('/api/lights/layout').then(r => r.json()).then(l => { app.layout = l; update(); });
if (!SCREEN && location.hash === '#add') { app.view = 'add'; app.addKind = 'video'; }
if (!SCREEN && location.hash === '#idle') app.view = 'idle';
connect();
