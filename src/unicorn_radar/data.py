"""Load the Finder export and build the early-stage "progression" dataset.

Question the model answers:
    A company raised a Pre-Seed / Seed / SAFE round. Will it raise another
    round (or exit) within HORIZON_MONTHS?

Every feature is computed only from information available on the date of that
early round, so the model can be applied to companies that raised recently.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"

EARLY_ROUND_TYPES = {"Pre-Seed", "Seed", "SAFE"}
HORIZON_MONTHS = 24
# Funding rounds in the export start here; the export was pulled at DATA_END.
DATA_START = pd.Timestamp("2023-01-01")
DATA_END = pd.Timestamp("2026-03-01")
MIN_GAP_DAYS = 90  # a "next round" must come at least this long after the first

TOP_SECTORS = 10


def load_raw(raw_dir: Path = RAW_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    companies = pd.read_excel(raw_dir / "startup.xlsx", dtype=str)
    deals = pd.read_csv(raw_dir / "deals.csv", dtype=str, low_memory=False)
    deals["date"] = pd.to_datetime(deals["date"], errors="coerce")
    return companies, deals


def _clean_companies(companies: pd.DataFrame) -> pd.DataFrame:
    c = companies[["id", "name", "homepage", "finder_url", "sector", "founded",
                   "business_model", "had_exit", "exit_date"]].copy()
    founded = pd.to_datetime(c["founded"], errors="coerce")
    # 1970-01-01 is the export's placeholder for "unknown".
    c["founded_year"] = founded.dt.year.where(founded.dt.year > 1970)
    c["exit_date"] = pd.to_datetime(c["exit_date"], errors="coerce")
    bm = c["business_model"].fillna("").str.lower()
    for tag in ("b2b", "b2c", "b2g"):
        c[tag] = bm.str.contains(tag).astype(int)
    top = c["sector"].value_counts().head(TOP_SECTORS).index
    c["sector_grp"] = c["sector"].where(c["sector"].isin(top), "Other").fillna("Other")
    return c.set_index("id")


def _funding_rounds(deals: pd.DataFrame) -> pd.DataFrame:
    fr = deals[(deals["event_type"] == "FundingRoundEvent")
               & deals["company_key"].notna() & deals["date"].notna()].copy()
    fr = fr[fr["is_extension_round"].fillna("0") != "1"]
    fr["round_type"] = fr["funding_type_funding_type"].fillna("Unknown")
    fr["amount"] = pd.to_numeric(fr["amount_amount"], errors="coerce")
    fr["silent"] = (fr["is_silent_round"] == "1").astype(int)
    fr = fr.sort_values(["company_key", "date"])
    # Same company, same date = the same round recorded twice.
    return fr.drop_duplicates(["company_key", "date"])


def _events_before(deals: pd.DataFrame, event_type: str,
                   index: pd.DataFrame) -> pd.Series:
    """1 if the company had `event_type` on or before its index-round date."""
    ev = deals[deals["event_type"] == event_type][["company_key", "date"]]
    first = ev.groupby("company_key")["date"].min()
    return (first.reindex(index["company_key"]).values <= index["date"].values).astype(int)


def build_rounds_table(companies: pd.DataFrame, deals: pd.DataFrame) -> pd.DataFrame:
    """One row per company: its first early round in the data, with features."""
    comp = _clean_companies(companies)
    fr = _funding_rounds(deals)
    fr = fr[fr["company_key"].isin(comp.index)]

    early = fr[fr["round_type"].isin(EARLY_ROUND_TYPES)]
    idx = early.groupby("company_key").head(1).reset_index(drop=True)
    idx = idx[["company_key", "date", "round_type", "amount", "silent"]]

    # --- target: another round (or an exit) within the horizon ---
    horizon_end = idx["date"] + pd.DateOffset(months=HORIZON_MONTHS)
    later = fr.merge(idx[["company_key", "date"]], on="company_key", suffixes=("", "_idx"))
    later = later[(later["date"] - later["date_idx"]).dt.days >= MIN_GAP_DAYS]
    next_round = later.groupby("company_key")["date"].min()
    idx["next_round_date"] = next_round.reindex(idx["company_key"]).values

    exit_date = comp["exit_date"].reindex(idx["company_key"]).values
    progressed_round = idx["next_round_date"].notna() & (idx["next_round_date"] <= horizon_end)
    progressed_exit = pd.notna(exit_date) & (exit_date > idx["date"].values) & (exit_date <= horizon_end.values)
    idx["progressed"] = (progressed_round | progressed_exit).astype(int)
    idx["observed_full_horizon"] = (horizon_end <= DATA_END).astype(int)

    # --- features known on the index date ---
    idx = idx.join(comp, on="company_key")
    idx["company_age"] = (idx["date"].dt.year - idx["founded_year"]).clip(lower=0, upper=15)
    idx["age_missing"] = idx["company_age"].isna().astype(int)
    idx["company_age"] = idx["company_age"].fillna(idx["company_age"].median())
    idx["amount_missing"] = idx["amount"].isna().astype(int)
    idx["log_amount"] = np.log1p(idx["amount"].fillna(0))
    idx["accelerator_before"] = _events_before(deals, "GraduationEvent", idx)
    idx["grant_before"] = _events_before(deals, "GrantEvent", idx)
    idx["round_year"] = idx["date"].dt.year
    return idx


# "silent" (unannounced round) is kept in the table but not in the model: only 6
# training companies have it, so its coefficient is noise (odds-ratio CI 0.95-104).
NUMERIC_FEATURES = ["log_amount", "amount_missing", "company_age", "age_missing",
                    "b2b", "b2c", "b2g", "accelerator_before", "grant_before"]
CATEGORICAL_FEATURES = ["round_type", "sector_grp"]
