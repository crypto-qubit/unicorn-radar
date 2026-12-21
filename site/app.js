"use strict";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("he-IL",
  { weekday: "long", day: "numeric", month: "long" });

const PAGE = 60;
let companies = [];
let shown = PAGE;

async function load(path, fallback) {
  try {
    const r = await fetch(path, { cache: "no-cache" });
    return r.ok ? await r.json() : fallback;
  } catch { return fallback; }
}

/* ---------- tabs ---------- */
function showTab() {
  const name = (location.hash || "#feed").slice(1);
  const isPick = name.startsWith("pick-") || name === "picks";
  const valid = ["method", "angels"].includes(name) ? name : "feed";
  document.querySelectorAll(".tab").forEach((t) => (t.hidden = t.id !== "tab-" + valid));
  document.querySelectorAll(".tabs a").forEach((a) =>
    a.setAttribute("aria-selected", String(a.dataset.tab === valid)));
  if (valid === "feed" && typeof renderPick === "function" && sortedPicks.length) renderPick();
  if (isPick) document.getElementById("picks")?.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
}
window.addEventListener("hashchange", showTab);

/* ---------- feed ---------- */
const CHECK_MIN = 60;
const MEET_MIN = 70; // percent of signals: above this, "meet"
let picksByNumber = new Map();

// One answer per company: what to do now, not what will happen to it.
function answer(c) {
  const p = picksByNumber.get(c.number);
  if (p) {
    const sigs = [...new Set((p.founders || []).flatMap((f) => (f.signals || []).map((x) => (SIGNALS[x.type] || {}).label)))].filter(Boolean);
    const reason = (p.why || p.one_liner) + (sigs.length ? ` רקע הפאונדרים: ${sigs.join(", ")}.` : "");
    const v = pct(p);
    return v > MEET_MIN
      ? { key: "meet", label: "לפגוש", rank: 0, reason, pick: true }
      : { key: "check", label: "לבדוק", rank: 0.5, reason, pick: true };
  }
  if (c.tech_score >= CHECK_MIN) {
    const what = c.category ? `חברת ${c.category}` : "חברת טכנולוגיה";
    return c.physical
      ? { key: "check", label: "לבדוק", rank: 1, reason: `נראית כמו ${what}, שבונה לעולם הפיזי. זה מה שהתזה מחפשת.` }
      : { key: "check", label: "לבדוק", rank: 2, reason: `נראית כמו ${what} חדשה.` };
  }
  return { key: "skip", label: "לא עכשיו", rank: 3, reason: "השם לא מרמז על טכנולוגיה." };
}

// Founder background signals from the thesis. Filled by hand in picks.json.
const SIGNALS = {
  serial: { label: "יזמות חוזרת" },
  tech_unit: { label: "יחידה טכנולוגית", hint: "8200, ממר\"ם או כל יחידה טכנולוגית אחרת" },
  "8200": { label: "יחידה טכנולוגית" },
  cyber: { label: "רקע בסייבר" },
  ex_vc: { label: "עבר ב-VC", hint: "סביר שיגייסו מאותה קרן" },
  ex_mnc: { label: "עבר ב-MNC", hint: "עזבו חברה גלובלית כדי להקים" },
};
const TO_CHECK = "יזמות חוזרת · יחידה טכנולוגית או סייבר · עבר ב-VC · עבר ב-MNC";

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
  const none = checked && !sigs.length ? `<span class="nosig">לא נמצאו סימנים במקורות פומביים</span>` : "";
  const note = f.note ? `<span class="fnote">${esc(f.note)}</span>` : "";
  return `<div class="person">${name}${sigs.map(chip).join("")}${none}${note}</div>`;
}

