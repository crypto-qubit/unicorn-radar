"use strict";
// Market brief: follow-on drivers (Finder aggregates), investor track records,
// and live company formation from the Companies Registrar feed.

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function load(path, fallback) {
  if (typeof EMBED !== "undefined" && EMBED[path]) return EMBED[path];
  try {
    const r = await fetch(path, { cache: "no-cache" });
    return r.ok ? await r.json() : fallback;
  } catch { return fallback; }
}

const CATEGORY_EN = {
  "תוכנה וטכנולוגיה": "Software & data", "AI": "AI", "אנרגיה ואקלים": "Energy & climate",
  "סייבר ואבטחה": "Cyber & security", "רובוטיקה ואוטונומיה": "Robotics & autonomy",
  "בריאות וביו": "Health & bio", "חומרה ומחשוב": "Hardware & compute",
  "חישה וראייה ממוחשבת": "Sensing & vision", "פינטק": "Fintech", "חלל ותעופה": "Space & aero",
};
const TECH_MIN = 60;

function kpis(m, feed, angels) {
  const tech = feed.companies.filter((c) => c.tech_score >= TECH_MIN).length;
  const acc = m.drivers.find((d) => d.label.startsWith("Accelerator"));
  const y23 = m.drivers.find((d) => d.label.includes("2023"));
  $("#kpis").innerHTML = [
    [m.n.toLocaleString("en-US"), "Israeli Pre-Seed / Seed / SAFE rounds analysed"],
    [Math.round(m.base_rate * 100) + "%", `raised a follow-on round within ${m.window_months} months`],
    [y23 ? `−${Math.round((1 - y23.odds_ratio) * 100)}%` : "—", "follow-on odds for the 2023 cohort vs 2015"],
    [tech ? String(tech) : "—", "new tech companies registered in the last 30 days"],
  ].map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join("");
  return { acc, y23 };
}

function drivers(m) {
  // log scale 0.1 .. 10, 1 (no effect) in the middle
  const x = (v) => (Math.log10(Math.min(10, Math.max(0.1, v))) + 1) * 50;
  const svg = (r) => `<svg viewBox="0 0 100 22" preserveAspectRatio="none" aria-hidden="true">
      <line x1="50" y1="0" x2="50" y2="22" stroke="currentColor" stroke-opacity=".3" stroke-width=".5"/>
      <line x1="${x(r.lo)}" y1="11" x2="${x(r.hi)}" y2="11" stroke="${r.odds_ratio >= 1 ? "var(--hi)" : "#ff6b8b"}" stroke-width="1.4"/>
      <circle cx="${x(r.odds_ratio)}" cy="11" r="2.6" fill="${r.odds_ratio >= 1 ? "var(--hi)" : "#ff6b8b"}"/>
    </svg>`;
  const effect = (or) => or >= 1 ? `${or.toFixed(1)}× higher` : `${Math.round((1 - or) * 100)}% lower`;
  $("#drivers").innerHTML = `<div class="drv axis"><span></span><div class="ticks"><span>Lower odds</span><span>No effect</span><span>Higher odds</span></div><span></span></div>` +
    m.drivers.map((r) => `<div class="drv"><span>${esc(r.label)}</span>${svg(r)}<span class="or ${r.odds_ratio >= 1 ? "up" : "down"}">${effect(r.odds_ratio)}</span></div>`).join("");
}

function takeaways(m) {
  const get = (s) => m.drivers.find((d) => d.label.includes(s));
  const y22 = get("2022"), y23 = get("2023"), acc = get("Accelerator"), safe = get("SAFE"), clean = get("Cleantech");
  const pctLower = (d) => Math.round((1 - d.odds_ratio) * 100);
  const items = [];
  if (y22 && y23) items.push(`<b>The squeeze is visible at the earliest stage:</b> 2022–23 cohorts had ${pctLower(y22)}–${pctLower(y23)}% lower odds of a next round than 2015.`);
  if (acc && safe) items.push(`<b>Structure beats sector:</b> accelerator backing (${acc.odds_ratio.toFixed(1)}×) and SAFE rounds (${safe.odds_ratio.toFixed(1)}×) roughly double the odds.`);
  if (clean) items.push(`<b>Capital-heavy sectors wait longer:</b> cleantech odds ${pctLower(clean)}% lower; B2C also lower.`);
  $("#takeaways").innerHTML = items.map((t) => `<li>${t}</li>`).join("");
}

function track(a) {
  const base = a.base_rate;
  $("#track").innerHTML = (a.angels || []).map((x) => `<tr>
      <td><b>${esc(x.name)}</b><div class="muted small">${esc(x.main_sector || "")}</div></td>
      <td class="num">${x.progressed} / ${x.early_deals}</td>
      <td class="num" style="color:var(--hi)">${x.lift.toFixed(1)}×</td>
    </tr>`).join("");
  if (base) $(".panel .note").textContent =
    `Average across investors: ${Math.round(base * 100)}%. Adjusted for sample size, as in manager selection: 2 of 2 should not beat 10 of 13.`;
}

function supply(feed) {
  const all = feed.companies;
  const tech = all.filter((c) => c.tech_score >= TECH_MIN);
  const counts = {};
  tech.forEach((c) => { const k = CATEGORY_EN[c.category] || "Other tech"; counts[k] = (counts[k] || 0) + 1; });
  const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 6);
  const max = rows.length ? rows[0][1] : 1;
  $("#supply").innerHTML = rows.map(([k, n]) => `<div class="row"><span>${esc(k)}</span>
      <span class="track"><span class="fill" style="width:${Math.round((100 * n) / max)}%"></span></span><span class="n">${n}</span></div>`).join("");
  const physical = tech.filter((c) => c.physical).length;
  if (all.length) $("#supplyNote").textContent =
    `${tech.length} of ${all.length.toLocaleString("en-US")} new companies flagged as tech by name; ${physical} build for the physical world. Updated daily.`;
}

(async function main() {
  const [m, feed, a] = await Promise.all([
    load("../data/market.json", null),
    load("../data/feed.json", { companies: [] }),
    load("../data/angels.json", {}),
  ]);
  const when = feed.generated_at ? new Date(feed.generated_at) : new Date();
  $("#asof").textContent = when.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  $("#updated").textContent = "Updated " + when.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  if (m) { kpis(m, feed, a); drivers(m); takeaways(m); }
  track(a);
  supply(feed);
})();
