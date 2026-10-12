"""Extra model families for the 2026-10-11 model bake-off
(notebooks/model_bakeoff.py). Same signature as the fitters in
canopy.models.train: fit(X, y, groups) -> (fitted model, settings dict, []).

Every setting here was fixed before the bake-off was run: library defaults
or the project's existing choices (class balancing, the logistic C), never
tuned on the test seasons.
"""

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from canopy.models.train import FIXED_XGB, RANDOM_SEED, BaggedModel

FIXED_LOGREG_C = 0.1          # same as the harness's logreg_fixed
ENET_L1_RATIO = 0.5
RF_TREES = 500
RF_MIN_LEAF = 10

# Expected direction of each feature's effect on the risk of a bad season,
# from agronomy and credit sense, written down before any bake-off result:
# +1 = more of it can only raise risk, -1 = can only lower risk, 0 = no
# constraint (could go either way).
MONOTONE_DIRECTION = {
    "cycles_per_year": -1,               # more regular harvests, lower risk
    "season_length_mean_days": 0,        # long or short can both mean trouble
    "season_length_std_days": +1,        # erratic season length
    "peak_amplitude_mean_db": -1,        # stronger crops
    "peak_amplitude_std_db": +1,         # good-year / bad-year swings
    "growth_rate_mean_db_per_day": -1,   # faster establishment
    "consistency_score": -1,             # more regular overall
    "flood_anomaly_count": +1,           # unexpected floods
    "calendar_synchrony_days": +1,       # planting off the irrigation schedule
    "prior_missed": +1,                  # missed seasons before (past delinquency)
}


def _balanced_weights(y):
    y = np.asarray(y)
    pos = max(int(y.sum()), 1)
    neg = max(len(y) - pos, 1)
    return np.where(y == 1, len(y) / (2 * pos), len(y) / (2 * neg))


def fit_enet_logreg(X, y, groups=None):
    """Logistic regression with an elastic-net penalty: shrinks weak
    features towards zero (built-in variable selection)."""
    m = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                  ("clf", LogisticRegression(l1_ratio=ENET_L1_RATIO, solver="saga", C=FIXED_LOGREG_C,
                                             class_weight="balanced", max_iter=5000, random_state=RANDOM_SEED))])
    m.fit(X, y)
    return m, {"C": FIXED_LOGREG_C, "l1_ratio": ENET_L1_RATIO}, []


def fit_random_forest(X, y, groups=None):
    m = Pipeline([("impute", SimpleImputer(strategy="median")),
                  ("clf", RandomForestClassifier(n_estimators=RF_TREES, min_samples_leaf=RF_MIN_LEAF,
                                                 max_features="sqrt", class_weight="balanced_subsample",
                                                 random_state=RANDOM_SEED, n_jobs=1))])
    m.fit(X, y)
    return m, {"n_estimators": RF_TREES, "min_samples_leaf": RF_MIN_LEAF}, []


def fit_ebm(X, y, groups=None):
    """Explainable Boosting Machine (InterpretML): boosted, but additive --
    one learned curve per feature, no interactions -- so every feature's
    effect can be drawn and read like a scorecard."""
    from interpret.glassbox import ExplainableBoostingClassifier

    m = ExplainableBoostingClassifier(interactions=0, random_state=RANDOM_SEED, n_jobs=1)
    m.fit(X, y, sample_weight=_balanced_weights(y))
    return m, {"interactions": 0}, []


def make_monotone_bagged_xgb(feature_names):
    """Production's bagged XGBoost, with each feature forced to push risk in
    its expected direction (MONOTONE_DIRECTION)."""
    constraints = "(" + ",".join(str(MONOTONE_DIRECTION.get(f, 0)) for f in feature_names) + ")"

    def fit(X, y, groups=None):
        from xgboost import XGBClassifier

        rng = np.random.default_rng(RANDOM_SEED)
        groups_ = np.asarray(groups) if groups is not None else np.arange(len(y))
        fields = np.unique(groups_)
        idx_by_field = {f: np.where(groups_ == f)[0] for f in fields}
        models = []
        for _ in range(25):
            pick = rng.choice(fields, size=len(fields), replace=True)
            idx = np.concatenate([idx_by_field[f] for f in pick])
            yy = y[idx]
            spw = (yy == 0).sum() / max((yy == 1).sum(), 1)
            m = XGBClassifier(**FIXED_XGB, scale_pos_weight=spw, monotone_constraints=constraints,
                              random_state=RANDOM_SEED, n_jobs=1)
            m.fit(X[idx], yy)
            models.append(m)
        return BaggedModel(models), {"monotone": constraints, "bags": 25}, []

    return fit
