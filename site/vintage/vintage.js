"use strict";
// Scripts run: switch from "all sections stacked" to tabs.
document.documentElement.classList.remove("nojs");
// One-page research brief: the model, what it says to look for, the angels I follow.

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

// What each model factor means, phrased as something to look for.
const LOOK_FOR = {
  "Round of $1M or more": ["A first round of $1M or more", "Round size"],
  "3+ investors in the round": ["Three or more investors in the round", "Syndicate"],
  "US investor in the round": ["A US investor in the round", "Investor geography"],
  "Accelerator before the round": ["An accelerator before raising", "Company history"],
  "Named lead investor": ["A named lead investor", "Round structure"],
  "SAFE round (vs Pre-Seed)": ["Raised on a SAFE rather than a priced Pre-Seed", "Round structure"],
};

function facts(m) {
  const ys = m.by_year || [];
  const peak = ys.reduce((a, y) => (y.rate > (a?.rate ?? -1) ? y : a), null);
  const last = ys[ys.length - 1];
  $("#facts").innerHTML = [
    `<li><b>${m.n.toLocaleString("en-US")}</b> companies, ${ys.length ? `${ys[0].year}–${last.year}` : ""}</li>`,
    `<li><b>${Math.round(m.base_rate * 100)}%</b> raised again within ${m.window_months} months</li>`,
    peak && last ? `<li>From <b>${Math.round(peak.rate * 100)}%</b> (${peak.year}) to <b>${Math.round(last.rate * 100)}%</b> (${last.year})</li>` : "",
  ].join("");
  byYear(m);
}

