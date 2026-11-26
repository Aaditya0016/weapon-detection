/**
 * Aegiscope — Console JS
 * Handles real-time polling for events/stats, rendering incidents,
 * acknowledgement, alert banner, OSD clock, and audio alerts.
 */

'use strict';

/* ── Helpers ─────────────────────────────────────────────────────── */
const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[ch]));
}

function formatTime(value) {
  if (!value) return 'Unknown time';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString([], { dateStyle: 'medium', timeStyle: 'medium' });
}

/* ── Status chip helper ─────────────────────────────────────────── */
function setChip(el, state, text) {
  // state: 'ok' | 'bad' | 'warn' | ''
  el.className = 'chip' + (state ? ' ' + state : '');
  const dot = el.querySelector('.dot');
  const label = el.querySelectorAll('span')[1];
  if (dot) dot.className = 'dot';
  if (label) label.textContent = text;
}

/* ── Audio alert ────────────────────────────────────────────────── */
let audioReady = false;
document.addEventListener('click', () => { audioReady = true; }, { once: true });

function playAlert() {
  if (!audioReady) return;
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.frequency.value = 880;
    gain.gain.value = 0.07;
    osc.start();
    osc.stop(ctx.currentTime + 0.18);
    osc.onended = () => ctx.close();
  } catch (_) { /* autoplay blocked */ }
}

/* ── Live clock OSD ─────────────────────────────────────────────── */
function tickClock() {
  const el = $('clock');
  if (el) el.textContent = new Date().toLocaleTimeString([], { hour12: false });
}
tickClock();
setInterval(tickClock, 1000);

/* ── State ──────────────────────────────────────────────────────── */
let seenUnreadIds = new Set();
let currentUnread = [];
let firstLoad = true;

/* ── Acknowledge single event ───────────────────────────────────── */
async function acknowledge(id) {
  const response = await fetch(`/api/events/${id}/acknowledge`, { method: 'POST' });
  if (!response.ok) throw new Error('Could not mark this detection as reviewed. Please try again.');
}

/* ── Acknowledge all ────────────────────────────────────────────── */
$('ack-all').addEventListener('click', async () => {
  const btn = $('ack-all');
  btn.disabled = true;
  try {
    await Promise.all(currentUnread.map((e) => acknowledge(e.id)));
    await refreshEvents();
  } catch (err) {
    alert(err.message);
  } finally {
    btn.disabled = false;
  }
});

/* ── Render events ──────────────────────────────────────────────── */
function renderEvents(events) {
  currentUnread = events.filter((e) => !e.is_acknowledged);
  const n = currentUnread.length;

  // Unread count badge
  const tally = $('unread-count');
  tally.textContent = n ? `${n} to review` : 'All reviewed';
  tally.classList.toggle('has-unread', n > 0);

  // Alert banner
  $('alert-banner').hidden = n === 0;
  $('banner-count').textContent = n;
  $('banner-text').textContent = n === 1 ? 'detection needs review' : 'detections need review';

  // Video stage alert glow
  $('viewport').classList.toggle('is-alert', n > 0);

  // Page title
  document.title = (n ? `(${n}) ` : '') + 'Weapon Detection | Live Console';

  // Empty state
  if (!events.length) {
    $('event-list').innerHTML = `
      <li class="empty">
        <div class="empty-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round">
            <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>
            <polyline points="22 4 12 14.01 9 11.01"/>
          </svg>
        </div>
        <div class="empty-title">No detections yet</div>
        <div class="empty-desc">Incidents appear here when the model identifies a weapon on camera.</div>
      </li>`;
    return;
  }

  $('event-list').innerHTML = events.map((e) => {
    const pct = Math.max(0, Math.min(100, Number(e.confidence) * 100));

    const thumb = e.snapshot_url
      ? `<img class="thumb" loading="lazy" src="${escapeHtml(e.snapshot_url)}" alt="Snapshot of ${escapeHtml(e.weapon_type)} detection">`
      : `<div class="thumb" aria-hidden="true" style="font-size:10px;color:var(--text-faint);display:grid;place-items:center;">No image</div>`;

    const action = e.is_acknowledged
      ? `<span class="reviewed">Reviewed</span>`
      : `<button class="ack" type="button" data-ack="${Number(e.id)}">Mark reviewed</button>`;

    const badge = e.is_acknowledged
      ? `<span class="incident-badge reviewed">Reviewed</span>`
      : `<span class="incident-badge new">New</span>`;

    return `
      <li class="incident ${e.is_acknowledged ? 'done' : 'unread'}">
        ${thumb}
        <div class="incident-body">
          <div class="incident-header">
            <h3>${escapeHtml(e.weapon_type)}</h3>
            ${badge}
          </div>
          <p class="when">${escapeHtml(formatTime(e.timestamp))}</p>
          <div class="meter" role="img" aria-label="${pct.toFixed(0)}% confidence">
            <div class="meter-track">
              <div class="meter-fill" style="width:${pct.toFixed(2)}%"></div>
            </div>
            <span class="meter-value">${pct.toFixed(1)}%</span>
          </div>
          <div class="incident-actions">${action}</div>
        </div>
      </li>`;
  }).join('');

  // Wire up individual acknowledge buttons
  document.querySelectorAll('[data-ack]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        await acknowledge(btn.dataset.ack);
        await refreshEvents();
      } catch (err) {
        btn.disabled = false;
        alert(err.message);
      }
    });
  });
}

