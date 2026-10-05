"""Lender economics shared by notebooks/run_economics.py and the robustness
harness. All monetary parameters are DEMO PLACEHOLDERS pending a loan
officer's input: the claim is the shape of the result, not any ringgit figure.
"""

import numpy as np

PRINCIPAL_RM = 3000.0          # seasonal input loan per plot (placeholder)
MARGIN = 0.06                  # lender net margin per season if no distress
LGD_DISTRESS = 0.40            # fraction of principal lost when distress hits
MARGIN_GRID = (0.04, 0.06, 0.08)
LGD_GRID = (0.20, 0.40, 0.60)


def portfolio_profit(y, approved, margin=MARGIN, lgd=LGD_DISTRESS, principal=PRINCIPAL_RM) -> float:
    """Realised profit over approved loans: margin on good seasons, loss on bad."""
    y_appr = np.asarray(y)[np.asarray(approved, dtype=bool)]
    return float(((1 - y_appr) * margin * principal - y_appr * lgd * principal).sum())


def decline_top_within_season(prob, windows, share: float):
    """Approval mask that declines the riskiest `share` of applicants in EACH
    season separately (a lender ranks one season's applicants at a time)."""
    prob, windows = np.asarray(prob), np.asarray(windows)
    approved = np.ones(len(prob), dtype=bool)
    for w in np.unique(windows):
        idx = np.where(windows == w)[0]
        k = int(np.ceil(share * len(idx)))
        if k:
            approved[idx[np.argsort(-prob[idx])[:k]]] = False
    return approved
