"""Farmer register and land holdings for the simulated applicants (2026-11-07).

SIMULATED. No farmer list exists; the dashboard scores 250 m blocks. Until now
each block simply "was" one applicant. This module gives each applicant a
farmer ID and records which farmer held which block, and when, the way a
lender's customer file would:

  farmers   one row per person (FMR-0001 ...). The person carries the phone
            profile, because a phone history belongs to a person, not to land.
  holdings  one row per (farmer, block, period). held_to is empty while the
            farmer still holds the block. The satellite record stays with the
            block; a farmer's own record is the seasons they held it.

Assumptions, stated rather than sourced:
  - One farmer per block at a time (the 250 m block stands in for one
    applicant, as before).
  - TRANSFER_SHARE of blocks changed holder once between 2022 and 2025, at the
    start of a regional season. No source gives MADA tenancy turnover; set it
    to 0 for one holder per block throughout.
"""

import numpy as np
import pandas as pd

RECORD_START = pd.Timestamp("2021-01-01")   # the radar archive used for scoring starts in 2021
TRANSFER_SHARE = 0.05                       # ASSUMED; no source
TRANSFER_FROM, TRANSFER_TO = pd.Timestamp("2022-01-01"), pd.Timestamp("2025-12-31")


def farmer_id(i: int) -> str:
    return f"FMR-{i:04d}"


def build(blocks: list, windows: pd.DataFrame, seed: int = 11, transfer_share: float = TRANSFER_SHARE):
    """blocks: block ids, in the dashboard's order. windows: window_id, window_start (regional seasons).
    Returns (farmers, holdings). The first len(blocks) farmers are the current holders, in block order,
    so FMR-0001 holds blocks[0] today."""
    rng = np.random.default_rng(seed)
    starts = sorted(pd.to_datetime(windows["window_start"]).unique())
    starts = [s for s in starts if TRANSFER_FROM <= s <= TRANSFER_TO]
    moved = set(rng.choice(len(blocks), int(round(transfer_share * len(blocks))), replace=False).tolist()) if transfer_share else set()

    holdings, n_now = [], len(blocks)
    nxt = n_now + 1
    for i, b in enumerate(blocks):
        cur = farmer_id(i + 1)
        if i in moved:
            on = pd.Timestamp(starts[rng.integers(len(starts))])
            prev = farmer_id(nxt)
            nxt += 1
            holdings.append({"farmer_id": prev, "block_id": b, "held_from": RECORD_START, "held_to": on - pd.Timedelta(days=1),
                             "basis": "Held at start of record"})
            holdings.append({"farmer_id": cur, "block_id": b, "held_from": on, "held_to": pd.NaT,
                             "basis": "Took over the block (assumed transfer)"})
        else:
            holdings.append({"farmer_id": cur, "block_id": b, "held_from": RECORD_START, "held_to": pd.NaT,
                             "basis": "Held at start of record"})
    holdings = pd.DataFrame(holdings).sort_values(["farmer_id"]).reset_index(drop=True)
    holdings.insert(0, "holding_id", [f"HLD-{i:04d}" for i in range(1, len(holdings) + 1)])
    farmers = (holdings.groupby("farmer_id")
               .agg(first_held=("held_from", "min"), current=("held_to", lambda s: s.isna().any()))
               .reset_index())
    farmers["status"] = np.where(farmers["current"], "Current holder", "Former holder")
    return farmers.drop(columns="current"), holdings


def holder_on(holdings: pd.DataFrame, block: str, day: pd.Timestamp):
    h = holdings[(holdings["block_id"] == block) & (holdings["held_from"] <= day)
                 & (holdings["held_to"].isna() | (holdings["held_to"] >= day))]
    return h["farmer_id"].iloc[0] if len(h) else None


def own_record_anchor(labels: pd.DataFrame, holdings: pd.DataFrame, farmers: list, excluded=(), k: float = 2.0,
                      ref: tuple = None) -> np.ndarray:
    """As applicants.record_anchor, but over the seasons each farmer held the block (season start within
    the holding). ref = (mean, sd) to standardise on, so former holders sit on the current holders' scale."""
    lab = labels[~labels["window_id"].isin(excluded)].copy()
    lab["start"] = pd.to_datetime(lab["window_start"])
    overall = lab["label"].mean()
    rows = []
    for f in farmers:
        h = holdings[holdings["farmer_id"] == f]
        m = np.zeros(len(lab), bool)
        for _, r in h.iterrows():
            m |= (lab["plot"] == r["block_id"]).to_numpy() & (lab["start"] >= r["held_from"]).to_numpy() & \
                 (lab["start"] <= (r["held_to"] if pd.notna(r["held_to"]) else pd.Timestamp.max)).to_numpy()
        rows.append(((lab.loc[m, "label"].sum() + k * overall) / (m.sum() + k)))
    share = np.array(rows, dtype=float)
    mu, sd = ref if ref else (share.mean(), share.std())
    return (share - mu) / (sd + 1e-12)