// Bar chart: raw follow-on rate per cohort year, with the overall average.
function byYear(m) {
  const ys = m.by_year || [];
  if (!ys.length) return;
  const W = 640, H = 150, top = 18, bottom = 20, gap = 10;
  const max = 0.5, bw = (W - gap * (ys.length - 1)) / ys.length;
  const y = (v) => top + (H - top - bottom) * (1 - v / max);
  const avgY = y(m.base_rate);
  const bars = ys.map((d, i) => {
    const x = i * (bw + gap), low = d.rate < m.base_rate - 0.05;
    return `<rect x="${x}" y="${y(d.rate)}" width="${bw}" height="${H - bottom - y(d.rate)}" rx="3"
        fill="${low ? "#ff6b8b" : "var(--accent)"}" fill-opacity="${low ? 0.85 : 0.8}"/>
      <text class="v${low ? " low" : ""}" x="${x + bw / 2}" y="${y(d.rate) - 5}" text-anchor="middle">${Math.round(d.rate * 100)}%</text>
      <text x="${x + bw / 2}" y="${H - 5}" text-anchor="middle">${d.year}</text>`;
  }).join("");
  $("#byYear").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Follow-on rate by year of first round">
      ${bars}
      <line x1="0" x2="${W}" y1="${avgY}" y2="${avgY}" stroke="currentColor" stroke-opacity=".45" stroke-dasharray="4 4"/>
      <text class="avg" x="${W}" y="${avgY - 4}" text-anchor="end">avg ${Math.round(m.base_rate * 100)}%</text>
    </svg>`;
}

function lookFor(m) {
  // log scale from 1 (no effect, left edge) to 10
  const x = (v) => Math.log10(Math.min(10, Math.max(1, v))) * 100;
  const svg = (r) => `<svg viewBox="0 0 100 22" preserveAspectRatio="none" aria-hidden="true">
      <line x1="0.3" y1="0" x2="0.3" y2="22" stroke="currentColor" stroke-opacity=".35" stroke-width=".6"/>
      <line x1="${x(r.lo)}" y1="11" x2="${x(r.hi)}" y2="11" stroke="var(--hi)" stroke-width="1.4"/>
      <circle cx="${x(r.odds_ratio)}" cy="11" r="2.6" fill="var(--hi)"/>
    </svg>`;
  const pTxt = (p) => (p < 0.001 ? "p<0.001" : `p=${p.toFixed(3)}`);
  $("#look").innerHTML = m.drivers.map((r, i) => {
    const [what, kind] = LOOK_FOR[r.label] || [r.label, ""];
    return `<li><span class="n">${i + 1}</span>
      <span class="what"><b>${esc(what)}</b><span>${esc(kind)} · ${pTxt(r.p)}</span></span>
      ${svg(r)}<span class="x">${r.odds_ratio.toFixed(1)}× odds</span></li>`;
  }).join("");
}

function angels(a) {
  const list = a.angels || [];
  const base = a.base_rate ? Math.round(a.base_rate * 100) : null;
  $("#angelsSub").textContent =
    `${a.total_strong || 40} angels in my data whose early-stage companies raised again more often than average` +
    (base ? ` (${base}%)` : "") +
    `. I follow their activity on LinkedIn and X: likes, comments and new follows show who they are looking at before a round is announced. ${list.length} examples:`;
  $("#angels").innerHTML = list.map((x) => {
    const q = encodeURIComponent(x.name);
    return `<div class="ang">
      <h3>${esc(x.name)}</h3>
      <div class="sec">${esc(x.main_sector || "Multi-sector")}</div>
      <p class="ast"><b>${x.progressed} of ${x.early_deals}</b> companies raised again · <b>${x.lift.toFixed(1)}×</b> average</p>
      <p class="ast">Active: <b>${x.deals_since_2024}</b> deals since 2024</p>
      <p class="links"><a href="https://www.linkedin.com/search/results/people/?keywords=${q}" target="_blank" rel="noopener">LinkedIn</a> · <a href="https://x.com/search?q=${q}&f=user" target="_blank" rel="noopener">X</a></p>
    </div>`;
  }).join("");
}

/* ---------- tabs ---------- */
let current = location.hash || "#research";
function showTab() {
  const name = current.slice(1) === "companies" ? "companies" : "research";
  document.querySelectorAll(".tab").forEach((t) => (t.hidden = t.id !== "tab-" + name));
  document.querySelectorAll(".tabs a").forEach((a) => a.setAttribute("aria-selected", String(a.dataset.tab === name)));
  window.scrollTo(0, 0);
}
// In-page links switch in JS, so tabs also work where links can't be followed.
document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest('a[href^="#"]');
  if (!a) return;
  e.preventDefault();
  current = a.getAttribute("href");
  try { history.replaceState(null, "", current); } catch {}
  showTab();
});
window.addEventListener("hashchange", () => { current = location.hash || "#research"; showTab(); });

/* ---------- companies to check: founders first ---------- */
const SIGNAL = { serial: "Serial founder", tech_unit: "Tech unit", "8200": "Tech unit", cyber: "Cyber", ex_vc: "Ex-VC", ex_mnc: "Ex-MNC" };
function companies(picks) {
  const two = picks.filter((p) => !p.hidden || p.order).sort((a, b) => (a.order ?? 99) - (b.order ?? 99)).slice(0, 2);
  const fmt = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  $("#companies").innerHTML = two.map((p) => {
    const fs = p.founders || [];
    const known = fs.map((f) => `<div class="fdr">
        <div class="who">${f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.name)}</a>` : esc(f.name)} <span>${esc(f.role || "")}</span></div>
        <ul>${(f.signals || []).map((g) => `<li><span class="tag">${esc(SIGNAL[g.type] || g.type)}</span>${g.url ? `<a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.detail || "")}</a>` : esc(g.detail || "")}</li>`).join("")}</ul>
      </div>`).join("");
    const missing = (p.founders_count || fs.length) - fs.length;
    return `<section class="panel co">
      <h3>${esc(p.name)}</h3>
      <p class="line">${esc(p.one_liner || "")}</p>
      <div class="meta">${[p.sector, p.incorporated && "Registered " + fmt(p.incorporated), p.city_en].filter(Boolean).map(esc).join(" · ")}</div>
      ${known}
      ${missing > 0 ? `<div class="fdr unknown">+ ${missing} more co-founder${missing > 1 ? "s" : ""}, not yet identified in public sources.</div>` : ""}
    </section>`;
  }).join("");
}

(async function main() {
  showTab();
  const [m, a, feed, picks] = await Promise.all([
    load("../data/market.json", null),
    load("../data/angels.json", {}),
    load("../data/feed.json", {}),
    load("../data/picks.json", []),
  ]);
  companies(picks);
  const when = feed.generated_at ? new Date(feed.generated_at) : new Date();
  $("#asof").textContent = when.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  $("#updated").textContent = "Updated " + when.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  if (m) { facts(m); lookFor(m); }
  angels(a);
})();
