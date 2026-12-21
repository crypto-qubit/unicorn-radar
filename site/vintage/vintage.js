"use strict";
// One-page research brief: a logistic model of Israeli startup exits.

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (v) => Math.round(v * 100) + "%";

async function load(path, fallback) {
  if (typeof EMBED !== "undefined" && EMBED[path]) return EMBED[path];
  try {
    const r = await fetch(path, { cache: "no-cache" });
    return r.ok ? await r.json() : fallback;
  } catch { return fallback; }
}

function facts(e) {
  $("#facts").innerHTML = [
    `<li><b>${e.n.toLocaleString("en-US")}</b> companies founded ${e.founded[0]}–${e.founded[1]}</li>`,
    `<li><b>${pct(e.exit_rate)}</b> exited</li>`,
    `<li>Top 20% by model score: <b>${pct(e.top20_exit_rate)}</b> exited (${(e.top20_exit_rate / e.exit_rate).toFixed(1)}× average)</li>`,
    `<li>AUC <b>${e.cv_auc.toFixed(2)}</b>, cross-validated</li>`,
  ].join("");
}

// Paired bars: exit rate with vs without each signal, on a 0-40% scale.
function signals(e) {
  const x = (v) => Math.min(100, (v / 0.4) * 100);
  const pTxt = (p) => (p < 0.001 ? "p<0.001" : `p=${p.toFixed(3)}`);
  $("#sgl").innerHTML = e.signals.map((s) => `<li>
      <span class="what"><b>${esc(s.label)}</b><span>${s.n_with} companies · ${pTxt(s.p)}</span></span>
      <svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-label="${pct(s.with)} vs ${pct(s.without)}">
        <rect x="0" y="3" width="${x(s.with)}" height="11" rx="2" fill="var(--accent)"/>
        <rect x="0" y="17" width="${x(s.without)}" height="11" rx="2" fill="rgba(160,170,200,.45)"/>
      </svg>
      <span class="x"><b>${(s.with / s.without).toFixed(1)}×</b>${pct(s.with)} vs ${pct(s.without)}</span>
    </li>`).join("");
}

// Horizontal bars: exit rate per sector, with the overall average.
function sectors(e) {
  const list = e.sectors, W = 640, row = 22, left = 240, right = 44;
  const H = list.length * row + 8, max = 0.35;
  const x = (v) => left + (W - left - right) * (v / max);
  const bars = list.map((s, i) => {
    const y = i * row + 4, hi = s.rate >= e.exit_rate + 0.05, lo = s.rate <= e.exit_rate - 0.04;
    return `<text x="${left - 10}" y="${y + 13}" text-anchor="end">${esc(s.sector.replace(" Technologies", " Tech"))}</text>
      <rect x="${left}" y="${y + 2}" width="${x(s.rate) - left}" height="${row - 8}" rx="3"
        fill="${lo ? "#ff6b8b" : "var(--accent)"}" fill-opacity="${hi || lo ? 0.9 : 0.5}"/>
      <text class="v" x="${x(s.rate) + 6}" y="${y + 13}">${pct(s.rate)}</text>`;
  }).join("");
  const ax = x(e.exit_rate);
  $("#sectors").innerHTML = `<svg viewBox="0 0 ${W} ${H + 12}" role="img" aria-label="Exit rate by sector">
      ${bars}
      <line x1="${ax}" x2="${ax}" y1="0" y2="${H}" stroke="currentColor" stroke-opacity=".45" stroke-dasharray="4 4"/>
      <text class="avg" x="${ax}" y="${H + 10}" text-anchor="middle">avg ${pct(e.exit_rate)}</text>
    </svg>`;
}

(async function main() {
  const [e, feed] = await Promise.all([load("../data/exit.json", null), load("../data/feed.json", {})]);
  const when = feed.generated_at ? new Date(feed.generated_at) : new Date();
  $("#asof").textContent = when.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  $("#updated").textContent = "Updated " + when.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  if (e) { facts(e); signals(e); sectors(e); }
})();