// `pick` may be undefined (a company nobody has checked yet).
function foundersBlock(pick, companyName) {
  const founders = (pick && pick.founders) || [];
  const checked = !!(pick && pick.background_checked);
  const q = encodeURIComponent(companyName);
  const find = `<a href="https://www.linkedin.com/search/results/people/?keywords=${q}" target="_blank" rel="noopener">למצוא ב-LinkedIn</a>`;
  if (!founders.length) {
    const why = (pick && pick.founders_note) || "עוד לא ידוע.";
    return `<span class="muted">${esc(why)}</span> ${find}` +
      (checked ? "" : `<div class="tocheck">מה לבדוק: ${TO_CHECK}</div>`);
  }
  return founders.map((f) => personHtml(f, checked)).join("") +
    (checked ? `<div class="tocheck">רקע נבדק ב-${esc(fmtShort(pick.background_checked))}, לפי מקורות פומביים.</div>`
             : `<div class="tocheck">רקע עוד לא נבדק: ${TO_CHECK}</div>`);
}

const fmtShort = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("he-IL", { day: "numeric", month: "numeric", year: "numeric" });

function foundersLine(c) {
  const p = picksByNumber.get(c.number);
  return foundersBlock(p, c.name_en || c.name_he);
}

function card(c) {
  const a = answer(c);
  const q = encodeURIComponent(`"${c.name_en || c.name_he}"`);
  return `<article class="card ${a.key}">
    <div class="ans ${a.key}${a.pick && a.key === "check" ? " mid" : ""}">${a.label}${a.pick ? `<small class="pct ${pctClass(pct(picksByNumber.get(c.number)))}">${pct(picksByNumber.get(c.number))}%</small>` : ""}</div>
    <div class="body">
      <div class="en">${esc(c.name_en || c.name_he)}</div>
      <div class="sub">${c.name_en ? esc(c.name_he) + " · " : ""}${esc(c.city || "עיר לא ידועה")} · ח.פ. ${esc(c.number)}</div>
      <p class="reason">${esc(a.reason)}</p>
      <div class="founders"><strong>פאונדרים:</strong> ${foundersLine(c)}</div>
      ${a.pick
        ? `<a class="small" href="#pick-${esc(c.number)}">לדף החברה ←</a>`
        : `<a class="small" href="https://www.google.com/search?q=${q}" target="_blank" rel="noopener">חיפוש בגוגל</a>`}
    </div>
  </article>`;
}

function inPeriod() {
  const since = new Date();
  since.setDate(since.getDate() - +$("#days").value);
  const sinceIso = since.toISOString().slice(0, 10);
  return companies.filter((c) => c.incorporated >= sinceIso);
}

function filtered() {
  const q = $("#q").value.trim().toLowerCase();
  const showSkip = $("#showSkip").checked;
  return inPeriod()
    .filter((c) => showSkip || answer(c).key !== "skip")
    .filter((c) => !q || `${c.name_en} ${c.name_he} ${c.city}`.toLowerCase().includes(q))
    .sort((x, y) => (y.incorporated.localeCompare(x.incorporated)) || (answer(x).rank - answer(y).rank));
}

function renderStats() {
  const counts = { meet: 0, check: 0, skip: 0 };
  inPeriod().forEach((c) => counts[answer(c).key]++);
  $("#stats").innerHTML = [
    ["meet", "לפגוש"], ["check", "לבדוק"], ["skip", "לא עכשיו"],
  ].map(([k, l]) => `<span class="ans ${k}">${l}</span> <b>${counts[k]}</b>`).join('<span class="sep"></span>');
}

function renderFeed() {
  renderStats();
  const rows = filtered();
  if (!rows.length) {
    $("#feed").innerHTML = `<p class="empty">אין חברות שעונות על החיפוש.</p>`;
    $("#more").hidden = true;
    return;
  }
  let html = "", day = "";
  for (const c of rows.slice(0, shown)) {
    if (c.incorporated !== day) {
      day = c.incorporated;
      html += `<h3 class="day">${esc(fmtDate(day))}</h3>`;
    }
    html += card(c);
  }
  $("#feed").innerHTML = html;
  $("#more").hidden = rows.length <= shown;
}

