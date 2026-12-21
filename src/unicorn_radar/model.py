"""Logistic-regression (GLM, binomial/logit) model for early-stage progression.

Same model family as the original research; evaluated the way a classifier
should be: AUC, precision in the top of the ranking, and Brier score, all on
data the model did not see.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .data import CATEGORICAL_FEATURES, NUMERIC_FEATURES

SEED = 42
TARGET = "progressed"


def make_pipeline(numeric=NUMERIC_FEATURES, categorical=CATEGORICAL_FEATURES) -> Pipeline:
    pre = ColumnTransformer([
        ("num", StandardScaler(), list(numeric)),
        ("cat", OneHotEncoder(handle_unknown="ignore", drop="first"), list(categorical)),
    ])
    # Mild L2 regularisation: ~480 rows, so plain MLE would overfit rare categories.
    clf = LogisticRegression(C=0.5, max_iter=1000)
    return Pipeline([("pre", pre), ("clf", clf)])


def precision_at_top(y_true, y_score, frac=0.2) -> float:
    k = max(1, int(round(len(y_score) * frac)))
    top = np.argsort(-np.asarray(y_score))[:k]
    return float(np.asarray(y_true)[top].mean())


def _metrics(y, p) -> dict:
    return {"auc": roc_auc_score(y, p), "brier": brier_score_loss(y, p),
            "precision_top20": precision_at_top(y, p, 0.2), "base_rate": float(np.mean(y))}


def cross_validate(df: pd.DataFrame, numeric=NUMERIC_FEATURES,
                   categorical=CATEGORICAL_FEATURES, repeats=20) -> dict:
    """Repeated stratified 5-fold CV; returns mean and 95% interval per metric."""
    X, y = df[list(numeric) + list(categorical)], df[TARGET].values
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=repeats, random_state=SEED)
    rows = []
    for tr, te in cv.split(X, y):
        pipe = make_pipeline(numeric, categorical).fit(X.iloc[tr], y[tr])
        rows.append(_metrics(y[te], pipe.predict_proba(X.iloc[te])[:, 1]))
    res = pd.DataFrame(rows)
    return {m: {"mean": res[m].mean(), "lo": res[m].quantile(0.025), "hi": res[m].quantile(0.975)}
            for m in res.columns}


def time_split(df: pd.DataFrame, cutoff="2023-07-01", numeric=NUMERIC_FEATURES,
               categorical=CATEGORICAL_FEATURES) -> dict:
    """Train on rounds before `cutoff`, test on rounds after: closest to real use."""
    X = df[list(numeric) + list(categorical)]
    before = (df["date"] < cutoff).values
    pipe = make_pipeline(numeric, categorical).fit(X[before], df[TARGET][before])
    p = pipe.predict_proba(X[~before])[:, 1]
    out = _metrics(df[TARGET][~before].values, p)
    out.update({"n_train": int(before.sum()), "n_test": int((~before).sum())})
    return out


def coefficient_table(df: pd.DataFrame, numeric=NUMERIC_FEATURES,
                      categorical=CATEGORICAL_FEATURES) -> pd.DataFrame:
    """Unregularised statsmodels Logit for interpretable coefficients and p-values."""
    X = pd.get_dummies(df[list(numeric) + list(categorical)],
                       columns=list(categorical), drop_first=True, dtype=float)
    X = X.loc[:, X.std() > 0]
    X = sm.add_constant(X)
    fit = sm.Logit(df[TARGET].astype(float), X).fit(disp=0, maxiter=200)
    ci = fit.conf_int()
    return pd.DataFrame({
        "coef": fit.params, "odds_ratio": np.exp(fit.params),
        "or_lo": np.exp(ci[0]), "or_hi": np.exp(ci[1]), "p_value": fit.pvalues,
    }).sort_values("p_value")


def explain(pipe: Pipeline, row: pd.DataFrame, top=3) -> list[tuple[str, float]]:
    """Largest per-feature contributions (log-odds) for one company."""
    pre, clf = pipe.named_steps["pre"], pipe.named_steps["clf"]
    z = pre.transform(row)
    z = z.toarray() if hasattr(z, "toarray") else z
    contrib = z[0] * clf.coef_[0]
    names = pre.get_feature_names_out()
    order = np.argsort(-np.abs(contrib))[:top]
    return [(names[i].split("__", 1)[1], float(contrib[i])) for i in order if contrib[i] != 0]
