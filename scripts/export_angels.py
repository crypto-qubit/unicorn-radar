"""Export per-angel aggregates for the site's Angels tab.

Only aggregates per angel go to the site (deal counts, share that raised again,
main sector). No company names and no deal-level rows from the licensed data.

    PYTHONPATH=src python scripts/export_angels.py   # run angel_map.py first
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "data" / "angels.json"
SHOW = 3               # angels on the site
MIN_RECENT_DEALS = 2   # still investing: at least this many deals since 2024


def clean(s: pd.Series) -> pd.Series:
    return s.str.split().str.join(" ")


def main() -> None:
    amap = pd.read_csv(ROOT / "outputs" / "angel_map.csv")
    bys = pd.read_csv(ROOT / "outputs" / "angel_map_by_sector.csv")
    amap["investor"], bys["investor"] = clean(amap["investor"]), clean(bys["investor"])
    base = float((amap["shrunk_rate"] / amap["lift_vs_base"]).median())

    strong = (amap[(amap["sub_type"] == "Angel") & (amap["lift_vs_base"] > 1)]
              .sort_values("shrunk_rate", ascending=False))
    watch = pd.read_csv(ROOT / "outputs" / "angel_watchlist.csv")
    watch_sector = dict(zip(clean(watch["investor"]), watch["main_sector"]))
    top_sector = (bys[bys["sector"].ne("Unknown")]
                  .sort_values(["investor", "early_deals"], ascending=[True, False])
                  .drop_duplicates("investor").set_index("investor"))

    total = len(strong)
    # Show only angels who still invest (and are alive): they are the deal flow now.
    shown = strong[(strong["deals_since_2024"] >= MIN_RECENT_DEALS)
                   & ~strong["investor"].str.contains(r"\(Late\)")].head(SHOW)
    angels = []
    for _, r in shown.iterrows():
        sec = top_sector.loc[r["investor"]] if r["investor"] in top_sector.index else None
        angels.append({
            "name": r["investor"],
            "early_deals": int(r["early_deals"]),
            "progressed": int(r["progressed"]),
            "rate": round(float(r["shrunk_rate"]), 3),
            "lift": round(float(r["lift_vs_base"]), 2),
            "led": int(r["led"]),
            "deals_since_2024": int(r["deals_since_2024"]),
            "main_sector": sec["sector"] if sec is not None else (
                None if watch_sector.get(r["investor"], "Unknown") == "Unknown" else watch_sector[r["investor"]]),
            "sector_lift": None if sec is None else round(float(sec["lift_vs_base"]), 2),
        })
    OUT.write_text(json.dumps({"base_rate": round(base, 3), "source": "Finder (Startup Nation Central), 2015 to 03/2026",
                               "total_strong": total, "min_recent_deals": MIN_RECENT_DEALS,
                               "angels": angels}, ensure_ascii=False, indent=1))
    print(f"{len(angels)} of {total} strong angels -> {OUT.relative_to(ROOT)} (base rate {base:.1%})")


if __name__ == "__main__":
    main()