/* ── Fetch events ───────────────────────────────────────────────── */
async function refreshEvents() {
  try {
    const response = await fetch('/api/events', { cache: 'no-store' });
    if (response.status === 401) { window.location.href = '/login'; return; }
    if (!response.ok) throw new Error('The incident log is currently unavailable.');

    const data = await response.json();
    const unreadIds = new Set(
      data.events.filter((e) => !e.is_acknowledged).map((e) => e.id)
    );

    // Play alert only for genuinely new unread events
    if (!firstLoad && [...unreadIds].some((id) => !seenUnreadIds.has(id))) {
      playAlert();
    }
    firstLoad = false;
    seenUnreadIds = unreadIds;
    renderEvents(data.events);
  } catch (err) {
    $('event-list').innerHTML = `
      <li class="empty">
        <div class="empty-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round">
            <circle cx="12" cy="12" r="10"/>
            <line x1="12" y1="8" x2="12" y2="12"/>
            <line x1="12" y1="16" x2="12.01" y2="16"/>
          </svg>
        </div>
        <div class="empty-title">${escapeHtml(err.message)}</div>
        <div class="empty-desc">Retrying automatically every 3 seconds.</div>
      </li>`;
  }
}

/* ── Fetch stats ────────────────────────────────────────────────── */
async function refreshStats() {
  try {
    const response = await fetch('/api/stats', { cache: 'no-store' });
    if (response.status === 401) { window.location.href = '/login'; return; }
    if (!response.ok) return;

    const data = await response.json();
    const camera = data.camera || {};
    const online = !!camera.camera_active;

    // Metric cards
    $('alerts-today').textContent = data.total_alerts_today ?? 0;
    $('fps').textContent = camera.fps ?? 0;
    if (camera.camera_name) $('camera-name').textContent = camera.camera_name;

    const frameText = camera.last_frame_at
      ? `Last frame ${formatTime(camera.last_frame_at)}`
      : (camera.error || 'Waiting for first frame…');
    $('last-frame').textContent = frameText;
    const lfl = $('last-frame-label');
    if (lfl) lfl.textContent = frameText;

    // Camera chip
    setChip($('camera-status'), online ? 'ok' : 'bad', online ? 'Camera online' : 'Camera offline');

    // Video stage
    $('viewport').classList.toggle('offline', !online);

    // FPS OSD overlay
    const fpsosd = $('viewport-fps');
    if (fpsosd) fpsosd.textContent = online ? `${camera.fps ?? 0} fps` : '';

    // Twilio chip
    const twilio = data.twilio || {};
    setChip(
      $('twilio-status'),
      twilio.ok ? 'ok' : 'warn',
      twilio.ok ? 'WhatsApp alerts on' : 'WhatsApp: ' + (twilio.message || 'not configured')
    );
  } catch (_) {
    setChip($('camera-status'), 'bad', 'Status unavailable');
  }
}

/* ── Camera Source Modal ────────────────────────────────────────── */
const cameraModal = $('camera-modal');
const btnCameraModal = $('btn-camera-modal');
const cameraModalClose = $('camera-modal-close');
const cameraModalCancel = $('camera-modal-cancel');
const cameraModalSave = $('camera-modal-save');
const cameraSelectType = $('camera-select-type');
const phoneUrlGroup = $('phone-url-group');
const cameraStreamUrl = $('camera-stream-url');

if (btnCameraModal && cameraModal) {
  function showModal() {
    cameraModal.style.display = 'grid';
  }
  function hideModal() {
    cameraModal.style.display = 'none';
  }

  btnCameraModal.addEventListener('click', showModal);
  if (cameraModalClose) cameraModalClose.addEventListener('click', hideModal);
  if (cameraModalCancel) cameraModalCancel.addEventListener('click', hideModal);

  if (cameraSelectType) {
    cameraSelectType.addEventListener('change', () => {
      if (phoneUrlGroup) {
        phoneUrlGroup.style.display = cameraSelectType.value === 'phone' ? 'block' : 'none';
      }
    });
  }

  if (cameraModalSave) {
    cameraModalSave.addEventListener('click', async () => {
      cameraModalSave.disabled = true;
      cameraModalSave.textContent = 'Connecting…';
      try {
        const type = cameraSelectType ? cameraSelectType.value : 'phone';
        let source = '';
        let name = '';
        if (type === 'phone') {
          source = (cameraStreamUrl ? cameraStreamUrl.value : '').trim();
          if (!source) {
            alert('Please enter your phone stream URL (e.g. http://192.168.1.15:8080/video)');
            cameraModalSave.disabled = false;
            cameraModalSave.textContent = 'Connect Camera';
            return;
          }
          name = 'Mobile Phone Camera';
        } else {
          source = type;
          name = type === '0' ? 'Laptop Webcam' : 'External Camera (Cam 1)';
        }

        const res = await fetch('/api/settings/camera', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source, name })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || 'Failed to connect to camera source');
        hideModal();
        await refreshStats();
        // Force reload video feed element to reconnect clean stream
        const feed = $('video-feed');
        if (feed) {
          const baseSrc = feed.src.split('?')[0];
          feed.src = baseSrc + '?t=' + Date.now();
        }
      } catch (err) {
        alert(err.message || 'Error connecting to camera');
      } finally {
        cameraModalSave.disabled = false;
        cameraModalSave.textContent = 'Connect Camera';
      }
    });
  }
}

/* ── Bootstrap ──────────────────────────────────────────────────── */
refreshEvents();
refreshStats();
setInterval(refreshEvents, 3000);
setInterval(refreshStats, 3000);
