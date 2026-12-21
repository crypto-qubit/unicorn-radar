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

# Which coefficients to show as context, with Hebrew labels.
BASE_RATE_LABELS = {
    "sector_grp_Cleantech": "סקטור: קלינטק",
    "sector_grp_Digital Health and Medical Technologies": "סקטור: בריאות דיגיטלית ומכשור רפואי",
    "sector_grp_Fintech and eCommerce": "סקטור: פינטק ואיקומרס",
    "sector_grp_Social Media and Advertising": "סקטור: מדיה חברתית ופרסום",
    "sector_grp_Security and Safety Technologies": "סקטור: סייבר ואבטחה",
    "sector_grp_Software Applications": "סקטור: אפליקציות תוכנה",
    "sector_grp_Enterprise Solutions": "סקטור: פתרונות לארגונים",
    "sector_grp_Industrial Technologies": "סקטור: טכנולוגיות תעשייה",
    "sector_grp_Pharmaceuticals": "סקטור: פארמה",
    "b2c": "מוכרת לצרכנים (B2C)",
    "b2g": "מוכרת לממשלה (B2G)",
    "round_type_Seed": "סבב Seed (מול Pre-Seed)",
    "round_type_SAFE": "סבב SAFE (מול Pre-Seed)",
    "round_year_2022": "גייסה ב-2022 (מול 2015)",
    "round_year_2023": "גייסה ב-2023 (מול 2015)",
}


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


def build_base_rates() -> None:
    src = ROOT / "reports" / "coefficients_history.csv"
    if not src.exists():
        return
    rows = []
    with src.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = r[""]
            if key in BASE_RATE_LABELS:
                rows.append({"key": key, "label": BASE_RATE_LABELS[key],
                             "odds_ratio": round(float(r["odds_ratio"]), 2),
                             "lo": round(float(r["or_lo"]), 2), "hi": round(float(r["or_hi"]), 2),
                             "p": float(r["p_value"])})
    rows.sort(key=lambda r: r["odds_ratio"])
    write_json(DATA / "base_rates.json", {
        "question": "חברה גייסה Pre-Seed/Seed/SAFE: האם תגייס שוב בתוך 24 חודשים?",
        "n": 1864, "base_rate": 0.39,
        "source": "Finder (Startup Nation Central), סבבים 2015–03/2024. נתונים מצטברים בלבד.",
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
