// End-to-end check of the Library in a real browser: a PC browser (mouse), a phone (touch) and the
// sign's own screen (touch). Run by tests/test_ui_e2e.py against a throwaway server with made-up
// videos and photos; prints one JSON line per check. Needs Node with Playwright and Chromium.
const { chromium } = require('playwright');
const path = require('path');
const BASE = process.argv[2], PIC = process.argv[3];
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok, info: String(info).slice(0, 400) }));

const LAYOUTS = {
  pc: { viewport: { width: 1280, height: 800 } },
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true },
  sign: { viewport: { width: 1280, height: 800 }, hasTouch: true },
};

async function layout(b, name) {
  const screen = name === 'sign', touch = name !== 'pc';
  const p = await b.newPage(LAYOUTS[name]);
  p.setDefaultTimeout(4000);
  const errs = [];
  p.on('pageerror', e => errs.push(e.message));
  const wait = ms => p.waitForTimeout(ms);
  const act = sel => touch ? p.tap(sel) : p.click(sel);
  const st = () => p.evaluate(() => ({ mode: app.state.player.mode, cur: currentItem()?.id || null,
    queue: app.state.player.queue.map(i => i.id) }));
  const albums = () => p.evaluate(() => Object.fromEntries(app.lib.albums.map(a => [a.name, a.photos.map(x => x.id.split('/').pop())])));
  const step = async (what, fn) => {
    try { const r = await fn(); out(`${name}: ${what}`, r !== false, r === false ? 'check failed' : ''); }
    catch (e) { out(`${name}: ${what}`, false, e.message.split('\n').filter(l => /intercept|waiting for/.test(l)).slice(-2).join(' ')); }
  };
  const openMenu = async () => {
    if (screen && !(await p.evaluate(() => document.body.classList.contains('open')))) { await p.tap('#tapzone'); await wait(700); }
  };
  const library = async tab => { await openMenu(); await p.evaluate(t => { app.libTab = t; app.libEdit = false; go('library'); }, tab); await wait(300); };
  const openAlbum = async a => { await library('photos'); await act(`[data-openalbum="${a}"]`); await wait(300); };
  const answer = async text => { await p.fill('.dialog input', text); await p.click('.dialog [data-a="1"]'); await wait(700); };
  const confirm = async () => { await act('.dialog .btn.danger'); await wait(700); };
  const hold = async sel => {
    const box = await (await p.$(sel)).boundingBox();
    await p.mouse.move(box.x + box.width / 2, box.y + box.height / 3);
    await p.mouse.down(); await wait(800); await p.mouse.up(); await wait(300);
  };

  await p.goto(BASE + (screen ? '/?screen=1' : '/'));
  await p.waitForFunction(() => typeof app !== 'undefined' && app.state && app.lib, null, { timeout: 15000 });

  // ----- videos -----
  await step('library shows the videos', async () => { await library('videos'); return (await p.$$('[data-play]')).length === 4; });
  await step('kind filter shows only halftime', async () => {
    await act('[data-act="libKind"][data-v="halftime"]'); await wait(200);
    const n = (await p.$$('[data-play]')).length;
    await act('[data-act="libKind"][data-v="all"]'); await wait(200);
    return n === 2;
  });
  await step('Shuffle picker plays only the picked kind', async () => {
    await act('[data-act="shuffleAll"]'); await wait(200);
    await act('[data-mix="kind"][data-v="pregame"]'); await act('[data-mix="kind"][data-v="other"]');
    await act('.dialog [data-a="go"]'); await wait(600);
    const s = await st();
    return s.mode === 'playing' && s.queue.length === 2 && s.queue.every(id => id.startsWith('half'));
  });
  await step('Shuffle picker remembers the pick', async () => {
    await library('videos');
    await act('[data-act="shuffleAll"]'); await wait(200);
    const on = await p.$$eval('[data-mix="kind"].on', els => els.map(e => e.dataset.v));
    await act('.dialog [data-a="cancel"]'); await wait(200);
    await p.evaluate(() => cmd('settings', { patch: { shuffle: { kinds: ['halftime', 'pregame', 'other'], seasons: [] } } }));
    await wait(300);
    return on.join() === 'halftime' && !(await p.$('.dialog'));
  });
  await step('tapping a video plays it', async () => {
    await library('videos'); await act('[data-play="pre1"]'); await wait(400);
    return (await st()).cur === 'pre1';
  });
  await step('Edit switches a video out of Play all and back', async () => {
    await library('videos'); await act('[data-act="libEdit"]'); await wait(200);
    await act('[data-rot="other1"]'); await wait(500);
    const off = await p.evaluate(() => app.lib.videos.find(v => v.id === 'other1').rotation === false);
    await act('[data-rot="other1"]'); await wait(500);
    const on = await p.evaluate(() => app.lib.videos.find(v => v.id === 'other1').rotation !== false);
    await act('[data-act="libEdit"]'); await wait(200);
    return off && on;
  });

  // ----- photos -----
  const A = { pc: 'PC Album', phone: 'Phone Album', sign: 'Sign Album' }[name];
  if (!screen) await step('uploading photos makes a new album', async () => {
    await library('photos'); await act('[data-act="addPhotos"]'); await wait(300);
    await p.fill('#album', `${A} New`);
    await p.setInputFiles('#files', [PIC, PIC.replace('a.jpg', 'b.jpg')]); await wait(300);
    await act('[data-act="upload"]'); await wait(1500);
    return (await albums())[`${A} New`]?.length === 2;
  });
  await step('album list Edit shows add, rename and delete per album', async () => {
    await library('photos'); await act('[data-act="libEdit"]'); await wait(200);
    const n = await p.$$eval('[data-albumact]', els => els.map(e => e.dataset.albumact));
    return n.includes('add') && n.includes('delete') && (screen || n.includes('rename'));
  });
  if (!screen) await step('renaming an album from the list', async () => {
    await act(`[data-albumact="rename"][data-name="${A} New"]`); await wait(200);
    await answer(`${A} Renamed`);
    return Object.keys(await albums()).includes(`${A} Renamed`);
  });
  await step('Add photos on an album goes to the right place', async () => {
    await act(`[data-albumact="add"][data-name="${A}"]`); await wait(400);
    if (screen) return await p.evaluate(() => app.view === 'phone' && app.addKind === 'qr-add');
    return (await p.inputValue('#album')) === A;
  });
  await step('album opens with its photos', async () => { await openAlbum(A); return (await p.$$('.ph[data-photo]')).length === 3; });
  await step('tapping a photo shows it on the sign', async () => {
    const id = await p.$eval('.ph[data-photo]:nth-child(2)', e => e.dataset.photo);
    await act('.ph[data-photo]:nth-child(2)'); await wait(500);
    const s = await st();
    return s.mode === 'playing' && s.cur === id;
  });
  if (screen) await openAlbum(A);
  await step('Edit in an album shows delete (and rename) on each photo', async () => {
    await act('[data-act="libEdit"]'); await wait(200);
    return (await p.$$('[data-delphoto]')).length === 3 && (await p.$$('[data-renphoto]')).length === (screen ? 0 : 3)
      && (await p.$$('.ph[data-photo]')).length === 0;
  });
  if (!screen) await step('renaming a photo', async () => {
    await act(`[data-renphoto="${A}/p0.jpg"]`); await wait(200);
    await answer('Senior Night');
    return (await albums())[A].includes('Senior Night.jpg');
  });
  await step('deleting the photo on screen removes it and the slideshow moves on', async () => {
    const cur = (await st()).cur;
    await act(`[data-delphoto="${cur}"]`); await wait(200); await confirm();
    const s = await st();
    return (await albums())[A].length === 2 && !s.queue.includes(cur) && s.cur && s.cur !== cur;
  });
  await step('deleting the last photos keeps the album, now empty', async () => {
    for (let i = 0; i < 2; i++) { await act('[data-delphoto]'); await wait(200); await confirm(); }
    const empty = await p.$eval('.empty', e => e.textContent);
    return (await albums())[A]?.length === 0 && /No photos in this album/.test(empty) && (await st()).mode === 'idle';
  });
  await step(`${touch ? 'press and hold' : 'right-click'} an album for its menu, then delete it`, async () => {
    await library('photos');
    const sel = `[data-openalbum="${A}"]`;
    if (touch) await hold(sel); else { await p.click(sel, { button: 'right' }); await wait(300); }
    const labels = await p.$$eval('.dialog .btn', els => els.map(e => e.textContent));
    await p.click('.dialog .btn.danger'); await wait(200);   // Delete in the menu
    await confirm();                                          // and confirm
    return labels.includes('Add photos') && !Object.keys(await albums()).includes(A) && (await p.evaluate(() => app.view)) === 'library';
  });
  if (!screen) await step('deleting an album from the list', async () => {
    await library('photos'); await act('[data-act="libEdit"]'); await wait(200);
    await act(`[data-albumact="delete"][data-name="${A} Renamed"]`); await wait(200); await confirm();
    return !Object.keys(await albums()).includes(`${A} Renamed`);
  });

  // ----- idle -----
  await step('Idle screen stops playback', async () => {
    await p.evaluate(() => cmd('play_videos')); await wait(400);
    await openMenu(); await p.evaluate(() => go('home')); await wait(300);
    await act('[data-act="idle"]'); await wait(500);
    await openMenu();
    const label = await p.$eval('#now .lbl', e => e.textContent);
    return (await st()).mode === 'idle' && /idle/i.test(label);
  });
  out(`${name}: no page errors`, !errs.length, errs.join(' | '));
  await p.close();
}

(async () => {
  const b = await chromium.launch();
  try { for (const name of (process.argv[4] ? [process.argv[4]] : Object.keys(LAYOUTS))) await layout(b, name); }
  finally { await b.close(); }
})();
