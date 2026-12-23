'use strict';
// The phone's side of Wi-Fi setup (wifi_setup.py). Network names come from strangers' routers, so they
// only ever go in as text, never as HTML.
const main = document.getElementById('main');
function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}
const page = (title, text, ...kids) => main.replaceChildren(el('h1', { textContent: title }), el('p', { textContent: text }), ...kids);

async function pick() {
  let nets;
  try { nets = (await (await fetch('/api/setup/networks')).json()).networks; }
  catch { return page('Lost the sign', 'Scan the code on the sign’s screen again.', el('button', { className: 'go', textContent: 'Try again', onclick: pick })); }
  const list = el('div', { className: 'list' });
  for (const n of nets) {
    list.append(el('button', { onclick: () => password(n.ssid, n.secure) },
      el('b', { textContent: n.ssid }), el('span', { textContent: n.secure ? (n.signal > 40 ? '' : 'Weak') : 'Open' })));
  }
  list.append(el('button', { onclick: () => password(null, true) }, el('b', { textContent: 'Other network…' })));
  page('Connect your sign', 'Pick your home Wi-Fi.', list);
}

function password(ssid, secure) {
  const name = el('input', { type: 'text', autocapitalize: 'off', autocomplete: 'off', spellcheck: false });
  const pw = el('input', { type: 'password', autocapitalize: 'off', autocomplete: 'off', spellcheck: false });
  const err = el('div', { id: 'err' });
  err.setAttribute('role', 'alert');
  const go = el('button', { className: 'go', textContent: 'Connect' });
  const form = el('form', { noValidate: true });
  if (ssid === null) form.append(el('label', {}, 'Network name', name));
  if (secure) {
    const show = el('input', { type: 'checkbox', onchange: () => { pw.type = show.checked ? 'text' : 'password'; } });
    form.append(el('label', {}, ssid === null ? 'Password (leave empty if it has none)' : 'Password', pw), el('label', { className: 'show' }, show, 'Show password'));
  }
  form.append(err, go);
  form.onsubmit = async e => {
    e.preventDefault();
    const net = ssid ?? name.value;
    if (!net.trim()) { err.textContent = 'Type the network’s name.'; return; }
    if (secure && pw.value.length < 8 && (ssid !== null || pw.value)) { err.textContent = 'Wi-Fi passwords have at least 8 characters.'; return; }
    go.disabled = true;
    let r;
    try {
      r = await (await fetch('/api/setup/join', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ssid: net, password: pw.value, hidden: ssid === null }) })).json();
    } catch { r = { error: 'The sign didn’t answer. Try again.' }; }
    if (!r.ok) { go.disabled = false; err.textContent = r.error; return; }
    page('Look at the sign', `It’s joining ${net} now. Its screen says when it’s connected, or shows the code again if the password was wrong. Your phone goes back to your own Wi-Fi by itself.`);
  };
  page(ssid ?? 'Other network', secure ? 'Type its Wi-Fi password.' : 'This network has no password.', form,
    el('button', { className: 'back', textContent: 'Pick another network', onclick: pick }));
  (ssid === null ? name : pw).focus();
}
pick();
