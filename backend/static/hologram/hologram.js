/* Hologram business card viewer, shared by every card at /<username>.
   The page puts the card's settings in <script type="application/json" id="card-config">. */
'use strict';
const CONFIG = Object.assign({
  idleSrc: '', greetingSrc: '', saveContactCue: null, cueGlowSeconds: 3,
  socials: [], questions: [],
  dotColor: [92, 255, 200], backdrop: [217, 217, 217], keyThreshold: 70, cols: 96, feetAt: 0.94,
  eventUrl: null,
  text: {}
}, JSON.parse(document.getElementById('card-config').textContent));
const T = Object.assign({
  hear: 'Tap to hear me', playing: 'Playing… tap to stop', greetingSoon: 'Greeting coming soon',
  answerSoon: 'That answer is coming soon', lock: 'Lock me here', unlock: 'Unlock', locked: 'Locked in place',
  needHttps: 'Camera needs a secure (https) page', camDeclined: 'Camera permission was declined',
  noCam: 'No camera available', opensNewTab: 'opens in a new tab'
}, window.amsT ? window.amsT('card') : {}, CONFIG.text);

// The card's brand colour drives the dots, buttons, beam and disc.
document.documentElement.style.setProperty('--holo', `rgb(${CONFIG.dotColor.join(',')})`);
document.documentElement.style.setProperty('--holo-rgb', CONFIG.dotColor.join(', '));

// Privacy-friendly counters: no cookies, no IDs, just "this button was used" per day.
function track(kind, detail) {
  if (!CONFIG.eventUrl) return;
  const body = new Blob([JSON.stringify({ k: kind, d: detail || '' })], { type: 'application/json' });
  if (!(navigator.sendBeacon && navigator.sendBeacon(CONFIG.eventUrl, body))) {
    fetch(CONFIG.eventUrl, { method: 'POST', body, keepalive: true, credentials: 'omit' }).catch(() => {});
  }
}

/* ---------- Elements ---------- */
const $ = (id) => document.getElementById(id);
const stage = $('stage'), holo = $('holo'), dust = $('dust'), beam = $('beam'), disc = $('disc');
const hearBtn = $('hear'), saveBtn = $('save'), toastEl = $('toast'), startBtn = $('start');
const arBtn = $('arBtn'), lockBtn = $('lockBtn'), exitBtn = $('exitBtn'), sizeInput = $('size');
const idle = $('idle'), clip = $('clip'), cam = $('cam');
const hctx = holo.getContext('2d');
const dctx = dust.getContext('2d');
const sample = document.createElement('canvas');
const sctx = sample.getContext('2d', { willReadFrequently: true });
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

if (CONFIG.idleSrc) idle.src = CONFIG.idleSrc;

let active = idle;            // video currently shown as the hologram
let clipOwner = null;         // the button that started the clip playing
let fade = 1, fadeTarget = 1; // hologram visibility during switches
let W = 0, H = 0, dpr = 1;
let base = { x: 0, y: 0, w: 0, h: 0, feetX: 0, feetY: 0 };   // projector placement
let frame = { x: 0, y: 0, w: 0, h: 0 };                       // where the hologram is drawn now
const ar = { on: false, locked: false, dx: 0, dy: 0, scale: 0.75, stream: null };

/* ---------- Layout ---------- */
function layout() {
  W = innerWidth; H = innerHeight;
  dpr = Math.min(devicePixelRatio || 1, 2);
  for (const c of [holo, dust]) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  hctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  dctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  const d = disc.getBoundingClientRect();
  const feetY = d.top + d.height * 0.5;
  const topY = hearBtn.getBoundingClientRect().bottom + 10;
  const v = active.videoWidth ? active : idle;
  const aspect = v.videoWidth ? v.videoWidth / v.videoHeight : 9 / 16;

  let h = (feetY - topY) / CONFIG.feetAt;
  let w = h * aspect;
  if (w > W * 0.98) { w = W * 0.98; h = w / aspect; }
  base = { w, h, x: (W - w) / 2, y: feetY - CONFIG.feetAt * h, feetX: W / 2, feetY };

  beam.style.top = Math.max(0, base.y) + 'px';
  beam.style.height = Math.max(0, feetY - Math.max(0, base.y)) + 'px';
  beam.style.width = Math.min(W, Math.max(d.width * 2.6, w * 1.15)) + 'px';

  placeFrame();
  placeSocials();
}

