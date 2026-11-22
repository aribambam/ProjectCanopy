"""Deep sequence model for the block score (2026-10-11 deep-learning test).

Instead of ten hand-made season measurements, a small 1D convolutional
network reads the raw radar curve itself: the block's last two years of VH
before the decision date, both orbit passes, on a 12-day grid. It is
pre-trained without labels (fill in hidden stretches of the curve, on every
block and season available before the test period), then fine-tuned on the
bad-season labels. An ensemble of N_ENSEMBLE fine-tuned copies is averaged on
the log-odds scale, like the bagged XGBoost.

Every setting below was fixed before the test was run (notebooks/deep_bakeoff.py);
none was tuned on the test seasons. Early stopping uses a held-out tenth of
the TRAINING fields only.

Credit analogy: a scorecard reads ten summary ratios from a bank statement;
this model reads the statement itself, line by line, and learns its own
ratios -- first from thousands of unlabelled statements, then from the
defaults.
"""

import numpy as np
import pandas as pd

SEQ_DAYS = 730
STEP_DAYS = 12
N_STEPS = SEQ_DAYS // STEP_DAYS + 1          # 61
VH_CENTER, VH_SCALE = -20.0, 5.0
CHANNELS = 4                                 # asc VH, asc present, desc VH, desc present
# Pre-registered D variants (docs/preregistration-2026-10-30.md), off in production.
# Extra channels are appended after the four above, so indices 0-3 keep their meaning.
#   "vv"   (D1): asc VV, asc VH-VV, desc VV, desc VH-VV (presence as the VH channels)
#   "rain" (D2): CHIRPS 12-day total, and its departure from the box's 2017-2023 normal
#                for the same calendar days; needs RAIN = canopy.data.chirps.load() and
#                ts.attrs["plot"] on every series
EXTRA = ()
RAIN = {}
VV_CENTER, VV_SCALE = -11.0, 3.0                # median / SD over 50 production boxes, 31 Oct
RATIO_CENTER, RATIO_SCALE = -8.0, 2.5
RAIN_SCALE_MM = 100.0


def n_channels() -> int:
    return CHANNELS + 4 * ("vv" in EXTRA) + 2 * ("rain" in EXTRA)
HIDDEN = 32
EMBED = 64
N_ENSEMBLE = 5
PRETRAIN_EPOCHS = 8
PRETRAIN_CROPS_PER_SERIES = 4
MASK_SPAN_STEPS = 5
MASK_SHARE = 0.25
FINETUNE_MAX_EPOCHS = 30
PATIENCE = 4
BATCH = 256
LR_PRETRAIN = 2e-3
LR_FINETUNE = 1e-3
WEIGHT_DECAY = 1e-2
VAL_FIELD_SHARE = 0.10
SEED = 42


class SequenceLeakage(Exception):
    pass


