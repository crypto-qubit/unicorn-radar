"""Progression model on the full round history (2015 onward) from `investors by deals`.

Question: a company raised a Pre-Seed / Seed / SAFE round. Does it raise again
within 24 months?

No investor-based features: who invested is someone else's pick, and the goal is
to find companies before anyone picks them.

Two models, because the company table only holds companies that are still active:
  A. All companies, round-only features (type, amount, year). No survivorship bias.
  B. Companies in the company table only, plus sector / business model / age.
     Richer features, but survivors only: progression rates are biased upward.
     (Using "sector unknown" for closed companies would leak the outcome.)

    PYTHONPATH=src python scripts/train_history.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from unicorn_radar.data import _clean_companies
from unicorn_radar.model import coefficient_table, cross_validate, time_split

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
EARLY = {"Pre-Seed", "Seed", "SAFE"}
HORIZON = 24
DATA_END = pd.Timestamp("2026-03-01")
FIRST_YEAR = 2015


def build() -> pd.DataFrame:
    x = pd.read_csv(RAW / "investors_by_deals.csv", dtype=str, low_memory=False,
                    usecols=["id_1", "date", "company_key", "funding_type_funding_type",
                             "is_extension_round", "amount_amount"])
    x["date"] = pd.to_datetime(x["date"], errors="coerce")
    x = x[x["date"].notna() & (x["date"].dt.year > 1970) & x["company_key"].notna()]
    rounds = (x[x["is_extension_round"].fillna("0") != "1"]
              .drop_duplicates("id_1").sort_values(["company_key", "date"]))
    rounds["round_type"] = rounds["funding_type_funding_type"].fillna("Unknown")
    rounds["amount"] = pd.to_numeric(rounds["amount_amount"], errors="coerce")

    # Index = each company's first early round from FIRST_YEAR on.
    early = rounds[rounds["round_type"].isin(EARLY) & (rounds["date"].dt.year >= FIRST_YEAR)]
    idx = early.groupby("company_key").head(1)[["company_key", "date", "round_type", "amount"]].copy()

    dates = rounds[["company_key", "date"]].drop_duplicates()
    m = idx[["company_key", "date"]].merge(dates, on="company_key", suffixes=("", "_n"))
    gap = (m["date_n"] - m["date"]).dt.days
    m["hit"] = (gap >= 90) & (m["date_n"] <= m["date"] + pd.DateOffset(months=HORIZON))
    idx["progressed"] = idx["company_key"].map(m.groupby("company_key")["hit"].any()).astype(int)
    idx = idx[idx["date"] + pd.DateOffset(months=HORIZON) <= DATA_END]

    idx["amount_missing"] = idx["amount"].isna().astype(int)
    idx["log_amount"] = np.log1p(idx["amount"].fillna(0))
    idx["round_year"] = idx["date"].dt.year.astype(str)  # market cycle, as a category

    comp = _clean_companies(pd.read_excel(RAW / "startup.xlsx", dtype=str))
    idx["in_company_table"] = idx["company_key"].isin(comp.index).astype(int)
    idx = idx.join(comp[["founded_year", "b2b", "b2c", "b2g", "sector_grp"]], on="company_key")
    age = idx["date"].dt.year - idx["founded_year"]
    idx["age_missing"] = age.isna().astype(int)
    idx["company_age"] = age.clip(0, 15).fillna(age.median())
    return idx.reset_index(drop=True)


def report(name, df, num, cat) -> dict:
    full = cross_validate(df, numeric=num, categorical=cat, repeats=10)
    base = cross_validate(df, numeric=[], categorical=["round_type"], repeats=10)
    print(f"\n== {name}: n={len(df)}, progressed {df['progressed'].mean():.1%}")
    for k, v in (("model", full), ("round type only", base)):
        a = v["auc"]
        print(f"  AUC {k:16s} {a['mean']:.3f} [{a['lo']:.3f}, {a['hi']:.3f}]")
    p = full["precision_top20"]
    print(f"  precision@top20%  {p['mean']:.3f} vs base {df['progressed'].mean():.3f}")
    return {"n": len(df), "base_rate": float(df["progressed"].mean()), "cv": full, "cv_baseline": base}


def main() -> None:
    df = build()
    print(f"Early rounds {FIRST_YEAR}-2024-03 with 24 months of follow-up: {len(df)}; "
          f"{df['in_company_table'].mean():.0%} of companies still in the company table")
    print(df.groupby("in_company_table")["progressed"].mean().rename("progress rate").round(3).to_string())

    num_a, cat_a = ["log_amount", "amount_missing"], ["round_type", "round_year"]
    res_a = report("A: all companies, round features", df, num_a, cat_a)

    surv = df[df["in_company_table"] == 1].reset_index(drop=True)
    num_b = num_a + ["company_age", "age_missing", "b2b", "b2c", "b2g"]
    cat_b = cat_a + ["sector_grp"]
    res_b = report("B: surviving companies, + company features", surv, num_b, cat_b)

    # round_year is left out here: test years never appear in training.
    ts = time_split(surv, "2021-01-01", num_b, ["round_type", "sector_grp"])
    print(f"  time split (train <2021, test 2021-24): AUC {ts['auc']:.3f} "
          f"(n_train={ts['n_train']}, n_test={ts['n_test']})")
    coefs = coefficient_table(surv, num_b, cat_b)
    print("\nModel B coefficients, p < 0.05:")
    print(coefs[coefs["p_value"] < 0.05][["odds_ratio", "or_lo", "or_hi", "p_value"]].round(3).to_string())

    (ROOT / "reports").mkdir(exist_ok=True)
    coefs.to_csv(ROOT / "reports" / "coefficients_history.csv")
    (ROOT / "reports" / "metrics_history.json").write_text(json.dumps(
        {"model_a": res_a, "model_b": res_b, "model_b_time_split": ts}, indent=2, default=float))


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    main()
