"use strict";
// Scripts run here: switch from "all sections stacked" to tabs.
document.documentElement.classList.remove("nojs");

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-GB",
  { day: "numeric", month: "short", year: "numeric" });

let companies = [];   // registrar feed: used for the city of each pick

async function load(path, fallback) {
  try {
    const r = await fetch(path, { cache: "no-cache" });
    return r.ok ? await r.json() : fallback;
  } catch { return fallback; }
}

/* ---------- tabs ---------- */
// In-page links switch views in JS, so tabs also work in viewers that
// refuse to follow links (file previews, mail clients).
let current = location.hash || "#feed";
const hashNow = () => current.slice(1);
document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest('a[href^="#"]');
  if (!a) return;
  e.preventDefault();
  current = a.getAttribute("href");
  try { history.replaceState(null, "", current); } catch {}
  showTab();
});
window.addEventListener("hashchange", () => { current = location.hash || "#feed"; showTab(); });

function showTab() {
  const name = hashNow() || "feed";
  const isPick = name.startsWith("pick-") || name === "picks";
  const valid = ["method", "angels"].includes(name) ? name : "feed";
  document.querySelectorAll(".tab").forEach((t) => (t.hidden = t.id !== "tab-" + valid));
  document.querySelectorAll(".tabs a").forEach((a) =>
    a.setAttribute("aria-selected", String(a.dataset.tab === valid)));
  if (valid === "feed" && sortedPicks.length) renderPick();
  if (isPick) document.getElementById("picks")?.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
}

/* ---------- founders ---------- */
// Founder background signals from the thesis. Filled by hand in picks.json.
const SIGNALS = {
  serial: { label: "Serial founder" },
  tech_unit: { label: "Tech unit", hint: "8200, Mamram or another IDF tech unit" },
  "8200": { label: "Tech unit" },
  cyber: { label: "Cyber" },
  ex_vc: { label: "Ex-VC", hint: "Likely to raise from the same fund" },
  ex_mnc: { label: "Ex-MNC", hint: "Left a multinational to found" },
};

function chip(sig) {
  const def = SIGNALS[sig.type] || { label: sig.type };
  const text = esc(def.label + (sig.detail ? `: ${sig.detail}` : ""));
  const title = def.hint ? ` title="${esc(def.hint)}"` : "";
  return sig.url
    ? `<a class="sig" href="${esc(sig.url)}" target="_blank" rel="noopener"${title}>${text} ↗</a>`
    : `<span class="sig"${title}>${text}</span>`;
}

function personHtml(f, checked) {
  const label = `${esc(f.name)}${f.role ? ` <span class="muted">${esc(f.role)}</span>` : ""}`;
  const name = f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener">${label}</a>` : label;
  const sigs = f.signals || [];
  const none = checked && !sigs.length ? `<span class="nosig">No signals in public sources</span>` : "";
  return `<div class="person">${name}${sigs.map(chip).join("")}${none}</div>`;
}

function foundersBlock(p) {
  const founders = p.founders || [];
  const checked = !!p.background_checked;
  if (!founders.length) {
    const q = encodeURIComponent(p.name);
    return `<span class="muted">${esc(p.founders_note || "Not known yet.")}</span>
      <a href="https://www.linkedin.com/search/results/people/?keywords=${q}" target="_blank" rel="noopener">Find on LinkedIn</a>`;
  }
  return founders.map((f) => personHtml(f, checked)).join("") +
    (checked ? `<div class="tocheck">Checked ${esc(fmtDate(p.background_checked))}, public sources.</div>` : "");
}

/* ---------- score ---------- */
// 3 significant research variables known at registration + 4 thesis founder signals.
// A transparent checklist, not a probability.
const MEET_MIN = 70;
const ADVANCED_STAGES = ["Released", "Beta", "Alpha", "R&D", "Customer Development", "Clinical Trial"];
const foundersCount = (p) => p.founders_count ?? (p.founders || []).length;

function score(p) {
  const fs = p.founders || [];
  const has = (type) => fs.some((f) => (f.signals || []).some((x) => x.type === type || (type === "tech_unit" && x.type === "8200")));
  const items = [
    { src: "research", label: "Advanced product stage", ok: ADVANCED_STAGES.includes(p.product_stage) },
    { src: "research", label: "B2B (not B2C)", ok: p.b2c === false },
    { src: "research", label: "2+ founders", ok: foundersCount(p) >= 2 },
    { src: "thesis", label: "Serial founder", ok: has("serial") },
    { src: "thesis", label: "Tech unit / cyber", ok: has("tech_unit") || has("cyber") },
    { src: "thesis", label: "Ex-VC", ok: has("ex_vc") },
    { src: "thesis", label: "Ex-MNC", ok: has("ex_mnc") },
  ];
  return { total: items.filter((i) => i.ok).length, max: items.length, items };
}
const pct = (p) => { const sc = score(p); return Math.round((100 * sc.total) / sc.max); };
const pctClass = (v) => (v > MEET_MIN ? "hi" : "mid");