def sequence(ts: pd.DataFrame, cutoff) -> np.ndarray:
    """(n_channels(), N_STEPS) array from readings strictly before cutoff, binned
    to 12-day steps ending at the cutoff. Missing steps are 0 with present=0."""
    cutoff = pd.Timestamp(cutoff)
    start = cutoff - pd.Timedelta(days=SEQ_DAYS)
    t = ts[(ts["date"] >= start) & (ts["date"] < cutoff)]
    if len(t) and t["date"].max() >= cutoff:
        raise SequenceLeakage(f"reading on/after cutoff {cutoff.date()}")
    out = np.zeros((n_channels(), N_STEPS), dtype=np.float32)
    if "rain" in EXTRA:
        out[-2:] = _rain_channels(ts.attrs["plot"], start, cutoff)
    if not len(t):
        return out
    step = ((t["date"] - start).dt.days // STEP_DAYS).clip(0, N_STEPS - 1).to_numpy()
    for c, orbit in ((0, "ASCENDING"), (2, "DESCENDING")):
        m = (t["orbit_pass"] == orbit).to_numpy()
        if not m.any():
            continue
        vh = (t["VH"].to_numpy()[m] - VH_CENTER) / VH_SCALE
        sums = np.bincount(step[m], weights=vh, minlength=N_STEPS)
        counts = np.bincount(step[m], minlength=N_STEPS)
        have = counts > 0
        out[c, have] = sums[have] / counts[have]
        out[c + 1, have] = 1.0
        if "vv" in EXTRA:
            k = CHANNELS + (0 if orbit == "ASCENDING" else 2)
            vv = t["VV"].to_numpy()[m]
            for j, (val, c0, sc) in enumerate(((vv, VV_CENTER, VV_SCALE),
                                               (t["VH"].to_numpy()[m] - vv, RATIO_CENTER, RATIO_SCALE))):
                sm = np.bincount(step[m], weights=(val - c0) / sc, minlength=N_STEPS)
                out[k + j, have] = sm[have] / counts[have]
    return out


def _rain_channels(plot: str, start, cutoff) -> np.ndarray:
    """(2, N_STEPS): CHIRPS mm per 12-day step (days before cutoff only) and its
    departure from the box's own normal for the same calendar days, / RAIN_SCALE_MM."""
    daily, normal = RAIN[plot]
    d = daily[(daily.index >= start) & (daily.index < cutoff)]
    out = np.zeros((2, N_STEPS), dtype=np.float32)
    if not len(d):
        return out
    step = ((d.index - start).days // STEP_DAYS).to_numpy().clip(0, N_STEPS - 1)
    total = np.bincount(step, weights=d.to_numpy(), minlength=N_STEPS)
    norm = np.bincount(step, weights=normal[d.index.dayofyear.to_numpy() - 1], minlength=N_STEPS)
    out[0] = total / RAIN_SCALE_MM
    out[1] = (total - norm) / RAIN_SCALE_MM
    return out


def _torch():
    import torch
    torch.set_num_threads(1)
    return torch


def build_encoder():
    torch = _torch()
    nn = torch.nn
    return nn.Sequential(
        nn.Conv1d(n_channels(), HIDDEN, 5, padding=2), nn.GELU(),
        nn.Conv1d(HIDDEN, HIDDEN, 5, padding=4, dilation=2), nn.GELU(),
        nn.Conv1d(HIDDEN, EMBED, 5, padding=8, dilation=4), nn.GELU(),
    )


class _Net:
    """Encoder -> (mean, max) pooling -> concat scalars -> small head."""

    def __init__(self, n_scalars, encoder_state=None):
        torch = _torch()
        nn = torch.nn

        class Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.encoder = build_encoder()
                if encoder_state is not None:
                    self.encoder.load_state_dict(encoder_state)
                self.head = nn.Sequential(nn.Linear(2 * EMBED + n_scalars, 32), nn.GELU(), nn.Dropout(0.2),
                                          nn.Linear(32, 1))

            def forward(self, x, s):
                h = self.encoder(x)
                z = torch.cat([h.mean(-1), h.amax(-1), s], dim=1)
                return self.head(z).squeeze(1)

        self.net = Net()


def pretrain_encoder(series: list, crop_end_max, seed: int = SEED):
    """Label-free pre-training: hide random 5-step stretches of each curve
    (VH and presence) and learn to fill in the VH. series: list of
    DataFrames; crops end at random dates no later than crop_end_max, so no
    radar after that date is seen. Returns the encoder's state dict."""
    torch = _torch()
    nn = torch.nn
    rng = np.random.default_rng(seed)
    torch.manual_seed(seed)
    crop_end_max = pd.Timestamp(crop_end_max)
    crops = []
    for ts in series:
        first = ts["date"].min() + pd.Timedelta(days=SEQ_DAYS)
        if pd.isna(first) or first >= crop_end_max:
            continue
        span = (crop_end_max - first).days
        for _ in range(PRETRAIN_CROPS_PER_SERIES):
            end = first + pd.Timedelta(days=int(rng.integers(0, span + 1)))
            crops.append(sequence(ts, end))
    X = torch.tensor(np.stack(crops))
    enc = build_encoder()
    dec = nn.Conv1d(EMBED, 2, 1)                       # reconstruct asc and desc VH
    opt = torch.optim.AdamW(list(enc.parameters()) + list(dec.parameters()), lr=LR_PRETRAIN, weight_decay=WEIGHT_DECAY)
    n = len(X)
    for _ in range(PRETRAIN_EPOCHS):
        perm = torch.randperm(n)
        for i in range(0, n, BATCH):
            xb = X[perm[i:i + BATCH]]
            hide = torch.zeros(xb.shape[0], N_STEPS, dtype=torch.bool)
            n_spans = max(1, int(MASK_SHARE * N_STEPS / MASK_SPAN_STEPS))
            starts = torch.randint(0, N_STEPS - MASK_SPAN_STEPS, (xb.shape[0], n_spans))
            for k in range(MASK_SPAN_STEPS):
                hide.scatter_(1, starts + k, True)
            inp = xb.clone()
            inp[:, :, :] = inp * (~hide).unsqueeze(1)
            pred = dec(enc(inp))
            target = xb[:, [0, 2], :]
            present = xb[:, [1, 3], :] > 0
            w = present & hide.unsqueeze(1)
            if w.sum() == 0:
                continue
            loss = ((pred - target) ** 2)[w].mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
    return {k: v.detach().clone() for k, v in enc.state_dict().items()}


class SequenceEnsemble:
    """predict_proba over row ids (column 0 of X); sequences and scalars are
    looked up in the cache given at construction. margin() takes the arrays
    directly (serving and explanations)."""

    def __init__(self, nets, cache, scalar_mean, scalar_std):
        self.nets, self.cache = nets, cache
        self.mean, self.std = np.asarray(scalar_mean, dtype=float), np.asarray(scalar_std, dtype=float)

    def margin(self, seq: np.ndarray, scalars: np.ndarray) -> np.ndarray:
        """Ensemble log-odds. seq: (N, n_channels(), N_STEPS); scalars: (N, k) raw
        (unstandardised) values in the training column order."""
        torch = _torch()
        seq = torch.tensor(np.asarray(seq, dtype=np.float32))
        scalars = np.asarray(scalars, dtype=float).reshape(len(seq), -1)
        sc = torch.tensor(np.nan_to_num((scalars - self.mean) / self.std).astype(np.float32)) if scalars.shape[1] \
            else torch.zeros(len(seq), 0)
        with torch.no_grad():
            return np.mean([n.eval()(seq, sc).numpy() for n in self.nets], axis=0)

    def predict_proba(self, X):
        X = np.asarray(X, dtype=float)
        seq = np.stack([self.cache[int(i)] for i in X[:, 0]])
        p = 1.0 / (1.0 + np.exp(-self.margin(seq, X[:, 1:])))
        return np.column_stack([1.0 - p, p])


def save_ensemble(ens: SequenceEnsemble, path) -> None:
    torch = _torch()
    torch.save({"states": [n.state_dict() for n in ens.nets], "n_scalars": int(len(ens.mean)),
                "mean": [float(v) for v in ens.mean], "std": [float(v) for v in ens.std]}, path)


def load_ensemble(path) -> SequenceEnsemble:
    torch = _torch()
    d = torch.load(path, weights_only=True)
    nets = []
    for state in d["states"]:
        net = _Net(d["n_scalars"]).net
        net.load_state_dict(state)
        nets.append(net.eval())
    return SequenceEnsemble(nets, {}, d["mean"], d["std"])


def typical_curve(seqs: np.ndarray) -> np.ndarray:
    """The 'typical field' used as the comparison in explanations: per orbit
    and 12-day step, the median VH of the fields that have a reading there,
    marked present where at least half of them do."""
    out = np.zeros(seqs.shape[1:], dtype=np.float32)
    for c in (0, 2):
        present = seqs[:, c + 1] > 0
        for t in range(seqs.shape[2]):
            if present[:, t].mean() >= 0.5:
                out[c, t] = np.median(seqs[present[:, t], c, t])
                out[c + 1, t] = 1.0
    return out


def explain(ens: SequenceEnsemble, seqs: np.ndarray, scalars: np.ndarray, scalar_names: list,
            cutoff, n_stretches: int = 8, typical: np.ndarray = None) -> pd.DataFrame:
    """Occlusion explanation, log-odds scale, one row per field.

    Curve stretches: the 2-year curve is cut into n_stretches consecutive
    stretches (~3 months each); each is replaced in turn by the typical
    field's readings for those dates, and the contribution is how much the
    score falls when it is (positive = this stretch raises risk compared
    with a typical field). Scalars: each is set in turn to its training
    average, same sign convention. Contributions are not additive (unlike
    SHAP on trees); each answers "what if only this part were typical?".
    typical: the typical curve to compare with; by default the batch's own
    (pass the scored batch's when explaining one field on its own)."""
    base = ens.margin(seqs, scalars)
    cols = {}
    typical = typical_curve(seqs) if typical is None else typical
    start = pd.Timestamp(cutoff) - pd.Timedelta(days=SEQ_DAYS)
    edges = np.linspace(0, N_STEPS, n_stretches + 1).round().astype(int)
    for a, b in zip(edges[:-1], edges[1:]):
        x = seqs.copy()
        x[:, :, a:b] = typical[:, a:b]
        d0 = (start + pd.Timedelta(days=int(a) * STEP_DAYS)).date()
        d1 = (start + pd.Timedelta(days=int(b) * STEP_DAYS - 1)).date()
        cols[f"radar_{d0}_{min(d1, (pd.Timestamp(cutoff) - pd.Timedelta(days=1)).date())}"] = base - ens.margin(x, scalars)
    for k, name in enumerate(scalar_names):
        x = scalars.astype(float).copy()
        x[:, k] = ens.mean[k]
        cols[name] = base - ens.margin(seqs, x)
    out = pd.DataFrame(cols)
    out.insert(0, "margin", base)
    return out


def fit_sequence_model(X, y, groups, cache: dict, encoder_state=None, n_ensemble: int = N_ENSEMBLE):
    """X: column 0 = row id into cache (sequence arrays), other columns =
    scalar inputs (standardised here, on training rows only)."""
    torch = _torch()
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=np.float32)
    scal = X[:, 1:]
    mean = np.nanmean(scal, axis=0) if scal.shape[1] else np.zeros(0)
    std = np.nanstd(scal, axis=0) + 1e-6 if scal.shape[1] else np.ones(0)
    scal = np.nan_to_num((scal - mean) / std) if scal.shape[1] else scal
    seq_all = torch.tensor(np.stack([cache[int(i)] for i in X[:, 0]]))
    sc_all = torch.tensor(scal.astype(np.float32)) if scal.shape[1] else torch.zeros(len(y), 0)
    y_all = torch.tensor(y)
    pos_weight = torch.tensor((y == 0).sum() / max((y == 1).sum(), 1))
    fields = np.unique(groups)
    nets = []
    for k in range(n_ensemble):
        rng = np.random.default_rng(SEED + k)
        torch.manual_seed(SEED + k)
        val_fields = set(rng.choice(fields, max(1, int(VAL_FIELD_SHARE * len(fields))), replace=False))
        is_val = np.array([g in val_fields for g in groups])
        tr, va = np.where(~is_val)[0], np.where(is_val)[0]
        net = _Net(sc_all.shape[1], encoder_state).net
        opt = torch.optim.AdamW(net.parameters(), lr=LR_FINETUNE, weight_decay=WEIGHT_DECAY)
        lossf = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
        best, best_state, bad_epochs = np.inf, None, 0
        for _ in range(FINETUNE_MAX_EPOCHS):
            net.train()
            perm = rng.permutation(tr)
            for i in range(0, len(perm), BATCH):
                b = perm[i:i + BATCH]
                loss = lossf(net(seq_all[b], sc_all[b]), y_all[b])
                opt.zero_grad()
                loss.backward()
                opt.step()
            net.eval()
            with torch.no_grad():
                vloss = float(lossf(net(seq_all[va], sc_all[va]), y_all[va]))
            if vloss < best - 1e-4:
                best, best_state, bad_epochs = vloss, {k2: v.clone() for k2, v in net.state_dict().items()}, 0
            else:
                bad_epochs += 1
                if bad_epochs >= PATIENCE:
                    break
        net.load_state_dict(best_state)
        nets.append(net)
    return SequenceEnsemble(nets, cache, mean, std), {"ensemble": n_ensemble}, []
