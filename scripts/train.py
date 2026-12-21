"""Train and evaluate the progression model, then score recent early-stage companies.

    PYTHONPATH=src python scripts/train.py

Writes:
    reports/metrics.json, reports/coefficients.csv   (aggregate; safe to publish)
    models/progression_glm.joblib                    (model only; no company rows)
    outputs/radar.csv                                (company-level; gitignored)
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import pandas as pd

from unicorn_radar.data import (CATEGORICAL_FEATURES, DATA_END, HORIZON_MONTHS,
                                NUMERIC_FEATURES, build_rounds_table, load_raw)
from unicorn_radar.model import (TARGET, coefficient_table, cross_validate, explain,
                                 make_pipeline, time_split)

ROOT = Path(__file__).resolve().parents[1]
for d in ("reports", "models", "outputs"):
    (ROOT / d).mkdir(exist_ok=True)


def fmt(m: dict) -> str:
    return f"{m['mean']:.3f} [{m['lo']:.3f}, {m['hi']:.3f}]"


def main() -> None:
    companies, deals = load_raw()
    table = build_rounds_table(companies, deals)
    train = table[table["observed_full_horizon"] == 1].reset_index(drop=True)
    print(f"Training cohort: {len(train)} companies, "
          f"{train[TARGET].mean():.1%} raised again or exited within {HORIZON_MONTHS} months")

    full = cross_validate(train)
    baseline = cross_validate(train, numeric=[], categorical=["round_type"])
    temporal = time_split(train)
    coefs = coefficient_table(train)

    print(f"AUC  full model : {fmt(full['auc'])}")
    print(f"AUC  round type : {fmt(baseline['auc'])}  (baseline)")
    print(f"Precision@top20%: {fmt(full['precision_top20'])}  vs base rate {train[TARGET].mean():.3f}")
    print(f"Time split (train <2023-07, test after): AUC {temporal['auc']:.3f}, "
          f"n_train={temporal['n_train']}, n_test={temporal['n_test']}")
    print("\nCoefficients (statsmodels Logit):")
    print(coefs.round(3).to_string())

    pipe = make_pipeline().fit(train[NUMERIC_FEATURES + CATEGORICAL_FEATURES], train[TARGET])
    joblib.dump(pipe, ROOT / "models" / "progression_glm.joblib")

    # Radar: raised an early round recently, has not raised again yet.
    radar = table[(table["observed_full_horizon"] == 0) & (table[TARGET] == 0)].copy()
    X = radar[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    radar["score"] = pipe.predict_proba(X)[:, 1]
    radar["percentile"] = radar["score"].rank(pct=True).round(3)
    radar["why"] = [
        "; ".join(f"{n} ({c:+.2f})" for n, c in explain(pipe, X.iloc[[i]]))
        for i in range(len(X))
    ]
    cols = ["name", "homepage", "finder_url", "date", "round_type", "amount", "sector",
            "business_model", "founded_year", "silent", "accelerator_before", "grant_before",
            "score", "percentile", "why"]
    radar = radar.sort_values("score", ascending=False)
    # Finder sometimes holds the same company twice under different ids.
    radar = radar.drop_duplicates("name")
    radar[cols].to_csv(ROOT / "outputs" / "radar.csv", index=False)
    print(f"\nRadar: scored {len(radar)} companies -> outputs/radar.csv")

    coefs.to_csv(ROOT / "reports" / "coefficients.csv")
    metrics = {
        "question": f"Raised Pre-Seed/Seed/SAFE: raises again or exits within {HORIZON_MONTHS} months?",
        "data_end": str(DATA_END.date()),
        "n_train": len(train), "base_rate": float(train[TARGET].mean()),
        "cv_full": full, "cv_baseline_round_type": baseline, "time_split": temporal,
        "n_radar": len(radar),
    }
    (ROOT / "reports" / "metrics.json").write_text(json.dumps(metrics, indent=2, default=float))


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    main()