// Projector view uses the base placement; AR mode moves and scales it around the feet.
function placeFrame() {
  const s = ar.on ? ar.scale : 1;
  const w = base.w * s, h = base.h * s;
  const fx = base.feetX + (ar.on ? ar.dx : 0);
  const fy = base.feetY + (ar.on ? ar.dy : 0);
  const next = { w, h, x: fx - w / 2, y: fy - CONFIG.feetAt * h };
  const resized = Math.round(next.w * dpr) !== dots.width || Math.round(next.h * dpr) !== dots.height;
  frame = next;
  if (resized) sizeDots();
}
addEventListener('resize', layout);
idle.addEventListener('loadedmetadata', layout);

/* ---------- Dot hologram ----------
   Each video frame is shrunk to one pixel per dot, the backdrop is keyed out and the rest tinted
   mint (tiny "tint" canvas). That is scaled up twice: smoothly for the glow, and blocky then cut
   through a repeating circle pattern for the dots. A few draw calls per frame keeps phones smooth. */
const [cr, cg, cb] = CONFIG.dotColor;
const tint = document.createElement('canvas');
const tctx = tint.getContext('2d');
const dots = document.createElement('canvas');
const dotctx = dots.getContext('2d');
let tintData = null;
let lastSampled = { video: null, time: -1 };

const TILE = 32;
const tile = document.createElement('canvas');
tile.width = tile.height = TILE;
{
  const t = tile.getContext('2d');
  const g = t.createRadialGradient(TILE / 2, TILE / 2, 0, TILE / 2, TILE / 2, TILE * 0.42);
  g.addColorStop(0, '#fff'); g.addColorStop(0.55, 'rgba(255,255,255,.95)'); g.addColorStop(1, 'rgba(255,255,255,0)');
  t.fillStyle = g; t.fillRect(0, 0, TILE, TILE);
}
let dotPattern = null;

function sizeDots() {
  dots.width = Math.max(1, Math.round(frame.w * dpr));
  dots.height = Math.max(1, Math.round(frame.h * dpr));
  dotPattern = dotctx.createPattern(tile, 'repeat');
  dotPattern.setTransform(new DOMMatrix().scale(dots.width / CONFIG.cols / TILE));
  lastSampled = { video: null, time: -1 };   // resizing cleared the dots; redraw them
}

function drawHologram() {
  const v = active;
  hctx.clearRect(0, 0, W, H);
  if (v.readyState < 2 || !v.videoWidth) return;
  if (v.currentTime !== lastSampled.time || v !== lastSampled.video) {
    sampleFrame(v);
    lastSampled = { video: v, time: v.currentTime };
  }
  // Glow: smooth upscale underneath, then the dots on top.
  const pad = frame.w / CONFIG.cols * 1.5;
  hctx.imageSmoothingEnabled = true;
  hctx.globalCompositeOperation = 'lighter';
  hctx.globalAlpha = ar.on ? 0.45 : 0.32;
  hctx.drawImage(tint, frame.x - pad, frame.y - pad, frame.w + pad * 2, frame.h + pad * 2);
  hctx.globalAlpha = 1;
  hctx.drawImage(dots, frame.x, frame.y, frame.w, frame.h);
  hctx.globalCompositeOperation = 'source-over';
}

