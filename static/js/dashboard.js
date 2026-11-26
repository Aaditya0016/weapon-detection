const $ = (id) => document.getElementById(id);
let seenUnreadIds = new Set();
let audioContextReady = false;

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[ch]));
}
function formatTime(value) {
  if (!value) return "Unknown time";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
}
function playAlert() {
  // Browser autoplay policies require a user gesture. A brief oscillator beep
  // is attempted only after a user interacts with the page.
  if (!audioContextReady) return;
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain); gain.connect(ctx.destination);
    osc.frequency.value = 880; gain.gain.value = 0.08;
    osc.start(); osc.stop(ctx.currentTime + 0.18);
    osc.onended = () => ctx.close();
  } catch (_) {}
}
document.addEventListener("click", () => { audioContextReady = true; }, { once: true });

function renderEvents(events) {
  const unread = events.filter(e => !e.is_acknowledged);
  $("unread-count").textContent = `${unread.length} unread`;
  if (!events.length) {
    $("event-list").innerHTML = '<div class="empty-state">No detections recorded yet.<br>Events appear here when the configured model detects a target class.</div>';
    return;
  }
  $("event-list").innerHTML = events.map(e => {
    const thumb = e.snapshot_url
      ? `<img class="event-thumb" loading="lazy" src="${escapeHtml(e.snapshot_url)}" alt="Detection snapshot">`
      : '<div class="event-thumb grid place-items-center text-xs text-slate-500">No image</div>';
    return `<article class="event-card ${e.is_acknowledged ? "acknowledged" : "unread"}">
      <div class="flex gap-3">${thumb}<div class="min-w-0 flex-1">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h3 class="truncate font-semibold">${escapeHtml(e.weapon_type)}</h3>
          <span class="rounded-md ${e.is_acknowledged ? "bg-slate-700 text-slate-300" : "bg-red-500/15 text-red-300"} px-2 py-1 text-[10px] uppercase">${e.is_acknowledged ? "Acknowledged" : "Unread"}</span>
        </div>
        <p class="mt-1 text-sm font-semibold text-red-300">${(Number(e.confidence) * 100).toFixed(1)}% confidence</p>
        <p class="event-meta mt-1">${escapeHtml(formatTime(e.timestamp))}</p>
        <div class="mt-2">${e.is_acknowledged ? "" : `<button class="ack-button" data-ack="${Number(e.id)}">Acknowledge</button>`}</div>
      </div></div></article>`;
  }).join("");

  document.querySelectorAll("[data-ack]").forEach(btn => btn.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      const response = await fetch(`/api/events/${btn.dataset.ack}/acknowledge`, {method: "POST"});
      if (!response.ok) throw new Error("Could not acknowledge event");
      await refreshEvents();
    } catch (err) { btn.disabled = false; alert(err.message); }
  }));
}

async function refreshEvents() {
  try {
    const response = await fetch("/api/events", {cache: "no-store"});
    if (response.status === 401) { window.location.href = "/login"; return; }
    if (!response.ok) throw new Error("Event API unavailable");
    const data = await response.json();
    const unreadIds = new Set(data.events.filter(e => !e.is_acknowledged).map(e => e.id));
    if ([...unreadIds].some(id => !seenUnreadIds.has(id))) playAlert();
    seenUnreadIds = unreadIds;
    renderEvents(data.events);
  } catch (err) {
    $("event-list").innerHTML = `<div class="empty-state">${escapeHtml(err.message)}<br>Retrying automatically…</div>`;
  }
}
async function refreshStats() {
  try {
    const response = await fetch("/api/stats", {cache: "no-store"});
    if (response.status === 401) { window.location.href = "/login"; return; }
    const data = await response.json();
    $("alerts-today").textContent = data.total_alerts_today;
    const camera = data.camera || {};
    $("fps").textContent = `${camera.fps ?? 0}`;
    $("camera-name").textContent = camera.camera_name || "Unknown";
    $("last-frame").textContent = camera.last_frame_at ? `Last frame: ${formatTime(camera.last_frame_at)}` : (camera.error || "Waiting for frame…");
    const pill = $("camera-status");
    pill.classList.toggle("ok", !!camera.camera_active);
    pill.classList.toggle("bad", !camera.camera_active);
    pill.innerHTML = `<span class="status-dot"></span> ${camera.camera_active ? "Camera online" : "Camera offline"}`;
    const twilio = data.twilio || {};
    $("twilio-status").textContent = `WhatsApp: ${twilio.ok ? "connected" : (twilio.message || "not configured")}`;
    $("twilio-status").className = twilio.ok ? "hidden sm:inline text-emerald-300" : "hidden sm:inline text-amber-300";
  } catch (_) {
    $("camera-status").classList.add("bad");
    $("camera-status").innerHTML = '<span class="status-dot"></span> Status unavailable';
  }
}
refreshEvents();
refreshStats();
setInterval(refreshEvents, 3000);
setInterval(refreshStats, 3000);