/* ---------- picks ---------- */
// Ranking = conclusions from my thesis research (paper) + founder signals (thesis).
// A transparent checklist, not a probability.
const ADVANCED_STAGES = ["Released", "Beta", "Alpha", "R&D", "Customer Development", "Clinical Trial"];
function score(p) {
  const fs = p.founders || [];
  const has = (type) => fs.some((f) => (f.signals || []).some((x) => x.type === type || (type === "tech_unit" && x.type === "8200")));
  const items = [
    { src: "עבודה", label: "מוצר בשלב מתקדם (לא רעיון)", ok: ADVANCED_STAGES.includes(p.product_stage) },
    { src: "עבודה", label: "מודל עסקי B2B (לא B2C)", ok: p.b2c === false },
    { src: "עבודה", label: "יותר ממייסד אחד ידוע", ok: foundersCount(p) >= 2 },
    { src: "תזה", label: "יזמות חוזרת", ok: has("serial") },
    { src: "תזה", label: "יחידה טכנולוגית או סייבר", ok: has("tech_unit") || has("cyber") },
    { src: "תזה", label: "עבר ב-VC", ok: has("ex_vc") },
    { src: "תזה", label: "עבר ב-MNC", ok: has("ex_mnc") },
  ];
  return { total: items.filter((i) => i.ok).length, max: items.length, items };
}

const pct = (p) => { const sc = score(p); return Math.round((100 * sc.total) / sc.max); };
const pctClass = (v) => (v > MEET_MIN ? "hi" : "mid");

function scoreHtml(p) {
  const sc = score(p);
  return `<details class="score-box">
    <summary><span class="score-num">${pct(p)}%</span> בדירוג לפי ממצאי העבודה והתזה</summary>
    <ul>${sc.items.map((i) => `<li class="${i.ok ? "ok" : "no"}">${i.ok ? "✓" : "–"} ${esc(i.label)} <span class="muted">(${i.src})</span></li>`).join("")}</ul>
  </details>`;
}

let sortedPicks = [];
function renderPicks(picks) {
  // Only picks on the radar, in the order I set (then by score).
  sortedPicks = picks.filter((p) => !p.hidden)
    .sort((a, b) => (a.order ?? 99) - (b.order ?? 99) || score(b).total - score(a).total);
  renderPick();
}

// Significant variables from my thesis that are already known at registration.
const foundersCount = (p) => p.founders_count ?? (p.founders || []).length;

function paperRows(p) {
  const n = foundersCount(p);
  return [
    { name: "שלב מוצר", paper: "מובהק במודל",
      value: p.product_stage || "לא ידוע", ok: ADVANCED_STAGES.includes(p.product_stage) },
    { name: "מודל עסקי", paper: "B2C: מקדם שלילי",
      value: p.business_model || (p.b2c ? "B2C" : "לא ידוע"), ok: p.b2c === false },
    { name: "מייסדים ידועים", paper: "מובהק במודל",
      value: n ? String(n) : "לא ידוע", ok: n >= 2 },
    { name: "סקטור", paper: "מובהק במודל",
      value: p.sector || "לא ידוע", ok: null },
  ];
}

