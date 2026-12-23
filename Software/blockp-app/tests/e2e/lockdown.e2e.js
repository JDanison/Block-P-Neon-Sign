// Attacks the sign from a real browser, then uses it properly. Run by tests/test_ui_e2e.py against a
// throwaway server; prints one JSON line per check.
//   argv: port. The test's server (see lockdown_server.py) also listens on the next port up. Pages
//   opened there are the sign's own screen; pages on the first port are phones on the network.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), os = require('os'), path = require('path');
const PORT = process.argv[2], LAN = '127.0.0.1';
const PHONE = `http://${LAN}:${PORT}`, SIGN = `http://127.0.0.1:${+PORT + 1}`;
const out = (name, ok, info = '') => console.log(JSON.stringify({ name, ok, info: String(info).slice(0, 400) }));
const step = async (name, fn) => { try { const r = await fn(); out(name, r === true, r === true ? '' : JSON.stringify(r)); } catch (e) { out(name, false, e.message); } };

(async () => {
  // The bad website: a different address, open in a browser on the same network
  const evil = http.createServer((q, r) => { r.setHeader('Content-Type', 'text/html'); r.end('<!doctype html><title>evil</title><body>hi'); });
  await new Promise(r => evil.listen(0, '0.0.0.0', r));
  const EP = evil.address().port;
  // evil.test points at the sign's own address, as in DNS rebinding. Chrome's own local-network
  // check is off, so what's tested is the sign's defence and not the browser's.
  const b = await chromium.launch({ args: ['--no-proxy-server', `--host-resolver-rules=MAP evil.test ${LAN}`,
    '--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests'] });
  const errs = [];
  const open = async (url, opts) => {
    const p = await b.newPage(opts);
    p.setDefaultTimeout(5000);
    p.on('pageerror', e => errs.push(e.message));
    p.on('console', m => { if (/Content.Security.Policy/i.test(m.text())) errs.push(m.text()); });
    await p.goto(url);
    await p.waitForFunction(() => typeof app !== 'undefined' && app.state, null, { timeout: 15000 });
    return p;
  };
  const sign = await open(SIGN + '/?screen=1', { viewport: { width: 1280, height: 800 }, hasTouch: true });
  const phone = await open(PHONE + '/', { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  const volume = () => sign.evaluate(() => app.state.settings.audio.volume);
  const wait = ms => sign.waitForTimeout(ms);

  for (const [who, url] of [['another website', `http://${LAN}:${EP}/`], ['a website using the sign\'s address', `http://evil.test:${PORT}/`]]) {
    const bad = await b.newPage();
    if (who === 'another website') await bad.goto(url);
    else await step('a borrowed address gets nothing', async () => (await bad.goto(url)).status() === 403);
    await step(`${who}: commands do nothing`, async () => {
      const before = await volume();
      await bad.evaluate(async t => {
        const c = JSON.stringify({ type: 'volume', value: 97 });
        await fetch(t + '/api/cmd', { method: 'POST', mode: 'no-cors', body: c }).catch(() => {});
        navigator.sendBeacon(t + '/api/cmd', c);
        const f = document.createElement('form'), i = document.createElement('input'), fr = document.createElement('iframe');
        fr.name = 'x'; f.target = 'x'; f.method = 'POST'; f.enctype = 'text/plain'; f.action = t + '/api/cmd';
        i.name = '{"type":"volume","value":97,"a":"'; i.value = '"}'; f.append(i); document.body.append(fr, f); f.submit();
      }, who === 'another website' ? PHONE : '');
      await wait(700);
      return before !== 97 && await volume() === before;
    });
    await step(`${who}: can't open a live connection`, () => bad.evaluate(t => new Promise(r => {
      const w = new WebSocket(t.replace('http', 'ws') + '/api/ws');
      w.onmessage = e => r('got ' + String(e.data).slice(0, 80)); w.onclose = () => r(true);
    }), who === 'another website' ? PHONE : `http://evil.test:${PORT}`));
    await step(`${who}: can't read settings or the backup`, () => bad.evaluate(async t => {
      for (const u of ['/api/state', '/api/backup']) { try { const r = await fetch(t + u); if (r.ok) return u + ' was readable'; } catch { /* blocked */ } }
      return true;
    }, who === 'another website' ? PHONE : ''));
    await bad.close();
  }
  await step('another website: can\'t show the sign inside its own page', async () => {
    const bad = await b.newPage();
    await bad.goto(`http://${LAN}:${EP}/`);
    await bad.evaluate(t => { const f = document.createElement('iframe'); f.src = t; document.body.append(f); }, PHONE);
    await wait(800);
    const inside = await Promise.all(bad.frames().slice(1).map(f => f.evaluate(() => typeof app !== 'undefined').catch(() => false)));
    await bad.close();
    return inside.length === 1 && !inside[0];
  });

  await step('phone: everyday controls work without asking', async () => {
    await phone.evaluate(() => cmd('volume', { value: 55 })); await wait(400);
    return await volume() === 55 && !(await sign.$('.dialog'));
  });
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'bp-')), 'backup.json');
  const restore = async name => {
    fs.writeFileSync(file, JSON.stringify({ blockp_backup: 1, settings: { name }, videos: [] }));
    await phone.evaluate(() => go('settings')); await wait(300);
    await phone.setInputFiles('#restoreFile', file);
    await phone.tap('.dialog .btn.primary'); await wait(600);
  };
  const name = () => sign.evaluate(() => app.state.settings.name);
  await step('phone: a restore waits, and the phone says to tap the sign', async () => {
    await restore('First');
    return /tap Allow/i.test(await phone.textContent('.dialog.waiting')) && /Restore/.test(await sign.textContent('.dialog.approve')) && await name() !== 'First';
  });
  await step('sign: a tap in the first second doesn\'t count', async () => {
    await phone.evaluate(() => { cmd('approve', { id: app.state.approval.id, ok: true }); });
    const p2 = await open(SIGN + '/?screen=1', { viewport: { width: 1280, height: 800 }, hasTouch: true });   // a reloaded screen shows it again
    await p2.tap('.dialog.approve .primary'); await p2.close(); await wait(300);
    return await name() !== 'First' && !!(await sign.$('.dialog.approve'));
  });
  await step('phone opened with ?screen=1 still can\'t allow it', async () => {
    const p2 = await open(PHONE + '/?screen=1', { viewport: { width: 1280, height: 800 }, hasTouch: true });
    await wait(1200); await p2.tap('.dialog.approve .primary'); await wait(400); await p2.close();
    return await name() !== 'First';
  });
  await step('sign: Allow restores it and both boxes close', async () => {
    await sign.tap('.dialog.approve .primary'); await wait(600);
    return await name() === 'First' && !(await sign.$('.dialog')) && !(await phone.$('.dialog'));
  });
  await step('sign: Don\'t allow changes nothing', async () => {
    await restore('Second'); await wait(900);
    await sign.tap('.dialog.approve [data-a="0"]'); await wait(500);
    return await name() === 'First' && !(await sign.$('.dialog')) && !(await phone.$('.dialog'));
  });
  await step('sign: joining Wi-Fi on its own screen asks nothing', async () => {
    await sign.evaluate(() => cmd('wifi_connect', { ssid: 'Nowhere', password: 'x'.repeat(8) })); await wait(300);
    return !(await sign.$('.dialog.approve')) && await sign.evaluate(() => app.state.wifi.ssid === 'Nowhere');
  });
  out('no page errors', !errs.length, errs.join(' | '));
  await b.close(); evil.close();
})();
