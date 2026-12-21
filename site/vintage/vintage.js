"use strict";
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
  const [y22, y23] = m.squeeze || [];
  const lower = (d) => Math.round((1 - d.odds_ratio) * 100);
  $("#facts").innerHTML = [
    `<li><b>${m.n.toLocaleString("en-US")}</b> companies</li>`,
    `<li><b>${Math.round(m.base_rate * 100)}%</b> raised again within ${m.window_months} months</li>`,
    y22 && y23 ? `<li>2022–23 cohorts: <b>${lower(y22)}–${lower(y23)}%</b> lower odds than 2015</li>` : "",
  ].join("");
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

(async function main() {
  const [m, a, feed] = await Promise.all([
    load("../data/market.json", null),
    load("../data/angels.json", {}),
    load("../data/feed.json", {}),
  ]);
  const when = feed.generated_at ? new Date(feed.generated_at) : new Date();
  $("#asof").textContent = when.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
  $("#updated").textContent = "Updated " + when.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  if (m) { facts(m); lookFor(m); }
  angels(a);
})();
