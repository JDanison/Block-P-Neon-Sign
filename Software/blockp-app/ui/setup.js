'use strict';
// The phone's side of Wi-Fi setup (wifi_setup.py). Network names come from strangers' routers, so they
// only ever go in as text, never as HTML.
const main = document.getElementById('main');
function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}
const picture = html => el('template', { innerHTML: html }).content;           // for our own icons only
const ic = name => picture(`<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`);
function page(title, text, ...kids) {
  main.replaceChildren(el('h1', { className: 'rtitle', textContent: title }), el('p', { className: 'sub', textContent: text }), ...kids);
  document.body.scrollTop = 0;
}
const wide = (label, onclick, cls = '') => el('button', { type: 'button', className: `btn wide ${cls}`, onclick }, label);

async function ask() {
  const stop = new AbortController(), t = setTimeout(() => stop.abort(), 4000);
  try { return await (await fetch('/api/setup/networks', { signal: stop.signal })).json(); } finally { clearTimeout(t); }
}

async function pick() {
  let r;
  try { r = await ask(); }
  catch { return page('Lost the sign', 'Scan the code on the sign’s screen again.', wide('Try again', pick, 'gold')); }
  const row = (icon, name, end, onclick) => el('button', { className: 'item', onclick }, ic(icon), el('div', { className: 'k', textContent: name }), ...end);
  const list = el('div', { className: 'group' });
  for (const n of r.networks) list.append(row('wifi', n.ssid, n.secure ? [ic('lock'), ic('chevron-right')] : [el('span', { className: 'v', textContent: 'Open' }), ic('chevron-right')], () => password(n.ssid, n.secure)));
  list.append(row('plus', 'Other network…', [ic('chevron-right')], () => password(null, true)));
  page('Connect your sign', 'Pick your home Wi-Fi.', ...(r.message ? [el('div', { className: 'bad note', textContent: r.message })] : []), list);
}

function password(ssid, secure, problem = '') {
  const input = type => el('input', { type, autocapitalize: 'off', autocomplete: 'off', spellcheck: false });
  const name = input('text'), pw = input('password');
  const err = el('div', { className: 'bad', textContent: problem });
  err.setAttribute('role', 'alert');
  const go = el('button', { className: 'btn gold wide' }, 'Connect');
  const form = el('form', { noValidate: true });
  if (ssid === null) form.append(el('label', {}, 'Network name', name));
  if (secure) {
    const eye = el('button', { type: 'button', className: 'eye', onclick: () => {
      const show = pw.type === 'password';
      pw.type = show ? 'text' : 'password';
      eye.replaceChildren(ic(show ? 'eye-off' : 'eye'));
      eye.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    } }, ic('eye'));
    eye.setAttribute('aria-label', 'Show password');
    pw.setAttribute('aria-label', 'Password');
    form.append(el('label', {}, ssid === null ? 'Password (leave empty if it has none)' : 'Password', el('div', { className: 'pw' }, pw, eye)));
  }
  form.append(err, go);
  form.onsubmit = async e => {
    e.preventDefault();
    const net = ssid ?? name.value;
    if (!net.trim()) { err.textContent = 'Type the network’s name.'; return; }
    if (secure && pw.value.length < 8 && (ssid !== null || pw.value)) { err.textContent = 'Wi-Fi passwords have at least 8 characters.'; return; }
    go.disabled = true;
    go.replaceChildren(el('i', { className: 'spin' }), 'Sending…');
    let r;
    try {
      r = await (await fetch('/api/setup/join', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ssid: net, password: pw.value, hidden: ssid === null }) })).json();
    } catch { r = { error: 'The sign didn’t answer. Try again.' }; }
    if (!r.ok) { go.disabled = false; go.replaceChildren('Connect'); err.textContent = r.error; return; }
    document.activeElement?.blur();                        // puts the keyboard away
    joining(net, ssid, secure);
  };
  page(ssid ?? 'Other network', secure ? 'Type its Wi-Fi password.' : 'This network has no password.', form, wide('Pick another network', pick, 'back'));
  if (!problem) (ssid === null ? name : pw).focus();
}

// The sign has to leave this phone to join the Wi-Fi, so this page usually ends here. If the password was
// wrong and the phone comes back to the sign by itself, it carries on.
async function joining(net, ssid, secure) {
  const line = (mark, text) => el('div', { className: 'item' }, mark, el('div', { className: 'k', textContent: text }));
  const box = el('div', { className: 'joining' }, picture(neonP()), el('h1', { className: 'rtitle', textContent: `Joining ${net}` }),
    el('p', { className: 'sub', textContent: 'This usually takes about 10 seconds.' }),
    el('div', { className: 'group steps' }, line(ic('check'), secure ? 'Password sent to the sign' : 'Sent to the sign'), line(el('i', { className: 'spin' }), 'Look at the sign’s screen. It says when it’s connected.'),
      line(ic('info'), 'This page may close, and your phone goes back to your own Wi-Fi. That’s normal.')));
  main.replaceChildren(box);
  document.body.scrollTop = 0;
  await new Promise(ok => setTimeout(ok, 5000));
  while (box.isConnected) {
    try {
      const r = await ask();
      if (r.status === 'ready' && box.isConnected) return password(ssid, secure, r.message || 'That didn’t work. Try again.');
    } catch { /* the sign is away, as expected */ }
    await new Promise(ok => setTimeout(ok, 2000));
  }
}
pick();