// Reads the video only when it has moved on to a new frame.
function sampleFrame(v) {
  const cols = CONFIG.cols;
  const rows = Math.round(cols * v.videoHeight / v.videoWidth);
  if (sample.width !== cols || sample.height !== rows) {
    sample.width = tint.width = cols; sample.height = tint.height = rows;
    tintData = tctx.createImageData(cols, rows);
  }
  sctx.drawImage(v, 0, 0, cols, rows);
  const px = sctx.getImageData(0, 0, cols, rows).data;
  const out = tintData.data;
  const [br, bg, bb] = CONFIG.backdrop;
  const thr = CONFIG.keyThreshold;

  for (let i = 0; i < px.length; i += 4) {
    const r = px[i], g = px[i + 1], b = px[i + 2];
    const dist = Math.abs(r - br) + Math.abs(g - bg) + Math.abs(b - bb);
    out[i] = cr; out[i + 1] = cg; out[i + 2] = cb;
    if (dist < thr) { out[i + 3] = 0; continue; }
    const edge = Math.min(1, (dist - thr) / 50);
    // Dark clothes still need to read, so lift shadows instead of dropping them.
    const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    out[i + 3] = 255 * edge * (0.2 + 0.8 * Math.pow(lum, 0.6));
  }
  tctx.putImageData(tintData, 0, 0);

  // Dots: blocky upscale, then keep only the circles.
  dotctx.globalCompositeOperation = 'copy';
  dotctx.imageSmoothingEnabled = false;
  dotctx.drawImage(tint, 0, 0, dots.width, dots.height);
  dotctx.globalCompositeOperation = 'destination-in';
  dotctx.fillStyle = dotPattern;
  dotctx.fillRect(0, 0, dots.width, dots.height);
}

/* ---------- Social icons ---------- */
const ICONS = {
  linkedin: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="3" y="9" width="3.6" height="12" rx=".6"/><circle cx="4.8" cy="4.8" r="2.1"/><path d="M9.5 9h3.4v1.7c.6-1.1 2-2 3.9-2 3.3 0 4.2 2.1 4.2 5.1V21h-3.6v-6.3c0-1.6-.4-2.7-1.9-2.7-1.6 0-2.4 1.2-2.4 2.9V21H9.5z"/></svg>',
  website: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z"/></svg>',
  instagram: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.3" cy="6.7" r="1.1" fill="currentColor" stroke="none"/></svg>',
  x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M4.5 4.5l15 15M19.5 4.5l-15 15"/></svg>',
  youtube: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2.5" y="5.5" width="19" height="13" rx="4" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M10 9.2v5.6l4.8-2.8z" fill="currentColor"/></svg>'
};
const socialEls = CONFIG.socials.map((s, i) => {
  const a = document.createElement('a');
  a.className = 'social';
  a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
  a.setAttribute('aria-label', `${s.name} (${T.opensNewTab})`);
  a.addEventListener('click', () => track('social', s.icon));
  a.style.setProperty('--delay', (0.5 + i * 0.22) + 's');
  a.style.setProperty('--bob-delay', (-i * 0.9) + 's');
  a.innerHTML = `<span class="bob">${ICONS[s.icon] || ICONS.website}</span>`;
  return a;
});

// Alternate left/right beside the hologram, top to bottom; each starts its rise from the disc.
function placeSocials() {
  const n = socialEls.length;
  if (!n) return;
  const rowsN = Math.ceil(n / 2);
  const gap = Math.min(78, base.h * 0.12);
  const midY = base.y + base.h * 0.48;
  const firstY = midY - (rowsN - 1) * gap / 2;
  const side = Math.max(34, Math.min(W * 0.11, (W - base.w * 0.62) / 2 - 8));
  socialEls.forEach((a, i) => {
    const x = i % 2 === 0 ? side : W - side;
    const y = firstY + Math.floor(i / 2) * gap;
    a.style.left = x + 'px'; a.style.top = y + 'px';
    a.style.setProperty('--dx', (base.feetX - x) + 'px');
    a.style.setProperty('--dy', (base.feetY - y) + 'px');
  });
}

