// Live dashboard: polls /api/forecast every 5s and updates the page in place.
// The page renders initial values server-side; everything after that comes
// from this JSON only. Card/row markup mirrors components/*.html — keep in sync.

const POLL_MS = 5000;
const STALE_AFTER_S = 35;

function setCard(id, digits, unit, value) {
  document.getElementById(`${id}-value`).textContent =
    value === null || value === undefined ? "--" : value.toFixed(digits);
  document.getElementById(`${id}-unit`).textContent = unit;
}

function rowHtml(r) {
  const t = r.received_at;
  return `<tr>
    <td class="px-5 py-2.5 text-slate-500">${r.seq}</td>
    <td class="px-5 py-2.5 text-slate-900">${r.temperature.toFixed(1)} °C</td>
    <td class="px-5 py-2.5 text-slate-900">${r.pressure.toFixed(2)} hPa</td>
    <td class="px-5 py-2.5 text-slate-500">${t.slice(0, 19).replace("T", " ")} UTC</td>
  </tr>`;
}

function renderReadings(allRows) {
  lastRows = allRows;
  const body = document.getElementById("readings-rows");
  const visible = expanded ? allRows : allRows.slice(-COLLAPSED_ROWS);
  if (!visible.length) {
    body.innerHTML =
      '<tr><td colspan="4" class="px-5 py-2.5 text-slate-400">no readings yet</td></tr>';
  } else {
    body.innerHTML = visible.map(rowHtml).join("");
  }
  const btn = document.getElementById("toggle-rows");
  if (btn && allRows.length > COLLAPSED_ROWS) {
    btn.textContent = expanded ? "Show last 5" : "Show all";
  }
}

function renderFreshness(latestReceivedAt) {
  const dot = document.getElementById("fresh-dot");
  const label = document.getElementById("fresh-label");
  if (!latestReceivedAt) {
    dot.className = "w-2.5 h-2.5 rounded-full bg-slate-300";
    label.textContent = "waiting for data";
    return;
  }
  const ageS = (Date.now() - Date.parse(latestReceivedAt)) / 1000;
  if (ageS <= STALE_AFTER_S) {
    dot.className = "w-2.5 h-2.5 rounded-full bg-emerald-500";
    label.textContent = "live";
  } else {
    dot.className = "w-2.5 h-2.5 rounded-full bg-amber-500";
    label.textContent = `stale (${Math.round(ageS / 60)} min)`;
  }
}

function render(data) {
  setCard("latest", 1, " °C", data.temperature_latest);
  setCard("avg", 2, " °C", data.temperature_avg);
  setCard("pressure", 2, " hPa", data.readings.length ? data.readings.at(-1).pressure : null);
  document.getElementById("hint-text").textContent = data.temperature_hint;
  const badge = document.getElementById("hint-weather");
  if (data.weather && data.weather !== "not enough data") {
    badge.textContent = `trend: ${data.weather} (${data.pressure_delta_hpa.toFixed(2)} hPa)`;
    badge.classList.remove("hidden");
  }
  renderReadings(data.readings);
  renderFreshness(data.readings.length ? data.readings.at(-1).received_at : null);
}

async function poll() {
  try {
    const res = await fetch("/api/forecast");
    if (res.ok) render(await res.json());
  } catch (e) {
    console.error("poll failed", e);
  }
}

let pollTimer = null;
let POLL_MS = 5000;
let COLLAPSED_ROWS = 5;
let expanded = false;
let lastRows = [];

function restartPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(poll, POLL_MS);
}

// table expand/collapse
document.addEventListener("click", (ev) => {
  if (ev.target.closest("#toggle-rows")) {
    expanded = !expanded;
    renderReadings(lastRows);
  }
});

// Preline dropdown drives the refresh interval (client-side only)
document.querySelectorAll("[data-poll]").forEach((a) => {
  a.addEventListener("click", (ev) => {
    ev.preventDefault();
    POLL_MS = parseInt(a.dataset.poll, 10);
    document.getElementById("poll-label").textContent = `every ${POLL_MS / 1000} s`;
    restartPolling();
  });
});

poll();
restartPolling();
