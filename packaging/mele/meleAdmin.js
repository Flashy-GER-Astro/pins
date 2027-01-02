// Only the MeLE build includes this module. Keep the code in memory for one host.
import { rawHttp } from './api/core';

const protectionPath = '/system/admin-protection';
const routes = new Set([
  'POST /packages/indi3rdparty/install',
  'POST /packages/astap/stardatabases/install',
  'POST /updates/install',
  'POST /samba',
  'POST /system/time',
  'POST /system/power',
  'PUT /system/swap',
  'PUT /system/localization',
  'POST /wifi/connect',
  'POST /wifi/hotspot/settings',
  'PUT /wifi/mode',
  'POST /wifi/disable',
]);
let session;
let expiry;

function ask(host, disabling = false) {
  const de = navigator.language.startsWith('de');
  const hint = disabling
    ? (de ? 'Gib den aktuellen Admin-Code ein, um den Schutz auszuschalten.'
      : 'Enter the current admin code to turn protection off.')
    : (de ? 'Nur in einem vertrauenswürdigen Netz verwenden. Freigabe für 15 Minuten.'
      : 'Use only on a trusted network. Access lasts 15 minutes.');
  return new Promise((resolve) => {
    const dialog = document.createElement('dialog');
    dialog.className = 'tns-card text-content p-5 rounded-card mx-auto my-auto';
    dialog.style.maxWidth = 'min(92vw, 26rem)';
    dialog.innerHTML = `
      <form method="dialog" class="flex flex-col gap-4">
        <h3 class="tns-section-title">MeLE · <span></span></h3>
        <label class="flex flex-col gap-2">
          ${de ? 'MeLE-Admin-Code' : 'MeLE admin code'}
          <input autofocus required type="password" autocomplete="off" maxlength="20"
            pattern="[0-9a-f]{20}" class="rounded-control bg-surface-1 border border-line p-3">
        </label>
        <p class="text-sm">${hint}</p>
        <button class="tns-btn-primary" value="ok">${de ? 'Freigeben' : 'Unlock'}</button>
        <button formnovalidate value="cancel">${de ? 'Abbrechen' : 'Cancel'}</button>
      </form>`;
    dialog.querySelector('span').textContent = host;
    dialog.addEventListener('close', () => {
      const code = dialog.returnValue === 'ok' ? dialog.querySelector('input').value : '';
      dialog.remove();
      resolve(code);
    }, { once: true });
    document.body.append(dialog);
    dialog.showModal();
  });
}

export async function authorize(config) {
  if (!['put', 'post'].includes(config.method)) return;
  const url = new URL(config.url, config.baseURL || window.location.href);
  if (config.method === 'put' && url.pathname === protectionPath) {
    if (config.data?.enabled === false) {
      const code = await ask(url.host, true);
      if (!code) throw cancelled();
      config.headers['X-Pins-Admin'] = code;
    }
    if (session?.origin === url.origin) session = undefined;
    return;
  }
  if (!routes.has(config.method.toUpperCase() + ' ' + url.pathname)) return;
  if (await requiresCode(url, config)) {
    if (session?.origin !== url.origin || Date.now() >= session.until) {
      const code = await ask(url.host);
      if (!code) throw cancelled();
      session = { origin: url.origin, code, until: Date.now() + 900000 };
      clearTimeout(expiry);
      expiry = setTimeout(() => { session = undefined; }, 900000);
    }
    config.headers['X-Pins-Admin'] = session.code;
  }
  if (url.pathname === '/system/time') {
    config.data = { timestamp: Math.floor(Date.now() / 1000) };
  }
}

function cancelled() {
  return Object.assign(new Error('MeLE login cancelled'), { code: 'ERR_CANCELED' });
}

async function requiresCode(url, config) {
  try {
    const { data } = await rawHttp.get(new URL(protectionPath, url).href, {
      headers: { Authorization: config.headers.get('Authorization') },
      signal: config.signal,
      timeout: 5000,
    });
    return data?.enabled !== false;
  } catch (error) {
    if (error.response?.status === 404) return true;
    throw error;
  }
}

export function redact(config, status) {
  if (!config?.headers?.['X-Pins-Admin']) return;
  delete config.headers['X-Pins-Admin'];
  delete config.data;
  if (status === 403) session = undefined;
}
