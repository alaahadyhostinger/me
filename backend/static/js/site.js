/* Site behaviour: theme + language (one shared state for header and footer), the login window
   (allauth's JSON API), passkeys, the payment window (Stripe embedded Checkout) and small helpers. */
(function () {
  'use strict';
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const t = (k) => window.amsI18n.t(k);
  const THEMES = ['ocean', 'midnight', 'sunset', 'graphite', 'evergreen', 'orchid'];

  /* ---------- Shared preferences (theme + language) ---------- */
  const prefs = {
    get theme() { return document.documentElement.dataset.theme; },
    setTheme(id) {
      if (!THEMES.includes(id)) return;
      document.documentElement.dataset.theme = id;
      try { localStorage.setItem('ams.theme', id); } catch (e) {}
      sync();
    },
    setLang(l) {
      if (!window.amsI18n.LANGS.includes(l)) return;
      try { localStorage.setItem('ams.lang', l); } catch (e) {}
      window.amsI18n.apply();
      sync();
    }
  };
  function sync() {          // every switcher (header and footer) shows the same state
    $$('[data-theme-pick]').forEach((b) => {
      const on = b.dataset.themePick === prefs.theme;
      b.classList.toggle('active', on);
      b.setAttribute('aria-checked', String(on));
      b.tabIndex = on ? 0 : -1;
    });
    $$('[data-lang-pick]').forEach((s) => { s.value = window.amsI18n.current(); });
  }
  $$('[data-theme-pick]').forEach((b) => {
    b.addEventListener('click', () => prefs.setTheme(b.dataset.themePick));
    b.addEventListener('keydown', (e) => {
      const rtl = document.documentElement.dir === 'rtl';
      const step = e.key === 'ArrowRight' ? (rtl ? -1 : 1) : e.key === 'ArrowLeft' ? (rtl ? 1 : -1) : 0;
      if (!step) return;
      e.preventDefault();
      const row = $$('[data-theme-pick]', b.parentElement);
      const next = row[(row.indexOf(b) + step + row.length) % row.length];
      prefs.setTheme(next.dataset.themePick); next.focus();
    });
  });
  $$('[data-lang-pick]').forEach((s) => s.addEventListener('change', () => prefs.setLang(s.value)));
  addEventListener('storage', (e) => {           // another tab changed it
    if (e.key === 'ams.theme' && e.newValue) { document.documentElement.dataset.theme = e.newValue; sync(); }
    if (e.key === 'ams.lang') { window.amsI18n.apply(); sync(); }
  });
  sync();

  /* ---------- Modals ---------- */
  function open(dialog) { if (dialog && !dialog.open) dialog.showModal(); }
  $$('dialog.modal').forEach((d) => {
    $$('[data-close]', d).forEach((b) => b.addEventListener('click', () => d.close()));
    d.addEventListener('click', (e) => { if (e.target === d) d.close(); });
  });

  /* ---------- Login window (django-allauth headless API, browser client) ---------- */
  const API = '/_allauth/browser/v1';
  const loginModal = $('#login-modal');
  function csrf() { const m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/); return m ? decodeURIComponent(m[1]) : ''; }
  async function api(path, method, body) {
    const r = await fetch(API + path, {
      method: method || 'GET', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
      body: body ? JSON.stringify(body) : undefined
    });
    let data = {};
    try { data = await r.json(); } catch (e) {}
    return { status: r.status, data };
  }
  function show(view) {
    if (!loginModal) return;
    $$('[data-view]', loginModal).forEach((s) => { s.hidden = s.dataset.view !== view; });
    $$('.form-error', loginModal).forEach((p) => { p.textContent = ''; });
    open(loginModal);
    const first = $(`[data-view="${view}"] input:not([type=hidden])`, loginModal);
    if (first) setTimeout(() => first.focus(), 30);
  }
  window.amsOpenLogin = show;
  $$('[data-open-login]').forEach((b) => b.addEventListener('click', (e) => { e.preventDefault(); show(b.dataset.openLogin || 'login'); }));
  $$('[data-goto]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); show(a.dataset.goto); }));
  // Social logins come back to the same page.
  $$('[data-social]').forEach((a) => { a.href += '&next=' + encodeURIComponent(location.pathname === '/' ? '/dashboard/' : location.pathname); });

  function errorText(res) {
    const errs = (res.data && res.data.errors) || [];
    if (errs.some((e) => e.code === 'altcha')) return t('auth.needCheck');
    return errs.map((e) => e.message).join(' ') || t('auth.failed');
  }
  function resetWidget(form) { const w = $('altcha-widget', form); if (w && w.reset) w.reset(); }
  function altchaValue(form) { const i = form.querySelector('input[name="altcha"]'); return i ? i.value : undefined; }

  function afterAuth(res) {
    // 200 = signed in. 401 with a pending flow = one more step (2FA code or email verification).
    if (res.status === 200) { location.assign(next()); return true; }
    const flows = (res.data.data && res.data.data.flows) || [];
    const pending = flows.find((f) => f.is_pending);
    if (res.status === 401 && pending) {
      if (pending.id === 'mfa_authenticate') { show('mfa'); return true; }
      if (pending.id === 'verify_email') { show('sent'); $('[data-msg]', loginModal).textContent = t('auth.sentVerify'); return true; }
    }
    return false;
  }
  function next() {
    const n = new URLSearchParams(location.search).get('next');
    if (n && n.startsWith('/') && !n.startsWith('//')) return n;
    return location.pathname === '/' ? '/dashboard/' : location.href;
  }

  $$('form[data-auth]', loginModal || document).forEach((form) => {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const kind = form.dataset.auth;
      const err = $('.form-error', form);
      const btn = $('button[type=submit]', form);
      err.textContent = '';
      const f = Object.fromEntries(new FormData(form).entries());
      if (kind === 'signup' && !f.terms) { err.textContent = t('auth.needTerms'); return; }
      const needsCheck = ['login', 'signup', 'forgot', 'reset'].includes(kind) && $('altcha-widget', form);
      if (needsCheck && !altchaValue(form)) { err.textContent = t('auth.needCheck'); return; }
      btn.disabled = true;
      let res;
      try {
        if (kind === 'login') res = await api('/auth/login', 'POST', { email: f.email, password: f.password, altcha: altchaValue(form) });
        else if (kind === 'signup') res = await api('/auth/signup', 'POST', { email: f.email, password: f.password, altcha: altchaValue(form) });
        else if (kind === 'forgot') res = await api('/auth/password/request', 'POST', { email: f.email, altcha: altchaValue(form) });
        else if (kind === 'reset') res = await api('/auth/password/reset', 'POST', { key: f.key, password: f.password, altcha: altchaValue(form) });
        else if (kind === 'mfa') res = await api('/auth/2fa/authenticate', 'POST', { code: (f.code || '').trim() });
      } catch (x) { res = { status: 0, data: {} }; }
      btn.disabled = false;
      if (needsCheck) resetWidget(form);
      if (kind === 'forgot' && (res.status === 200 || res.status === 401)) {
        show('sent'); $('[data-msg]', loginModal).textContent = t('auth.sentReset'); return;
      }
      if (afterAuth(res)) return;
      err.textContent = errorText(res);
    });
  });

  // Passkey sign-in: ask the server for options, let the browser sign, send the result back.
  const pk = $('[data-passkey]');
  if (pk) pk.addEventListener('click', async () => {
    const err = $('[data-view="login"] .form-error', loginModal);
    if (!window.webauthnJSON || !window.webauthnJSON.supported()) { err.textContent = t('auth.noPasskey'); return; }
    try {
      const opts = await api('/auth/webauthn/login', 'GET');
      const credential = await window.webauthnJSON.get(opts.data.data.request_options);
      const res = await api('/auth/webauthn/login', 'POST', { credential });
      if (!afterAuth(res)) err.textContent = errorText(res);
    } catch (x) { if (x && x.name !== 'NotAllowedError') err.textContent = t('auth.failed'); }
  });

  // Links from emails and redirects: /?reset=KEY, /?verify=KEY, /?login=1 or /?login=signup
  const q = new URLSearchParams(location.search);
  if (q.get('reset') && loginModal) { $('[data-view="reset"] input[name=key]').value = q.get('reset'); show('reset'); }
  else if (q.get('verify')) {
    api('/auth/email/verify', 'POST', { key: q.get('verify') }).then((res) => {
      if (!afterAuth(res)) show('login');
    });
  } else if (q.get('login')) show(q.get('login') === 'signup' ? 'signup' : 'login');

  /* ---------- Payment window (Stripe embedded Checkout) ---------- */
  const payModal = $('#payment-modal');
  let checkout = null;
  async function openPayment(plan) {
    const signedIn = JSON.parse(($('#is-signed-in') || {}).textContent || 'false');
    if (!signedIn) { show('signup'); return; }
    const err = $('.form-error', payModal);
    err.textContent = '';
    open(payModal);
    const key = payModal.dataset.stripeKey;
    if (!key) { err.textContent = t('pay.off'); return; }
    if (!window.Stripe) {
      await new Promise((ok, fail) => {
        const s = document.createElement('script');
        s.src = 'https://js.stripe.com/v3/'; s.onload = ok; s.onerror = fail;
        document.head.appendChild(s);
      }).catch(() => {});
    }
    if (!window.Stripe) { err.textContent = t('auth.failed'); return; }
    const r = await fetch('/billing/checkout', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() }, body: JSON.stringify({ plan })
    });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) { err.textContent = data.error || t('auth.failed'); return; }
    if (checkout) checkout.destroy();
    checkout = await window.Stripe(key).initEmbeddedCheckout({ fetchClientSecret: async () => data.clientSecret });
    checkout.mount('#checkout');
  }
  $$('[data-open-payment]').forEach((b) => b.addEventListener('click', (e) => { e.preventDefault(); openPayment(b.dataset.openPayment); }));
  if (payModal) payModal.addEventListener('close', () => { if (checkout) { checkout.destroy(); checkout = null; } });

  /* ---------- Dashboard: live card-address check ---------- */
  $$('[data-slug-input]').forEach((input) => {
    const out = $(input.dataset.slugInput);
    let timer;
    input.addEventListener('input', () => {
      input.value = input.value.toLowerCase().replace(/[^a-z0-9-]/g, '');
      clearTimeout(timer);
      timer = setTimeout(async () => {
        if (!input.value) { out.textContent = ''; return; }
        const r = await fetch(`/api/slug-check?slug=${encodeURIComponent(input.value)}&card=${input.dataset.card || ''}`);
        const d = await r.json();
        out.textContent = `${d.url} · ${d.message}`;
        out.className = 'slug-status ' + (d.ok ? 'ok' : 'bad');
      }, 250);
    });
  });

  // Confirm buttons (delete, remove)
  $$('form[data-confirm]').forEach((f) => f.addEventListener('submit', (e) => { if (!confirm(f.dataset.confirm)) e.preventDefault(); }));
})();
