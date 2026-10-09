"""Layer 2 model fitting: LogReg, XGBoost, MLP, each hyperparameter-tuned
via grouped-by-plot CV within training data ONLY. Nothing in this module
ever looks at the temporal test set — that happens exactly once, in
notebooks/run_layer7.py, after everything here is finalized.
"""

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, LeaveOneGroupOut
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import average_precision_score, roc_auc_score
from xgboost import XGBClassifier

RANDOM_SEED = 42
N_CV_FOLDS = 5
MIN_SPATIAL_BLOCK_TEST_SIZE = 5
MIN_SPATIAL_BLOCK_POSITIVES = 2


def _grouped_cv_score(build_fn, X, y, groups, n_splits=N_CV_FOLDS):
    """Mean PR-AUC across GroupKFold folds for one candidate model-builder.
    build_fn() -> a fresh unfitted estimator/pipeline each call."""
    gkf = GroupKFold(n_splits=n_splits)
    scores = []
    for train_idx, val_idx in gkf.split(X, y, groups):
        model = build_fn()
        model.fit(X[train_idx], y[train_idx])
        prob = model.predict_proba(X[val_idx])[:, 1]
        scores.append(average_precision_score(y[val_idx], prob))
    return float(np.mean(scores)), float(np.std(scores))


def select_logreg(X, y, groups, C_grid=(0.01, 0.1, 1.0, 10.0)):
    results = []
    for C in C_grid:
        build = lambda C=C: Pipeline([
            ("scale", StandardScaler()),
            ("clf", LogisticRegression(C=C, class_weight="balanced", max_iter=2000, random_state=RANDOM_SEED)),
        ])
        mean_pr, std_pr = _grouped_cv_score(build, X, y, groups)
        results.append({"C": C, "cv_pr_auc_mean": mean_pr, "cv_pr_auc_std": std_pr})
    best = max(results, key=lambda r: r["cv_pr_auc_mean"])
    final = Pipeline([
        ("scale", StandardScaler()),
        ("clf", LogisticRegression(C=best["C"], class_weight="balanced", max_iter=2000, random_state=RANDOM_SEED)),
    ])
    final.fit(X, y)
    return final, best, results


def select_mlp(X, y, groups, hidden_grid=((16,), (32, 16)), alpha_grid=(1e-3, 1e-2)):
    results = []
    for hidden in hidden_grid:
        for alpha in alpha_grid:
            build = lambda hidden=hidden, alpha=alpha: Pipeline([
                ("scale", StandardScaler()),
                ("clf", MLPClassifier(
                    hidden_layer_sizes=hidden, alpha=alpha, early_stopping=True,
                    validation_fraction=0.15, max_iter=2000, random_state=RANDOM_SEED,
                )),
            ])
            mean_pr, std_pr = _grouped_cv_score(build, X, y, groups)
            results.append({"hidden": hidden, "alpha": alpha, "cv_pr_auc_mean": mean_pr, "cv_pr_auc_std": std_pr})
    best = max(results, key=lambda r: r["cv_pr_auc_mean"])
    final = Pipeline([
        ("scale", StandardScaler()),
        ("clf", MLPClassifier(
            hidden_layer_sizes=best["hidden"], alpha=best["alpha"], early_stopping=True,
            validation_fraction=0.15, max_iter=2000, random_state=RANDOM_SEED,
        )),
    ])
    final.fit(X, y)
    return final, best, results


# Fixed XGBoost settings for the headline / served / mobile-study models
# (2026-10-04): the modal grouped-CV choice across 20 jittered robustness runs
# on TRAINING windows only. Re-selecting every run added variance without
# adding accuracy (see docs/execution-notes.md, "Model comparison").
FIXED_XGB = {"max_depth": 3, "learning_rate": 0.1, "n_estimators": 18}


def fit_fixed_xgb(X, y, groups=None):
    """XGBoost with FIXED_XGB; same signature/returns as select_xgb (the
    'best' dict uses select_xgb's keys so downstream readers are unchanged)."""
    scale_pos_weight = (y == 0).sum() / max((y == 1).sum(), 1)
    model = XGBClassifier(**FIXED_XGB, scale_pos_weight=scale_pos_weight, random_state=RANDOM_SEED, n_jobs=-1)
    model.fit(X, y)
    best = {"max_depth": FIXED_XGB["max_depth"], "learning_rate": FIXED_XGB["learning_rate"],
            "mean_best_iteration": float(FIXED_XGB["n_estimators"]), "fixed": True}
    return model, best, []


N_BAGS = 25


class BaggedModel:
    """Average of several fitted models, taken on the log-odds scale, with
    predict_proba like a single model. Log-odds averaging keeps SHAP exactly
    additive: the mean of the members' SHAP values sums to logit(p) minus the
    mean base value, which the dashboard's reason chart relies on."""

    def __init__(self, models):
        self.models = models

    def predict_proba(self, X):
        margin = np.mean([m.predict(X, output_margin=True) for m in self.models], axis=0)
        p = 1.0 / (1.0 + np.exp(-margin))
        return np.column_stack([1.0 - p, p])


