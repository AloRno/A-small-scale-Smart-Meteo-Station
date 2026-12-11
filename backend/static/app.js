// Live dashboard: polls /api/forecast every 5s and updates the page in place.
// The page renders initial values server-side; everything after that comes
// from this JSON only. Card/row markup mirrors components/*.html — keep in sync.

const STALE_AFTER_S = 35;

function setCard(id, digits, unit, value) {
  const el = document.getElementById(`${id}-value`);
  const next = value === null || value === undefined ? "--" : value.toFixed(digits);
  if (el.textContent !== next) {
    el.textContent = next;
    el.classList.remove("value-pulse");
    void el.offsetWidth;
    el.classList.add("value-pulse");
  }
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

// keyed render: one <tr> per seq; new rows animate in, removed rows out
function renderReadings(allRows) {
  lastRows = allRows;
  const body = document.getElementById("readings-rows");
  const visible = expanded ? allRows : allRows.slice(-COLLAPSED_ROWS);
  const wanted = new Set(visible.map((r) => String(r.seq)));

  for (const tr of [...body.querySelectorAll("tr[data-seq]")]) {
    if (!wanted.has(tr.dataset.seq)) {
      tr.classList.add("row-out");
      tr.addEventListener("animationend", () => tr.remove(), { once: true });
    }
  }

  if (!visible.length) {
    if (!body.querySelector("#empty-row")) {
      body.innerHTML =
        '<tr id="empty-row"><td colspan="4" class="px-5 py-2.5 text-slate-400">no readings yet</td></tr>';
    }
  } else {
    const empty = body.querySelector("#empty-row");
    if (empty) empty.remove();
    for (const r of visible) {
      const key = String(r.seq);
      let tr = body.querySelector(`tr[data-seq="${CSS.escape(key)}"]`);
      if (tr) {
        const cells = tr.children;
        cells[0].textContent = r.seq;
        cells[1].textContent = `${r.temperature.toFixed(1)} °C`;
        cells[2].textContent = `${r.pressure.toFixed(2)} hPa`;
        cells[3].textContent = `${r.received_at.slice(0, 19).replace("T", " ")} UTC`;
      } else {
        const tpl = document.createElement("template");
        tpl.innerHTML = rowHtml(r).trim();
        tr = tpl.content.firstElementChild;
        tr.dataset.seq = key;
        tr.classList.add("row-in");
        body.appendChild(tr);
      }
    }
  }

  const countEl = document.getElementById("readings-count");
  if (countEl) {
    countEl.textContent = `(${allRows.length})`;
  }

  const btn = document.getElementById("toggle-rows");
  if (btn) {
    btn.classList.toggle("hidden", allRows.length <= COLLAPSED_ROWS);
    btn.textContent = expanded ? "Show last 5" : "Show all";
  }
}

function renderFreshness(latestReceivedAt) {
  const dot = document.getElementById("fresh-dot");
  const label = document.getElementById("fresh-label");
  if (!latestReceivedAt) {
    dot.className = "fresh-dot w-2.5 h-2.5 rounded-full bg-slate-300";
    label.textContent = "waiting for data";
    return;
  }
  const ageS = (Date.now() - Date.parse(latestReceivedAt)) / 1000;
  if (ageS <= STALE_AFTER_S) {
    dot.className = "fresh-dot w-2.5 h-2.5 rounded-full bg-emerald-500";
    label.textContent = "live";
  } else {
    dot.className = "fresh-dot w-2.5 h-2.5 rounded-full bg-amber-500";
    label.textContent = `stale (${Math.round(ageS / 60)} min)`;
  }
}

function render(data) {
  setCard("latest", 1, " °C", data.temperature_latest);
  setCard("avg", 2, " °C", data.temperature_avg);
  setCard("pressure", 2, " hPa", data.readings.length ? data.readings.at(-1).pressure : null);
  document.getElementById("hint-text").textContent = data.weather || "no forecast yet";
  const badge = document.getElementById("hint-weather");
  const delta = data.pressure_delta_hpa;
  if (delta === null || delta === undefined) {
    badge.classList.add("hidden");
  } else {
    badge.textContent = `ΔP (3 h): ${delta.toFixed(2)} hPa`;
    badge.classList.remove("hidden");
  }
  document.getElementById("hint-clothing").textContent = data.temperature_hint;
  renderReadings(data.readings);
  renderFreshness(data.readings.length ? data.readings.at(-1).received_at : null);
  renderDevice(data.readings);
}

function renderDevice(rows) {
  const el = document.getElementById("device-id");
  if (!el) return;
  const id = rows.length ? rows.at(-1).device_id : null;
  el.textContent = id ? `device ${id.slice(0, 8)}…` : "device --";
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

// refresh interval (client-side only)
document.getElementById("poll-select").addEventListener("change", (ev) => {
  POLL_MS = parseInt(ev.target.value, 10);
  restartPolling();
});

// station settings: PUT rides to the board on the next ACK
document.getElementById("apply-settings").addEventListener("click", async () => {
  const btn = document.getElementById("apply-settings");
  const status = document.getElementById("settings-status");
  btn.disabled = true;
  status.textContent = "sending...";
  try {
    const res = await fetch("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sample_interval: parseFloat(document.getElementById("set-sample-interval").value),
        height_asl: parseFloat(document.getElementById("set-height-asl").value),
      }),
    });
    const body = await res.json();
    if (!res.ok) {
      status.textContent = "rejected: " + (body.errors || []).join(", ");
    } else {
      const cfg = body.settings;
      const eta = Math.ceil((cfg.buffer_size || 10) * (cfg.sample_interval || 5));
      status.textContent = `sent, applies with the next reading (max ${eta} s)`;
    }
  } catch (e) {
    status.textContent = "network error";
  } finally {
    btn.disabled = false;
  }
});

// location card: browser asks for permission on button click
let map = null, marker = null;

function showMap(lat, lon) {
  if (!map) {
    map = L.map("map").setView([lat, lon], 15);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "© OpenStreetMap",
    }).addTo(map);
  }
  if (marker) marker.remove();
  marker = L.marker([lat, lon]).addTo(map);
  document.getElementById("map-status").textContent =
    `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
}

function showDenied() {
  document.getElementById("map-status").textContent =
    "location not shared (on phones it needs HTTPS)";
}

document.getElementById("locate-btn").addEventListener("click", () => {
  if (!navigator.geolocation) return showDenied();
  navigator.geolocation.getCurrentPosition(
    (pos) => showMap(pos.coords.latitude, pos.coords.longitude),
    showDenied,
    { enableHighAccuracy: true, timeout: 10000 }
  );
});

poll();
restartPolling();
