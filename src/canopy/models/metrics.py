"""Metrics for Layer 2 models: AUC-ROC, PR-AUC, precision/recall/F1 at the
max-F1 operating point, Brier score, and a reliability (calibration) table.
"""

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    precision_recall_curve,
    roc_auc_score,
)

N_CALIBRATION_BINS = 10


def max_f1_operating_point(y_true, y_prob):
    precision, recall, thresholds = precision_recall_curve(y_true, y_prob)
    f1 = np.where((precision + recall) > 0, 2 * precision * recall / (precision + recall + 1e-12), 0.0)
    # precision_recall_curve returns len(thresholds) == len(precision) - 1
    best_idx = int(np.argmax(f1[:-1])) if len(f1) > 1 else 0
    threshold = float(thresholds[best_idx]) if len(thresholds) else 0.5
    return threshold, float(precision[best_idx]), float(recall[best_idx]), float(f1[best_idx])


def calibration_table(y_true, y_prob, n_bins=N_CALIBRATION_BINS):
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    bin_idx = np.clip(np.digitize(y_prob, bins) - 1, 0, n_bins - 1)
    rows = []
    for b in range(n_bins):
        mask = bin_idx == b
        n = int(mask.sum())
        rows.append({
            "bin": f"[{bins[b]:.1f}, {bins[b + 1]:.1f})",
            "n": n,
            "mean_predicted": float(y_prob[mask].mean()) if n else None,
            "observed_rate": float(y_true[mask].mean()) if n else None,
        })
    return rows


def compute_metrics(y_true, y_prob) -> dict:
    y_true = np.asarray(y_true)
    y_prob = np.asarray(y_prob)
    threshold, precision, recall, f1 = max_f1_operating_point(y_true, y_prob)
    n_pos = int(y_true.sum())
    return {
        "n": int(len(y_true)),
        "n_positive": n_pos,
        "prevalence": float(y_true.mean()) if len(y_true) else 0.0,
        "auc_roc": float(roc_auc_score(y_true, y_prob)) if 0 < n_pos < len(y_true) else None,
        "pr_auc": float(average_precision_score(y_true, y_prob)) if n_pos > 0 else None,
        "max_f1_threshold": threshold,
        "precision_at_max_f1": precision,
        "recall_at_max_f1": recall,
        "f1_at_max_f1": f1,
        "brier_score": float(brier_score_loss(y_true, y_prob)),
        "calibration_table": calibration_table(y_true, y_prob),
    }
