"""Angel map: which early investors keep backing companies that go on to raise again.

Purpose: networking, not scoring companies. An angel who repeatedly backs
companies that reach the next round is a source of early deal flow.

    PYTHONPATH=src python scripts/angel_map.py
    PYTHONPATH=src python scripts/angel_map.py --sector "Security and Safety Technologies"

Writes (individual names from licensed data: gitignored):
    outputs/angel_map.csv            one row per investor, all sectors
    outputs/angel_map_by_sector.csv  one row per investor x sector
    outputs/angel_watchlist.csv      top 25 active angels, for the weekly check

Sector comes from the startup table. Companies missing there (mostly ones that
closed) are "Unknown": they count in the overall map but not in a sector.
"""

from __future__ import annotations

from pathlib import Path

import argparse

import pandas as pd
from scipy.stats import beta

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

EARLY = {"Pre-Seed", "Seed", "SAFE"}
HORIZON_MONTHS = 24
DATA_END = pd.Timestamp("2026-03-01")
FIRST_YEAR = 2015          # older deals say little about how an angel picks today
MIN_DEALS = 4
MIN_DEALS_SECTOR = 3
WATCHLIST_SIZE = 25
PRIOR_STRENGTH = 10        # shrink each investor toward the overall rate as if 10 average deals
RECENT_FROM = pd.Timestamp("2024-01-01")


def load() -> pd.DataFrame:
    cols = ["id_1", "date", "company_key", "funding_type_funding_type",
            "is_extension_round", "investors_entity_entity_key", "investors_is_lead",
            "name_1", "type_1", "sub_type"]
    x = pd.read_csv(RAW / "investors_by_deals.csv", dtype=str, usecols=cols)
    x["date"] = pd.to_datetime(x["date"], errors="coerce")
    x = x[x["date"].notna() & (x["date"].dt.year > 1970) & x["company_key"].notna()]
    return x.rename(columns={"id_1": "deal_id", "funding_type_funding_type": "round_type",
                             "investors_entity_entity_key": "investor_id", "name_1": "investor"})


def deal_outcomes(x: pd.DataFrame) -> pd.DataFrame:
    """One row per early round: did the company raise again within the horizon?"""
    rounds = (x[x["is_extension_round"].fillna("0") != "1"]
              .drop_duplicates(["company_key", "date"])[["company_key", "date"]]
              .sort_values(["company_key", "date"]))
    early = x[x["round_type"].isin(EARLY)].drop_duplicates("deal_id")[
        ["deal_id", "company_key", "date", "round_type"]]
    m = early.merge(rounds, on="company_key", suffixes=("", "_next"))
    gap = (m["date_next"] - m["date"]).dt.days
    m["hit"] = (gap >= 90) & (m["date_next"] <= m["date"] + pd.DateOffset(months=HORIZON_MONTHS))
    progressed = m.groupby("deal_id")["hit"].any()
    early["progressed"] = early["deal_id"].map(progressed).fillna(False).astype(int)
    early["observed"] = early["date"] + pd.DateOffset(months=HORIZON_MONTHS) <= DATA_END
    return early


