"""Market-brief aggregates for the Vintage page (site/data/market.json).

Significant (p<0.05) drivers of a follow-on round within 24 months, both
directions, from the published coefficient tables. Aggregates only.
"""
import csv, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
# (table, coefficient, label)
DRIVERS = [
    ("coefficients.csv", "accelerator_before", "Accelerator before the round"),
    ("coefficients.csv", "round_type_SAFE", "SAFE round (vs Pre-Seed)"),
    ("coefficients_history.csv", "b2c", "B2C business model"),
    ("coefficients_history.csv", "round_type_Seed", "Seed round (vs Pre-Seed)"),
    ("coefficients_history.csv", "round_year_2022", "Raised in 2022 (vs 2015)"),
    ("coefficients_history.csv", "sector_grp_Cleantech", "Sector: Cleantech"),
    ("coefficients_history.csv", "round_year_2023", "Raised in 2023 (vs 2015)"),
]


def main() -> None:
    tables = {}
    for name in {t for t, _, _ in DRIVERS}:
        with (ROOT / "reports" / name).open(encoding="utf-8") as f:
            tables[name] = {r[""]: r for r in csv.DictReader(f)}
    rows = []
    for t, key, label in DRIVERS:
        r = tables[t][key]
        if float(r["p_value"]) < 0.05:
            rows.append({"label": label, "odds_ratio": round(float(r["odds_ratio"]), 2),
                         "lo": round(float(r["or_lo"]), 2), "hi": round(float(r["or_hi"]), 2)})
    rows.sort(key=lambda r: -r["odds_ratio"])
    out = {"n": 1864, "base_rate": 0.39, "window_months": 24,
           "source": "Startup Nation Central (Finder), Pre-Seed/Seed/SAFE rounds 2015 to 03/2024",
           "drivers": rows}
    (ROOT / "site" / "data" / "market.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