def fit_bagged_xgb(X, y, groups=None, n_bags: int = N_BAGS):
    """FIXED_XGB fitted on N_BAGS resamples of the training FIELDS (all of a
    field's seasons together, drawn with replacement) and averaged. Credit
    analogy: averaging scorecards built on different development samples,
    so no single sample's quirks set the decline list (2026-10-09 test)."""
    rng = np.random.default_rng(RANDOM_SEED)
    groups = np.asarray(groups) if groups is not None else np.arange(len(y))
    fields = np.unique(groups)
    idx_by_field = {f: np.where(groups == f)[0] for f in fields}
    models = []
    for _ in range(n_bags):
        pick = rng.choice(fields, size=len(fields), replace=True)
        idx = np.concatenate([idx_by_field[f] for f in pick])
        models.append(fit_fixed_xgb(X[idx], y[idx])[0])
    best = {"max_depth": FIXED_XGB["max_depth"], "learning_rate": FIXED_XGB["learning_rate"],
            "mean_best_iteration": float(FIXED_XGB["n_estimators"]), "fixed": True, "bags": n_bags}
    return BaggedModel(models), best, []


def select_xgb(X, y, groups, depth_grid=(3, 4, 5), lr_grid=(0.05, 0.1), n_splits=N_CV_FOLDS):
    """Modest grid, early stopping against each grouped fold's held-out
    portion. Final n_estimators = mean best_iteration across folds at the
    winning (depth, lr), refit on the full training set."""
    scale_pos_weight = (y == 0).sum() / max((y == 1).sum(), 1)
    gkf = GroupKFold(n_splits=n_splits)
    fold_splits = list(gkf.split(X, y, groups))

    results = []
    for depth in depth_grid:
        for lr in lr_grid:
            fold_pr_aucs, fold_best_iters = [], []
            for train_idx, val_idx in fold_splits:
                model = XGBClassifier(
                    max_depth=depth, learning_rate=lr, n_estimators=500,
                    scale_pos_weight=scale_pos_weight, eval_metric="aucpr",
                    early_stopping_rounds=20, random_state=RANDOM_SEED,
                    n_jobs=-1,
                )
                model.fit(X[train_idx], y[train_idx], eval_set=[(X[val_idx], y[val_idx])], verbose=False)
                prob = model.predict_proba(X[val_idx])[:, 1]
                fold_pr_aucs.append(average_precision_score(y[val_idx], prob))
                fold_best_iters.append(model.best_iteration + 1)
            results.append({
                "max_depth": depth, "learning_rate": lr,
                "cv_pr_auc_mean": float(np.mean(fold_pr_aucs)), "cv_pr_auc_std": float(np.std(fold_pr_aucs)),
                "mean_best_iteration": float(np.mean(fold_best_iters)),
            })
    best = max(results, key=lambda r: r["cv_pr_auc_mean"])
    final_n_estimators = max(int(round(best["mean_best_iteration"])), 10)
    final = XGBClassifier(
        max_depth=best["max_depth"], learning_rate=best["learning_rate"], n_estimators=final_n_estimators,
        scale_pos_weight=scale_pos_weight, random_state=RANDOM_SEED, n_jobs=-1,
    )
    final.fit(X, y)
    return final, best, results


def spatial_holdout_cv(build_fn, X, y, spatial_blocks) -> list:
    """Secondary validation (plan: "reports geographic generalization").
    Leave-one-spatial-block-out CV WITHIN the training data, using the
    hyperparameters already selected by the grouped-by-plot CV (this
    re-evaluates generalization, it does not re-tune) — build_fn() must
    return a fresh estimator/pipeline with those hyperparameters fixed.
    Blocks too small to score meaningfully (few rows or too few positives)
    are skipped and reported as such, not silently dropped."""
    logo = LeaveOneGroupOut()
    blocks = np.asarray(spatial_blocks)
    results = []
    for train_idx, test_idx in logo.split(X, y, blocks):
        block_id = blocks[test_idx[0]]
        n_test = len(test_idx)
        n_pos = int(y[test_idx].sum())
        if n_test < MIN_SPATIAL_BLOCK_TEST_SIZE or n_pos < MIN_SPATIAL_BLOCK_POSITIVES:
            results.append({"block": block_id, "n": n_test, "n_positive": n_pos, "skipped": True, "pr_auc": None, "auc_roc": None})
            continue
        model = build_fn()
        model.fit(X[train_idx], y[train_idx])
        prob = model.predict_proba(X[test_idx])[:, 1]
        results.append({
            "block": block_id, "n": n_test, "n_positive": n_pos, "skipped": False,
            "pr_auc": float(average_precision_score(y[test_idx], prob)),
            "auc_roc": float(roc_auc_score(y[test_idx], prob)) if 0 < n_pos < n_test else None,
        })
    return results