/* ---------- Dust ---------- */
const motes = Array.from({ length: reduceMotion ? 25 : 70 }, () => newMote(true));
function newMote(anyY) {
  return {
    x: Math.random(), y: anyY ? Math.random() : 1.05,
    r: 0.4 + Math.random() * 1.3,
    vy: 0.004 + Math.random() * 0.012,
    vx: (Math.random() - 0.5) * 0.004,
    a: 0.15 + Math.random() * 0.5,
    tw: Math.random() * Math.PI * 2
  };
}
function drawDust(dt, t) {
  dctx.clearRect(0, 0, W, H);
  for (const m of motes) {
    m.y -= m.vy * dt * (reduceMotion ? 0.3 : 1);
    m.x += m.vx * dt + Math.sin(t / 1600 + m.tw) * 0.00015 * dt;
    if (m.y < -0.05) Object.assign(m, newMote(false));
    // Brighter inside the beam (or around the hologram in AR), faint elsewhere
    const cx = ar.on ? (frame.x + frame.w / 2) / W : 0.5;
    const inBeam = Math.max(0, 1 - Math.abs(m.x - cx) / 0.32);
    const alpha = m.a * (0.25 + 0.75 * inBeam) * (0.6 + 0.4 * Math.sin(t / 500 + m.tw));
    dctx.fillStyle = `rgba(${cr},${cg},${cb},${alpha.toFixed(3)})`;
    dctx.beginPath();
    dctx.arc(m.x * W, m.y * H, m.r, 0, Math.PI * 2);
    dctx.fill();
  }
}

/* ---------- Flicker ---------- */
let flickerUntil = 0, nextFlicker = performance.now() + 2500;
function flicker(t) {
  let o = 0.94 + 0.04 * Math.sin(t / 90);          // constant faint shimmer
  let shift = 0;
  if (!reduceMotion) {
    if (t > nextFlicker) { flickerUntil = t + 80 + Math.random() * 140; nextFlicker = t + 2500 + Math.random() * 5000; }
    if (t < flickerUntil) { o *= 0.55 + Math.random() * 0.35; shift = (Math.random() - 0.5) * 6; }
  }
  holo.style.opacity = (o * fade).toFixed(3);
  holo.style.transform = shift ? `translateX(${shift.toFixed(1)}px)` : '';
}

/* ---------- Save Contact cue ---------- */
function updateCue() {
  const cue = CONFIG.saveContactCue;
  const on = active === clip && clipOwner === hearBtn && cue != null && !clip.paused &&
             clip.currentTime >= cue && clip.currentTime < cue + CONFIG.cueGlowSeconds;
  saveBtn.classList.toggle('cue', on);
}

/* ---------- Main loop ---------- */
let last = performance.now();
function tick(t) {
  const dt = Math.min(50, t - last); last = t;
  fade += (fadeTarget - fade) * Math.min(1, dt / 120);
  drawHologram();
  drawDust(dt / 16.7, t);
  flicker(t);
  updateCue();
  requestAnimationFrame(tick);
}

/* ---------- Playing the greeting and answers ---------- */
function wait(ms) { return new Promise((r) => setTimeout(r, ms)); }

async function playClip(src, owner, missingMsg) {
  if (active === clip) await backToIdle();
  const url = new URL(src, location.href).href;
  if (clip.src !== url) { clip.src = src; clip.preload = 'auto'; }
  clip.currentTime = 0;
  clip.muted = false;
  const playing = clip.play();          // called inside the tap so sound is allowed
  clipOwner = owner;
  owner.classList.add('playing');
  owner.setAttribute('aria-pressed', 'true');
  if (owner === hearBtn) owner.querySelector('span').textContent = T.playing;
  try {
    await playing;
  } catch {
    resetOwner();
    toast(missingMsg);
    return;
  }
  fadeTarget = 0; await wait(220);
  active = clip; idle.pause(); layout();
  fadeTarget = 1;
}

function resetOwner() {
  if (!clipOwner) return;
  clipOwner.classList.remove('playing');
  clipOwner.setAttribute('aria-pressed', 'false');
  if (clipOwner === hearBtn) hearBtn.querySelector('span').textContent = T.hear;
  clipOwner = null;
}

async function backToIdle() {
  resetOwner();
  saveBtn.classList.remove('cue');
  if (active !== clip) { clip.pause(); return; }
  fadeTarget = 0; await wait(260);
  clip.pause();
  active = idle; layout();
  idle.play().catch(() => {});
  fadeTarget = 1;
}
clip.addEventListener('ended', backToIdle);

function toggleClip(src, owner, missingMsg) {
  if (clipOwner === owner) backToIdle();
  else playClip(src, owner, missingMsg);
}
hearBtn.addEventListener('click', () => {
  if (clipOwner !== hearBtn) track('hear');
  if (!CONFIG.greetingSrc) { toast(T.greetingSoon); return; }
  toggleClip(CONFIG.greetingSrc, hearBtn, T.greetingSoon);
});
saveBtn.addEventListener('click', () => track('vcf'));