def score(j: pd.DataFrame, keys: list[str], base: float, min_deals: int,
          recent: pd.Series) -> pd.DataFrame:
    g = j.groupby(keys, dropna=False).agg(
        early_deals=("deal_id", "nunique"), progressed=("progressed", "sum"),
        led=("lead", "sum")).reset_index()
    g["deals_since_2024"] = g["investor_id"].map(recent).fillna(0).astype(int)
    g = g[g["early_deals"] >= min_deals].copy()
    a0, b0 = base * PRIOR_STRENGTH, (1 - base) * PRIOR_STRENGTH
    a, b = a0 + g["progressed"], b0 + g["early_deals"] - g["progressed"]
    g["raw_rate"] = g["progressed"] / g["early_deals"]
    g["shrunk_rate"] = a / (a + b)
    # Rank by a conservative estimate: the 10th percentile of the posterior.
    g["rate_p10"] = beta.ppf(0.10, a, b)
    g["lift_vs_base"] = g["shrunk_rate"] / base
    return g.sort_values("rate_p10", ascending=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sector", help="print the angel ranking for one sector")
    args = ap.parse_args()

    x = load()
    deals = deal_outcomes(x)
    scored = deals[deals["observed"] & (deals["date"].dt.year >= FIRST_YEAR)]
    base = scored["progressed"].mean()
    print(f"Early rounds {FIRST_YEAR}-{scored['date'].max():%Y-%m}: {len(scored)}, "
          f"{base:.1%} raised again within {HORIZON_MONTHS} months")

    inv = x[x["investor"].ne("Undisclosed Investor(s)")].drop_duplicates(["deal_id", "investor_id"])
    inv["lead"] = (inv["investors_is_lead"] == "1").astype(int)
    j = inv.merge(scored[["deal_id", "progressed"]], on="deal_id")

    sectors = pd.read_excel(RAW / "startup.xlsx", dtype=str, usecols=["id", "sector"])
    j["sector"] = j["company_key"].map(sectors.set_index("id")["sector"]).fillna("Unknown")
    recent = inv[inv["date"] >= RECENT_FROM].groupby("investor_id")["deal_id"].nunique()

    keys = ["investor_id", "investor", "sub_type"]
    g = score(j, keys, base, MIN_DEALS, recent)
    # Each sector is compared with its own base rate (cyber and biotech differ a lot).
    js = j[j["sector"] != "Unknown"]
    sector_base = js.groupby("sector")["progressed"].mean()
    by_sector = pd.concat(
        [score(grp, keys + ["sector"], sector_base[sec], MIN_DEALS_SECTOR, recent)
         for sec, grp in js.groupby("sector")], ignore_index=True)
    by_sector["sector_base_rate"] = by_sector["sector"].map(sector_base)

    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    g.drop(columns="investor_id").round(3).to_csv(out / "angel_map.csv", index=False)
    by_sector.drop(columns="investor_id").round(3).to_csv(out / "angel_map_by_sector.csv", index=False)
    # Few angels have 3+ deals inside one sector, so the watchlist ranks angels
    # overall and labels each with the sector they back most.
    main_sector = (js.groupby(["investor_id", "sector"])["deal_id"].nunique()
                   .reset_index().sort_values("deal_id", ascending=False)
                   .drop_duplicates("investor_id").set_index("investor_id")["sector"])
    watch = g[(g["sub_type"] == "Angel") & (g["deals_since_2024"] > 0)].head(WATCHLIST_SIZE).copy()
    watch["main_sector"] = watch["investor_id"].map(main_sector).fillna("Unknown")
    watch[["investor", "main_sector", "early_deals", "progressed", "shrunk_rate",
           "deals_since_2024"]].round(3).to_csv(out / "angel_watchlist.csv", index=False)
    g = g.drop(columns="investor_id")

    show = ["investor", "early_deals", "progressed", "raw_rate", "shrunk_rate", "rate_p10",
            "deals_since_2024"]
    angels = g[g["sub_type"] == "Angel"]
    print(f"\nInvestors with >= {MIN_DEALS} scored early deals: {len(g)} (angels: {len(angels)})")
    print("\nTop angels, active since 2024:")
    print(angels[angels["deals_since_2024"] > 0][show].head(15).round(2).to_string(index=False))
    print(f"\nWatchlist: {len(watch)} angels across {watch['main_sector'].nunique()} sectors "
          "-> outputs/angel_watchlist.csv")
    if args.sector:
        sub = by_sector[by_sector["sector"] == args.sector]
        if sub.empty:
            print(f"\nNo sector {args.sector!r}. Options: {sorted(sector_base.index)}")
        else:
            print(f"\n{args.sector} (base rate {sector_base[args.sector]:.1%}):")
            print(sub[show + ["sub_type"]].head(15).round(2).to_string(index=False))
    print("\nTop non-angel early investors:")
    print(g[g["sub_type"] != "Angel"][show + ["sub_type"]].head(10).round(2).to_string(index=False))


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    main()
