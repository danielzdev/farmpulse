// FarmPulse dashboard: polls GET /readings every 5 s and redraws one card per sensor.
// API_URL comes from config.js, which infra/deploy.sh writes.
const REFRESH_MS = 5000;
const MINUTES = 15;

function drawChart(canvas, points, field, range, color) {
  const ratio = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w * ratio; canvas.height = h * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.clearRect(0, 0, w, h);
  if (points.length < 2) return;

  const values = points.map(p => p[field]);
  const lo = Math.min(range[0], ...values) - 2, hi = Math.max(range[1], ...values) + 2;
  const t0 = points[0].ts, t1 = points[points.length - 1].ts;
  const L = 34, B = 18;  // room for the value labels (left) and time labels (bottom)
  const x = t => L + ((t - t0) / Math.max(t1 - t0, 1)) * (w - L - 6);
  const y = v => h - B - ((v - lo) / (hi - lo)) * (h - B - 8);

  // Safe range band and limit lines.
  ctx.fillStyle = "rgba(58,138,79,0.08)";
  ctx.fillRect(L, y(range[1]), w - L - 6, y(range[0]) - y(range[1]));
  ctx.strokeStyle = "#9bbf9f"; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
  for (const limit of range) { ctx.beginPath(); ctx.moveTo(L, y(limit)); ctx.lineTo(w - 6, y(limit)); ctx.stroke(); }
  ctx.setLineDash([]);
  ctx.fillStyle = "#777"; ctx.font = "11px sans-serif"; ctx.textAlign = "right";
  ctx.fillText(range[1], L - 6, y(range[1]) + 4); ctx.fillText(range[0], L - 6, y(range[0]) + 4);
  const clock = t => new Date(t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  ctx.textAlign = "left"; ctx.fillText(clock(t0), L, h - 4);
  ctx.textAlign = "right"; ctx.fillText(clock(t1), w - 6, h - 4);

  ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.beginPath();
  points.forEach((p, i) => (i ? ctx.lineTo(x(p.ts), y(p[field])) : ctx.moveTo(x(p.ts), y(p[field]))));
  ctx.stroke();
}

function render(data) {
  const main = document.getElementById("sensors");
  main.innerHTML = "";
  const cards = [];
  for (const sensor of data.sensors) {
    const last = sensor.readings[sensor.readings.length - 1] || {};
    const card = document.createElement("section");
    card.className = "card";
    card.innerHTML = `
      <h2>${sensor.sensorId}<span class="badge ${sensor.status}">${sensor.status}</span></h2>
      <div class="now">Now: ${last.temperature?.toFixed(1) ?? "–"} °F, ${last.soilMoisture?.toFixed(1) ?? "–"} % moisture</div>
      <div class="label">Temperature (°F), safe ${data.ranges.temperature.join("–")}</div><canvas class="t"></canvas>
      <div class="label">Soil moisture (%), safe ${data.ranges.soilMoisture.join("–")}</div><canvas class="m"></canvas>`;
    main.appendChild(card);
    cards.push([card, sensor]);
  }
  // Draw only after every card is in the grid, so each canvas has its final width.
  for (const [card, sensor] of cards) {
    drawChart(card.querySelector(".t"), sensor.readings, "temperature", data.ranges.temperature, "#d35400");
    drawChart(card.querySelector(".m"), sensor.readings, "soilMoisture", data.ranges.soilMoisture, "#2471a3");
  }
  document.getElementById("updated").textContent =
    `Last ${data.minutes} minutes · updated ${new Date().toLocaleTimeString()}`;
}

async function refresh() {
  try {
    const res = await fetch(`${API_URL}/readings?minutes=${MINUTES}`);
    if (!res.ok) throw new Error(`API returned ${res.status}`);
    render(await res.json());
    document.getElementById("error").textContent = "";
  } catch (err) {
    document.getElementById("error").textContent = `Could not load readings: ${err.message}`;
  }
}

refresh();
setInterval(refresh, REFRESH_MS);
