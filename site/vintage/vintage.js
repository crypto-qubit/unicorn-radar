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

function kpis(m, feed) {
  const tech = feed.companies.filter((c) => c.tech_score >= TECH_MIN).length;
  const y23 = (m.squeeze || []).find((d) => d.label === "2023");
  $("#kpis").innerHTML = [
    [m.n.toLocaleString("en-US"), "Israeli Pre-Seed / Seed / SAFE rounds analysed"],
    [Math.round(m.base_rate * 100) + "%", `raised a follow-on round within ${m.window_months} months`],
    [y23 ? `−${Math.round((1 - y23.odds_ratio) * 100)}%` : "—", "follow-on odds for the 2023 cohort vs 2015"],
    [tech ? String(tech) : "—", "new tech companies registered in the last 30 days"],
  ].map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join("");
}

// The 5 most significant factors that raise the odds, most significant first.
function drivers(m) {
  // log scale from 1 (no effect, left edge) to 10
  const x = (v) => Math.log10(Math.min(10, Math.max(1, v))) * 100;
  const svg = (r) => `<svg viewBox="0 0 100 22" preserveAspectRatio="none" aria-hidden="true">
      <line x1="0.3" y1="0" x2="0.3" y2="22" stroke="currentColor" stroke-opacity=".35" stroke-width=".6"/>
      <line x1="${x(r.lo)}" y1="11" x2="${x(r.hi)}" y2="11" stroke="var(--hi)" stroke-width="1.4"/>
      <circle cx="${x(r.odds_ratio)}" cy="11" r="2.6" fill="var(--hi)"/>
    </svg>`;
  const pTxt = (p) => p < 0.001 ? "p<0.001" : `p=${p.toFixed(3)}`;
  $("#drivers").innerHTML = `<div class="drv axis"><span></span><div class="ticks"><span>No effect</span><span>Higher odds</span></div><span></span></div>` +
    m.drivers.map((r) => `<div class="drv"><span>${esc(r.label)} <small class="muted">${pTxt(r.p)}</small></span>${svg(r)}<span class="or up">${r.odds_ratio.toFixed(1)}× higher</span></div>`).join("");
}

function takeaways(m) {
  const get = (s) => m.drivers.find((d) => d.label.includes(s));
  const [y22, y23] = m.squeeze || [];
  const big = get("$1M"), many = get("3+"), us = get("US"), acc = get("Accelerator"), lead = get("lead");
  const lower = (d) => Math.round((1 - d.odds_ratio) * 100);
  const items = [];
  if (y22 && y23) items.push(`<b>The squeeze is visible at the earliest stage:</b> 2022–23 cohorts had ${lower(y22)}–${lower(y23)}% lower odds of a next round than 2015.`);
  if (big && many) items.push(`<b>Round quality predicts the next round:</b> $1M+ (${big.odds_ratio.toFixed(1)}×) and 3+ investors (${many.odds_ratio.toFixed(1)}×) are the strongest signals.`);
  if (us || lead || acc) items.push(`<b>Who is in the round matters:</b> ${[us && `a US investor (${us.odds_ratio.toFixed(1)}×)`, lead && `a named lead (${lead.odds_ratio.toFixed(1)}×)`, acc && `prior accelerator (${acc.odds_ratio.toFixed(1)}×)`].filter(Boolean).join(", ")}.`);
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
  if (m) { kpis(m, feed); drivers(m); takeaways(m); }
  track(a);
  supply(feed);
})();
