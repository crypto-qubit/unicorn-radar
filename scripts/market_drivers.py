"""Round- and investor-level drivers of a follow-on round, for the market brief.

Same sample and outcome as train_history.py (first Pre-Seed/Seed/SAFE round from
2015, next round within 24 months), plus who was in the round. This is a market
view, not a sourcing model: investor features are fine here.

    PYTHONPATH=src .venv/bin/python scripts/market_drivers.py
Writes reports/coefficients_market.csv and reports/followon_by_year.csv
(aggregates only).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import train_history as th  # noqa: E402


def main() -> None:
    idx = th.build()
    x = pd.read_csv(th.RAW / "investors_by_deals.csv", dtype=str, low_memory=False,
                    usecols=["company_key", "date", "investors_entity_entity_key",
                             "investors_is_lead", "sub_type", "type_1", "country"])
    x["date"] = pd.to_datetime(x["date"], errors="coerce")
    r = idx[["company_key", "date"]].merge(x, on=["company_key", "date"], how="left")
    g = r.groupby("company_key")
    any_ = lambda col, vals: g[col].apply(lambda s: s.isin(vals).any())  # noqa: E731
    f = pd.DataFrame({
        "vc": any_("sub_type", ["VC and Private Equity"]),
        "cvc": any_("sub_type", ["Corporate VC"]),
        "angel": any_("sub_type", ["Angel", "Angel Group"]),
        "incubator": any_("sub_type", ["Incubator"]),
        "accelerator_investor": any_("type_1", ["Accelerator", "Corporate Accelerator"]),
        "us_investor": any_("country", ["United States"]),
        "named_lead": any_("investors_is_lead", ["1"]),
        "investors_3plus": g["investors_entity_entity_key"].nunique() >= 3,
    }).astype(float)
    d = idx.join(f, on="company_key")
    d["round_1m_plus"] = (d["amount"] >= 1_000_000).astype(float)
    num = list(f.columns) + ["round_1m_plus", "amount_missing"]
    X = pd.concat([d[num].fillna(0),
                   pd.get_dummies(d["round_type"], prefix="round_type", drop_first=True, dtype=float),
                   pd.get_dummies(d["round_year"], prefix="round_year", drop_first=True, dtype=float)], axis=1)
    m = sm.Logit(d["progressed"].astype(float), sm.add_constant(X)).fit(disp=0)
    ci = m.conf_int()
    out = pd.DataFrame({"coef": m.params, "odds_ratio": np.exp(m.params),
                        "or_lo": np.exp(ci[0]), "or_hi": np.exp(ci[1]), "p_value": m.pvalues})
    out.to_csv(ROOT / "reports" / "coefficients_market.csv")
    # Raw follow-on rate by year of the first round. 2024 is left out: only
    # Q1 rounds have a full 24 months of follow-up.
    yr = d[d["round_year"] < "2024"].groupby("round_year")["progressed"].agg(n="size", rate="mean")
    yr.round(4).to_csv(ROOT / "reports" / "followon_by_year.csv")
    print(f"n={len(d)}, progressed {d['progressed'].mean():.1%}")
    print(out.loc[num].sort_values("p_value").round(4))


if __name__ == "__main__":
    main()
