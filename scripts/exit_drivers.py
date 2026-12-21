"""Exit prediction (the thesis question), rebuilt without leakage.

Unit: Israeli tech companies in Finder founded 2005-2014, so each has had 10+
years to exit. Outcome: had an exit (M&A, IPO, SPAC or reverse merger).
Features are only what was known early: sector, business model, and the funding
the company raised in its first 3 years after founding. Companies that exited
within those 3 years are left out. The thesis model used current status, news
count, headcount and total raised, which are measured after the exit.

The company table lists companies still on record; many that closed are gone, so
the exit rate is an upper bound. The comparisons between groups are the point.

    PYTHONPATH=src .venv/bin/python scripts/exit_drivers.py
Writes reports/coefficients_exit.csv, reports/exit_by_signal.csv,
reports/exit_by_sector.csv, reports/metrics_exit.json and site/data/exit.json
(aggregates only).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
FIRST, LAST, WINDOW_Y = 2005, 2014, 3

SIGNALS = ["raised_early", "round_1m", "raised_5m", "reached_a", "us_investor", "vc",
           "cvc", "accelerator", "angel", "named_lead", "investors_3plus", "b2b", "b2c"]


def build() -> pd.DataFrame:
    s = pd.read_excel(RAW / "startup.xlsx", dtype=str)
    s = s.drop_duplicates("id").set_index("id")
    s["fy"] = pd.to_datetime(s["founded"], errors="coerce").dt.year
    s = s[s["fy"].between(FIRST, LAST)].copy()
    s["exit_date"] = pd.to_datetime(s["exit_date"], errors="coerce")
    s["exit"] = (s["had_exit"] == "1").astype(float)
    early_exit = (s["exit"] == 1) & ((s["exit_date"].dt.year - s["fy"]) <= WINDOW_Y)
    s = s[~early_exit]

    x = pd.read_csv(RAW / "investors_by_deals.csv", dtype=str, low_memory=False,
                    usecols=["id_1", "date", "company_key", "funding_type_funding_type", "amount_amount",
                             "is_extension_round", "investors_entity_entity_key", "investors_is_lead",
                             "sub_type", "type_1", "country"])
    x["date"] = pd.to_datetime(x["date"], errors="coerce")
    x = x[x["company_key"].isin(s.index) & x["date"].notna()]
    x = x[x["date"].dt.year <= x["company_key"].map(s["fy"]) + WINDOW_Y]
    rounds = x.drop_duplicates("id_1").assign(amount=lambda r: pd.to_numeric(r["amount_amount"], errors="coerce"))
    g, gr = x.groupby("company_key"), rounds.groupby("company_key")
    has = lambda col, vals: g[col].apply(lambda v: v.isin(vals).any())  # noqa: E731
    f = pd.DataFrame({
        "raised_early": gr.size() > 0,
        "round_1m": gr["amount"].max() >= 1_000_000,
        "raised_5m": gr["amount"].sum() >= 5_000_000,
        "reached_a": gr["funding_type_funding_type"].apply(
            lambda v: v.isin(["A Round", "B Round", "C Round"]).any()),
        "us_investor": has("country", ["United States"]),
        "vc": has("sub_type", ["VC and Private Equity"]),
        "cvc": has("sub_type", ["Corporate VC"]),
        "accelerator": has("type_1", ["Accelerator", "Corporate Accelerator"]),
        "angel": has("sub_type", ["Angel", "Angel Group"]),
        "named_lead": has("investors_is_lead", ["1"]),
        "investors_3plus": g["investors_entity_entity_key"].nunique() >= 3,
    })
    d = s.join(f)
    bm = d["business_model"].fillna("")
    d["b2b"], d["b2c"] = bm.str.contains("b2b"), bm.str.contains("b2c")
    d[SIGNALS] = d[SIGNALS].fillna(False).astype(float)
    sec = d["Primary_Sector_Name"].fillna("Unknown")
    keep = sec.value_counts()
    d["sector"] = sec.where(sec.map(keep) >= 40, "Other")
    d["cohort"] = d["fy"].astype(int).astype(str)
    return d


def main() -> None:
    d = build()
    X = pd.concat([d[SIGNALS],
                   pd.get_dummies(d["sector"], prefix="s", dtype=float).drop(columns="s_Business Software"),
                   pd.get_dummies(d["cohort"], prefix="y", drop_first=True, dtype=float)], axis=1)
    m = sm.Logit(d["exit"], sm.add_constant(X)).fit(disp=0)
    ci = m.conf_int()
    out = pd.DataFrame({"odds_ratio": np.exp(m.params), "or_lo": np.exp(ci[0]),
                        "or_hi": np.exp(ci[1]), "p_value": m.pvalues}).drop("const")
    cv = StratifiedKFold(5, shuffle=True, random_state=0)
    p = cross_val_predict(LogisticRegression(max_iter=3000, ), X, d["exit"], cv=cv, method="predict_proba")[:, 1]
    top = d["exit"][p >= np.quantile(p, 0.8)].mean()
    rate = pd.DataFrame({k: {"with": d.loc[d[k] == 1, "exit"].mean(), "without": d.loc[d[k] == 0, "exit"].mean(),
                             "n_with": int(d[k].sum())} for k in SIGNALS}).T
    sector = d.groupby("sector")["exit"].agg(n="size", rate="mean").sort_values("rate")
    (ROOT / "reports").mkdir(exist_ok=True)
    out.to_csv(ROOT / "reports" / "coefficients_exit.csv")
    rate.round(4).to_csv(ROOT / "reports" / "exit_by_signal.csv")
    sector.round(4).to_csv(ROOT / "reports" / "exit_by_sector.csv")
    met = {"n": len(d), "exits": int(d["exit"].sum()), "exit_rate": d["exit"].mean(),
           "cv_auc": roc_auc_score(d["exit"], p), "top20_exit_rate": top,
           "founded": [FIRST, LAST], "window_years": WINDOW_Y}
    (ROOT / "reports" / "metrics_exit.json").write_text(json.dumps(met, indent=2, default=float))
    print(json.dumps(met, default=float))
    from scipy.stats import fisher_exact
    show = {"raised_5m": "Raised $5M or more", "reached_a": "Reached a Series A",
            "us_investor": "A US investor on the cap table", "investors_3plus": "3 or more investors",
            "round_1m": "A round of $1M or more"}
    sig = []
    for k, label in show.items():
        a, b = d.loc[d[k] == 1, "exit"], d.loc[d[k] == 0, "exit"]
        _, pv = fisher_exact([[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]])
        sig.append({"key": k, "label": label, "with": a.mean(), "without": b.mean(), "n_with": len(a), "p": pv})
    sig.sort(key=lambda r: -r["with"] / r["without"])
    sectors = [{"sector": k, "n": int(v["n"]), "rate": v["rate"]} for k, v in sector.iterrows()
               if k not in ("Unknown", "Other")]
    web = {**met, "signals": sig, "sectors": sorted(sectors, key=lambda r: -r["rate"])}
    (ROOT / "site" / "data" / "exit.json").write_text(json.dumps(web, indent=1, default=float))
    print(out.sort_values("p_value").round(4).head(20))
    print(rate.round(3)); print(sector.round(3))


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    main()
