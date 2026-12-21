"""Market-brief aggregates for the Vintage page (site/data/market.json).

drivers: the 5 most significant factors that RAISE the odds of a follow-on
round within 24 months (p<0.05, odds ratio > 1), from the published tables.
squeeze: the 2022 / 2023 cohort effects (vs 2015). Aggregates only.
"""
import csv, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOP = 5
# (table, coefficient, label)
CANDIDATES = [
    ("coefficients_market.csv", "round_1m_plus", "Round of $1M or more"),
    ("coefficients_market.csv", "investors_3plus", "3+ investors in the round"),
    ("coefficients_market.csv", "us_investor", "US investor in the round"),
    ("coefficients_market.csv", "named_lead", "Named lead investor"),
    ("coefficients.csv", "accelerator_before", "Accelerator before the round"),
    ("coefficients.csv", "round_type_SAFE", "SAFE round (vs Pre-Seed)"),
]
SQUEEZE = [("coefficients_history.csv", "round_year_2022", "2022"),
           ("coefficients_history.csv", "round_year_2023", "2023")]


def row(tables, t, key, label):
    r = tables[t][key]
    return {"label": label, "odds_ratio": round(float(r["odds_ratio"]), 2),
            "lo": round(float(r["or_lo"]), 2), "hi": round(float(r["or_hi"]), 2),
            "p": float(r["p_value"])}


def main() -> None:
    tables = {}
    for name in {t for t, _, _ in CANDIDATES + SQUEEZE}:
        with (ROOT / "reports" / name).open(encoding="utf-8") as f:
            tables[name] = {r[""]: r for r in csv.DictReader(f)}
    up = [row(tables, *c) for c in CANDIDATES]
    up = sorted([r for r in up if r["odds_ratio"] > 1 and r["p"] < 0.05], key=lambda r: r["p"])[:TOP]
    with (ROOT / "reports" / "followon_by_year.csv").open(encoding="utf-8") as f:
        by_year = [{"year": r["round_year"], "n": int(r["n"]), "rate": float(r["rate"])} for r in csv.DictReader(f)]
    n = sum(y["n"] for y in by_year)
    out = {"n": n, "base_rate": round(sum(y["n"] * y["rate"] for y in by_year) / n, 3), "window_months": 24,
           "by_year": by_year,
           "source": "Startup Nation Central (Finder), Pre-Seed/Seed/SAFE rounds 2015 to 03/2024",
           "drivers": up,
           "squeeze": [row(tables, *s) for s in SQUEEZE]}
    (ROOT / "site" / "data" / "market.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for r in up:
        print(f"{r['label']:32s} {r['odds_ratio']:.2f}x  p={r['p']:.4f}")


if __name__ == "__main__":
    main()