function renderPick() {
  const box = $("#picks");
  if (!sortedPicks.length) { box.innerHTML = `<p class="empty">הבחירה הראשונה בדרך.</p>`; return; }
  const hash = location.hash.slice(1);
  let i = sortedPicks.findIndex((p) => "pick-" + p.number === hash);
  if (i < 0) i = 0;
  const p = sortedPicks[i];
  const sc = score(p);
  const reg = companies.find((c) => c.number === p.number);
  const meta = [p.sector, p.incorporated && `נרשמה ${fmtDate(p.incorporated)}`,
                reg && reg.city, p.number && `ח.פ. ${p.number}`].filter(Boolean);
  const list = (xs, none) => xs && xs.length
    ? `<ul>${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="muted">${none}</p>`;
  const mark = (ok) => ok === null ? `<span class="m na">·</span>` : ok ? `<span class="m yes">✓</span>` : `<span class="m no">–</span>`;
  const thesis = sc.items.filter((x) => x.src === "תזה");
  // No wrap-around: with two companies both arrows would point to the same one.
  const prev = sortedPicks[i - 1];
  const next = sortedPicks[i + 1];

  box.innerHTML = `
    <nav class="pager">
      ${sortedPicks.map((q, j) => `<a href="#pick-${q.number}" class="${j === i ? "on" : ""}">${esc(q.name)} <span class="pct ${pctClass(pct(q))}">${pct(q)}%</span></a>`).join("")}
    </nav>
    <article class="company">
      <header class="co-head">
        <div>
          <h2>${esc(p.name)}</h2>
          <p class="co-line">${esc(p.one_liner || "")}</p>
          <div class="muted small">${meta.map(esc).join(" · ")}</div>
        </div>
        <div class="verdict ${pctClass(pct(p))}"><span>${pct(p) > MEET_MIN ? "לפגוש" : "לבדוק"}</span><b>${pct(p)}%</b><small>${sc.total} מתוך ${sc.max} סימנים</small></div>
      </header>

      <section class="block">
        <h3>למה לפגוש אותם</h3>
        <ol class="reasons">${(p.meet_reasons || [p.why]).filter(Boolean).map((r) => `<li>${esc(r)}</li>`).join("")}</ol>
      </section>

      <section class="block">
        <h3>הפרמטרים המובהקים מהעבודה שלי</h3>
        <p class="muted small">משתנים מובהקים במודל ה-GLM הסופי, שידועים כבר ביום הרישום.</p>
        <table class="params">
          <thead><tr><th>משתנה · ממצא</th><th>${esc(p.name)}</th><th></th></tr></thead>
          <tbody>${paperRows(p).map((r) => `<tr><td><b>${esc(r.name)}</b><div class="muted small">${esc(r.paper)}</div></td><td>${esc(r.value)}</td><td>${mark(r.ok)}</td></tr>`).join("")}</tbody>
        </table>
      </section>

      <section class="block">
        <h3>הפאונדרים</h3>
        <div class="thesis-row">${thesis.map((x) => `<span class="tchip ${x.ok ? "on" : ""}">${x.ok ? "✓" : "–"} ${esc(x.label)}</span>`).join("")}</div>
        <div class="founders">${foundersBlock(p, p.name)}</div>
      </section>

      <section class="block cols">
        <div><h4>✓ עובדות</h4>${list(p.facts, "—")}</div>
        <div><h4>◌ מה החברה טוענת</h4>${list(p.claims, "לא צוינו טענות")}</div>
      </section>
      ${p.to_check && p.to_check.length ? `<p class="small"><strong>לבדוק בפגישה:</strong> ${p.to_check.map(esc).join(", ")}</p>` : ""}
      ${p.links && p.links.length ? `<p class="small">${p.links.map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)} ↗</a>`).join(" · ")}</p>` : ""}

      <footer class="co-nav">
        ${prev ? `<a href="#pick-${prev.number}">→ ${esc(prev.name)}</a>` : "<span></span>"}
        <span class="muted small">${i + 1} מתוך ${sortedPicks.length}</span>
        ${next ? `<a href="#pick-${next.number}">${esc(next.name)} ←</a>` : "<span></span>"}
      </footer>
    </article>`;
}

/* ---------- angels ---------- */
function renderAngels(d) {
  const angels = (d && d.angels) || [];
  const base = d && d.base_rate;
  $("#angelsBase").textContent = base ? `${Math.round(base * 100)}%` : "";
  if (d && d.total_strong) {
    $("#angelsCount").textContent = `${angels.length} מתוך ${d.total_strong} אנג'לים מעל הממוצע: אלה שעדיין משקיעים, עם לפחות ${d.min_recent_deals} עסקאות מאז 2024.`;
  }
  $("#angels").innerHTML = angels.map((a, i) => {
    const q = encodeURIComponent(a.name);
    const pctA = Math.round(a.rate * 100);
    return `<article class="angel">
      <div class="angel-head">
        <div><span class="rank">${i + 1}</span><h3>${esc(a.name)}</h3>
          <div class="muted small">${esc(a.main_sector || "כמה סקטורים")}</div></div>
        ${a.deals_since_2024 ? `<span class="rel">פעיל: ${a.deals_since_2024} עסקאות מאז 2024</span>` : ""}
      </div>
      <p class="angel-stat"><b>${a.progressed} מתוך ${a.early_deals}</b> חברות שהוא השקיע בהן בסבב מוקדם גייסו שוב תוך 24 חודשים</p>
      <div class="bar" title="ציון מתוקנן ${pctA}% מול ממוצע ${Math.round(base * 100)}%">
        <span class="fill" style="width:${pctA}%"></span><span class="base" style="inset-inline-start:${Math.round(base * 100)}%"></span>
      </div>
      <p class="small muted">פי ${a.lift.toFixed(1)} מהממוצע${a.led ? ` · הוביל ${a.led} סבבים` : ""}</p>
      <p class="small links">
        <a href="https://www.linkedin.com/search/results/people/?keywords=${q}" target="_blank" rel="noopener">LinkedIn</a> ·
        <a href="https://x.com/search?q=${q}&f=user" target="_blank" rel="noopener">X</a>
      </p>
    </article>`;
  }).join("");
}

