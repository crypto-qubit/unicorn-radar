"""Build the public data files the website reads.

    PYTHONPATH=src python scripts/build_feed.py [--days 30]

Writes:
    site/data/feed.json            new private companies, last N days, with tech score
    site/data/archive/YYYY-MM.json every company ever seen, by month of incorporation
                                   (registration history for a future model)
    site/data/base_rates.json      aggregate odds ratios from the Finder model
                                   (only if reports/coefficients_history.csv exists)
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from unicorn_radar import registrar

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "data"

def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def update_archive(companies: list[dict]) -> int:
    by_month = defaultdict(list)
    for c in companies:
        by_month[c["incorporated"][:7]].append(c)
    added = 0
    for month, rows in by_month.items():
        path = DATA / "archive" / f"{month}.json"
        existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        known = {c["number"] for c in existing}
        new = [c for c in rows if c["number"] not in known]
        added += len(new)
        merged = sorted(existing + new, key=lambda c: (c["incorporated"], c["number"]))
        write_json(path, merged)
    return added


# Signals that RAISE the odds of a follow-on round: significant (p<0.05) and
# odds ratio >= 1.5. (file, coefficient, label)
UPLIFT = [
    ("coefficients.csv", "accelerator_before", "Accelerator before the round"),
    ("coefficients_history.csv", "amount_missing", "Round amount undisclosed"),
    ("coefficients.csv", "round_type_SAFE", "SAFE round (vs Pre-Seed)"),
]
MIN_OR, MAX_P = 1.5, 0.05


def build_base_rates() -> None:
    tables = {}
    for name in {f for f, _, _ in UPLIFT}:
        src = ROOT / "reports" / name
        if not src.exists():
            return
        with src.open(encoding="utf-8") as f:
            tables[name] = {r[""]: r for r in csv.DictReader(f)}
    rows = []
    for name, key, label in UPLIFT:
        r = tables[name].get(key)
        if r and float(r["odds_ratio"]) >= MIN_OR and float(r["p_value"]) < MAX_P:
            rows.append({"key": key, "label": label,
                         "odds_ratio": round(float(r["odds_ratio"]), 2),
                         "lo": round(float(r["or_lo"]), 2), "hi": round(float(r["or_hi"]), 2),
                         "p": float(r["p_value"])})
    rows.sort(key=lambda r: -r["odds_ratio"])
    write_json(DATA / "base_rates.json", {
        "question": "After a Pre-Seed/Seed/SAFE round, does the company raise again within 24 months?",
        "n": 1864, "base_rate": 0.39,
        "source": "Finder (Startup Nation Central). Aggregates only.",
        "rows": rows,
    })


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    args = ap.parse_args()

    companies = registrar.build(args.days)
    write_json(DATA / "feed.json", {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "days": args.days,
        "source": "רשם החברות, data.gov.il (מאגר חברות - רשם החברות)",
        "count": len(companies),
        "companies": companies,
    })
    added = update_archive(companies)
    build_base_rates()
    likely = sum(c["tech_score"] >= 60 for c in companies)
    print(f"{len(companies)} new private companies in {args.days} days, "
          f"{likely} with tech score >= 60, {added} new to the archive")


if __name__ == "__main__":
    main()