function paperRows(p) {
  const n = foundersCount(p);
  return [
    { name: "Product stage", paper: "Significant", value: p.product_stage || "Unknown", ok: ADVANCED_STAGES.includes(p.product_stage) },
    { name: "Business model", paper: "B2C: negative", value: p.business_model || (p.b2c ? "B2C" : "Unknown"), ok: p.b2c === false },
    { name: "Founders", paper: "Significant", value: n ? String(n) : "Unknown", ok: n >= 2 },
    { name: "Sector", paper: "Significant", value: p.sector || "Unknown", ok: null },
  ];
}

/* ---------- radar: one company per page ---------- */
let sortedPicks = [];
// "?all" (or the 5-company file) shows every company I checked, not only the radar pick.
const SHOW_ALL = new URLSearchParams(location.search).has("all") ||
  (typeof EMBED !== "undefined" && EMBED.all === true);
function renderPicks(picks) {
  // Only picks on the radar, in the order I set (then by score).
  sortedPicks = picks.filter((p) => SHOW_ALL || !p.hidden)
    .sort((a, b) => (a.order ?? 99) - (b.order ?? 99) || score(b).total - score(a).total);
  renderPick();
}

function renderPick() {
  const box = $("#picks");
  if (!sortedPicks.length) { box.innerHTML = `<p class="empty">First pick coming soon.</p>`; return; }
  let active = sortedPicks.findIndex((p) => "pick-" + p.number === hashNow());
  if (active < 0) active = 0;
  // Every company is rendered; only the active one is shown. Where scripts
  // don't run (phone viewers), CSS shows them all one below another.
  box.innerHTML = (sortedPicks.length > 1 ? `<nav class="pager">
      ${sortedPicks.map((q, j) => `<a href="#pick-${q.number}" class="${j === active ? "on" : ""}">${esc(q.name)} <span class="pct ${pctClass(pct(q))}">${pct(q)}%</span></a>`).join("")}
    </nav>` : "") + sortedPicks.map((q, j) => companyHtml(q, j, j === active)).join("");
}