/* ---------- method ---------- */
function rateSvg(r) {
  // log scale, 0.1 .. 10, with 1 in the middle
  const x = (v) => (Math.log10(Math.min(10, Math.max(0.1, v))) + 1) * 50;
  return `<svg viewBox="0 0 100 22" preserveAspectRatio="none" aria-hidden="true">
    <line x1="50" y1="0" x2="50" y2="22" stroke="currentColor" stroke-opacity=".25" stroke-width=".4"/>
    <line x1="${x(r.lo)}" y1="11" x2="${x(r.hi)}" y2="11" stroke="var(--accent)" stroke-width="1.4"/>
    <circle cx="${x(r.odds_ratio)}" cy="11" r="2.6" fill="var(--accent)"/>
  </svg>`;
}

function renderMethod(br) {
  if (!br) { $("#modelCallout").hidden = true; return; }
  $("#modelCallout").innerHTML = [
    [br.n.toLocaleString("he-IL"), "חברות שגייסו סבב מוקדם"],
    [Math.round(br.base_rate * 100) + "%", "גייסו שוב בתוך 24 חודשים"],
  ].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join("");
  // Plain words instead of an odds ratio: "22% פחות" / "פי 2.1 יותר".
  const effect = (or) => or < 1 ? `${Math.round((1 - or) * 100)}% פחות` : `פי ${or.toFixed(1)} יותר`;
  const axis = `<div class="rate axis"><span></span>
      <div class="ticks"><span>פחות סיכוי</span><span>כמו הממוצע</span><span>יותר סיכוי</span></div><span></span></div>`;
  const row = (r) => `<div class="rate">
      <span>${esc(r.label)}</span>
      ${rateSvg(r)}
      <span class="or ${r.odds_ratio < 1 ? "down" : "up"}">${effect(r.odds_ratio)}</span>
    </div>`;
  const sig = br.rows.filter((r) => r.p < 0.05);
  const rest = br.rows.filter((r) => r.p >= 0.05);
  $("#baseRates").innerHTML = axis + sig.map(row).join("") +
    (rest.length ? `<details class="more-rates">
      <summary>עוד ${rest.length} פרופילים בלי הבדל מובהק</summary>
      <p class="muted">ההבדל כאן קטן מדי ביחס לכמות הנתונים, אז אי אפשר לומר שהוא אמיתי.</p>
      ${axis}${rest.map(row).join("")}
    </details>` : "") +
    `<p class="muted">${esc(br.source)}</p>`;
}

/* ---------- boot ---------- */
(async function main() {
  showTab();
  const [feed, picks, br] = await Promise.all([
    load("data/feed.json", { companies: [], count: 0, days: 30 }),
    load("data/picks.json", []),
    load("data/base_rates.json", null),
  ]);
  renderAngels(await load("data/angels.json", []));
  companies = feed.companies;
  picksByNumber = new Map(picks.map((p) => [p.number, p]));
  if (feed.generated_at) {
    $("#updated").textContent = "עודכן: " + new Date(feed.generated_at).toLocaleString("he-IL",
      { dateStyle: "medium", timeStyle: "short" });
  }
  renderPicks(picks);
  showTab();
  renderMethod(br);
})();