const qWrap = $('questions');
CONFIG.questions.forEach((q, i) => {
  const b = document.createElement('button');
  b.type = 'button'; b.className = 'q'; b.textContent = q.label;
  b.setAttribute('aria-pressed', 'false');
  b.addEventListener('click', () => {
    if (clipOwner !== b) track('question', String(i + 1));
    if (!q.src) { toast(T.answerSoon); return; }
    toggleClip(q.src, b, T.answerSoon);
  });
  qWrap.appendChild(b);
});

/* ---------- AR mode: "Put me anywhere" ---------- */
async function enterAR() {
  // getUserMedia only exists on secure pages: https://me.alaahady.com, or localhost while testing.
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) { toast(T.needHttps); return; }
  try {
    ar.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      audio: false
    });
  } catch (e) {
    toast(e.name === 'NotAllowedError' ? T.camDeclined : T.noCam);
    return;
  }
  cam.srcObject = ar.stream;
  cam.play().catch(() => {});
  track('ar');
  ar.on = true; ar.locked = false; ar.dx = 0; ar.dy = 0;
  ar.scale = parseFloat(sizeInput.value);
  sizeInput.disabled = false;
  stage.classList.add('ar'); stage.classList.remove('locked');
  lockBtn.textContent = T.lock; lockBtn.setAttribute('aria-pressed', 'false');
  placeFrame();
}

function exitAR() {
  if (ar.stream) ar.stream.getTracks().forEach((t) => t.stop());
  ar.stream = null; cam.srcObject = null;
  ar.on = false; ar.locked = false;
  stage.classList.remove('ar', 'locked');
  if (clipOwner && clipOwner.classList.contains('q')) backToIdle();   // answers belong to AR mode
  placeFrame();
}

function toggleLock() {
  ar.locked = !ar.locked;
  stage.classList.toggle('locked', ar.locked);
  sizeInput.disabled = ar.locked;
  lockBtn.textContent = ar.locked ? T.unlock : T.lock;
  lockBtn.setAttribute('aria-pressed', String(ar.locked));
  if (ar.locked) toast(T.locked);
}

arBtn.addEventListener('click', enterAR);
exitBtn.addEventListener('click', exitAR);
lockBtn.addEventListener('click', toggleLock);
sizeInput.addEventListener('input', () => { ar.scale = parseFloat(sizeInput.value); placeFrame(); });

// Drag the hologram around the room
let drag = null;
holo.addEventListener('pointerdown', (e) => {
  if (!ar.on || ar.locked) return;
  drag = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: ar.dx, dy: ar.dy };
  holo.setPointerCapture(e.pointerId);
});
holo.addEventListener('pointermove', (e) => {
  if (!drag || e.pointerId !== drag.id) return;
  const minDy = -base.feetY + frame.h * CONFIG.feetAt * 0.25;      // keep at least the head on screen
  ar.dx = Math.max(-W / 2, Math.min(W / 2, drag.dx + e.clientX - drag.x));
  ar.dy = Math.max(minDy, Math.min(H - base.feetY + frame.h * 0.5, drag.dy + e.clientY - drag.y));
  placeFrame();
});
const endDrag = (e) => { if (drag && e.pointerId === drag.id) drag = null; };
holo.addEventListener('pointerup', endDrag);
holo.addEventListener('pointercancel', endDrag);

/* ---------- Toast ---------- */
let toastTimer;
function toast(msg) {
  toastEl.textContent = msg; toastEl.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => toastEl.classList.remove('show'), 2200);
}

/* ---------- Start ---------- */
function startIdle() {
  idle.muted = true;
  idle.play().then(() => startBtn.classList.remove('show'))
             .catch(() => startBtn.classList.add('show'));   // e.g. iOS Low Power Mode blocks autoplay
}
startBtn.addEventListener('click', startIdle);
layout();
$('socials').append(...socialEls);
startIdle();
requestAnimationFrame(tick);