function companyHtml(p, i, on) {
  const sc = score(p);
  const v = pct(p);
  const reg = companies.find((c) => c.number === p.number);
  const meta = [p.sector, p.incorporated && `Registered ${fmtDate(p.incorporated)}`,
                p.city_en, p.number && `Co. no. ${p.number}`].filter(Boolean);
  const list = (xs, none) => xs && xs.length
    ? `<ul>${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="muted">${none}</p>`;
  const mark = (ok) => ok === null ? `<span class="m na">·</span>` : ok ? `<span class="m yes">✓</span>` : `<span class="m no">–</span>`;
  // No wrap-around: with two companies both arrows would point to the same one.
  const prev = sortedPicks[i - 1];
  const next = sortedPicks[i + 1];

  return `
    <article class="company"${on ? "" : " hidden"}>
      <header class="co-head">
        <div>
          <h2>${esc(p.name)}</h2>
          <p class="co-line">${esc(p.one_liner || "")}</p>
          <div class="muted small">${meta.map(esc).join(" · ")}</div>
        </div>
        <div class="verdict ${pctClass(v)}"><span>${v > MEET_MIN ? "Meet" : "Check"}</span><b>${v}%</b><small>${sc.total} of ${sc.max} signals</small></div>
      </header>

      <section class="block">
        <h3>Why meet them</h3>
        <ol class="reasons">${(p.meet_reasons || []).map((r) => `<li>${esc(r)}</li>`).join("")}</ol>
      </section>

      <section class="block">
        <h3>Research variables</h3>
        <table class="params">
          <thead><tr><th>Variable · finding</th><th>${esc(p.name)}</th><th></th></tr></thead>
          <tbody>${paperRows(p).map((r) => `<tr><td><b>${esc(r.name)}</b><div class="muted small">${esc(r.paper)}</div></td><td>${esc(r.value)}</td><td>${mark(r.ok)}</td></tr>`).join("")}</tbody>
        </table>
      </section>

      <section class="block">
        <h3>Founders</h3>
        <div class="thesis-row">${sc.items.filter((x) => x.src === "thesis").map((x) => `<span class="tchip ${x.ok ? "on" : ""}">${x.ok ? "✓" : "–"} ${esc(x.label)}</span>`).join("")}</div>
        <div class="founders">${foundersBlock(p)}</div>
      </section>

      <section class="block cols">
        <div><h4>✓ Facts</h4>${list(p.facts, "—")}</div>
        <div><h4>◌ Company claims</h4>${list(p.claims, "None stated")}</div>
      </section>
      ${p.links && p.links.length ? `<p class="small">${p.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)} ↗</a>`).join(" · ")}</p>` : ""}

      ${sortedPicks.length > 1 ? `<footer class="co-nav">
        ${prev ? `<a href="#pick-${prev.number}">← ${esc(prev.name)}</a>` : "<span></span>"}
        <span class="muted small">${i + 1} of ${sortedPicks.length}</span>
        ${next ? `<a href="#pick-${next.number}">${esc(next.name)} →</a>` : "<span></span>"}
      </footer>` : ""}
    </article>`;
}

/* ---------- angels ---------- */
function renderAngels(d) {
  const angels = (d && d.angels) || [];
  const base = d && d.base_rate;
  $("#angelsBase").textContent = base ? `${Math.round(base * 100)}%` : "";
  if (d && d.total_strong) {
    $("#angelsCount").textContent = `${angels.length} of ${d.total_strong} above-average angels: those still investing (${d.min_recent_deals}+ deals since 2024).`;
  }
  $("#angels").innerHTML = angels.map((a, i) => {
    const q = encodeURIComponent(a.name);
    const pctA = Math.round(a.rate * 100);
    return `<article class="angel">
      <div class="angel-head">
        <div><span class="rank">${i + 1}</span><h3>${esc(a.name)}</h3>
          <div class="muted small">${esc(a.main_sector || "Multi-sector")}</div></div>
        ${a.deals_since_2024 ? `<span class="rel">Active: ${a.deals_since_2024} deals since 2024</span>` : ""}
      </div>
      <p class="angel-stat"><b>${a.progressed} of ${a.early_deals}</b> early-stage companies raised again within 24 months</p>
      <div class="bar" title="Shrunk rate ${pctA}% vs average ${Math.round(base * 100)}%">
        <span class="fill" style="width:${pctA}%"></span><span class="base" style="inset-inline-start:${Math.round(base * 100)}%"></span>
      </div>
      <p class="small muted">${a.lift.toFixed(1)}× average${a.led ? ` · led ${a.led} rounds` : ""}</p>
      <p class="small links">
        <a href="https://www.linkedin.com/search/results/people/?keywords=${q}" target="_blank" rel="noopener">LinkedIn</a> ·
        <a href="https://x.com/search?q=${q}&f=user" target="_blank" rel="noopener">X</a>
      </p>
    </article>`;
  }).join("");
}

/* ---------- methodology ---------- */
function rateSvg(r) {
  // log scale from 1 (average, left edge) to 10
  const x = (v) => Math.log10(Math.min(10, Math.max(1, v))) * 100;
  return `<svg viewBox="0 0 100 22" preserveAspectRatio="none" aria-hidden="true">
    <line x1="0.3" y1="0" x2="0.3" y2="22" stroke="currentColor" stroke-opacity=".35" stroke-width=".6"/>
    <line x1="${x(r.lo)}" y1="11" x2="${x(r.hi)}" y2="11" stroke="var(--hi)" stroke-width="1.4"/>
    <circle cx="${x(r.odds_ratio)}" cy="11" r="2.6" fill="var(--hi)"/>
  </svg>`;
}

function renderMethod(br) {
  if (!br) { $("#modelCallout").hidden = true; return; }
  $("#modelCallout").innerHTML = [
    [br.n.toLocaleString("en-US"), "companies with an early round"],
    [Math.round(br.base_rate * 100) + "%", "raised again within 24 months"],
  ].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
  const axis = `<div class="rate axis"><span></span>
      <div class="ticks"><span>Average</span><span>Higher odds</span></div><span></span></div>`;
  const row = (r) => `<div class="rate">
      <span>${esc(r.label)}</span>
      ${rateSvg(r)}
      <span class="or up">${r.odds_ratio.toFixed(1)}× higher</span>
    </div>`;
  $("#baseRates").innerHTML = axis + br.rows.map(row).join("");
}

/* ---------- boot ---------- */
(async function main() {
  showTab();
  const [feed, picks, br, angels] = await Promise.all([
    load("data/feed.json", { companies: [] }),
    load("data/picks.json", []),
    load("data/base_rates.json", null),
    load("data/angels.json", null),
  ]);
  companies = feed.companies;
  if (feed.generated_at) {
    $("#updated").textContent = "Updated " + new Date(feed.generated_at).toLocaleString("en-GB",
      { dateStyle: "medium", timeStyle: "short" });
  }
  renderAngels(angels);
  renderPicks(picks);
  showTab();
  renderMethod(br);
})();
