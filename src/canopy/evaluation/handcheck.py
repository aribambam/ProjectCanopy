"""Stage V: a hand-check by eye on dated Esri Wayback imagery.

Rules: docs/preregistration-2026-11-13-handcheck.md (committed alone, before any answer exists).

    python -m canopy.evaluation.handcheck fetch    # Wayback capture footprints over the blocks (slow, cached)
    python -m canopy.evaluation.handcheck sample   # data/handcheck/upload.geojson (to ArcGIS) + key.csv (never uploaded)
    python -m canopy.evaluation.handcheck score data/handcheck/answers.csv

Only capture dates and footprints are read from Esri here, never pixels. Releases after
2025-12-18 are never used, so no 2026 picture can enter the sample.
"""

import argparse
import json
import math
import random
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "handcheck"
CACHE = OUT / "wayback"
CONFIG_URL = "https://s3-us-west-2.amazonaws.com/config.maptiles.arcgis.com/waybackconfig.json"
BBOX = "100.17,5.94,100.523,6.455"           # all 584 blocks, plus a margin

LAST_RELEASE = "2025-12-18"                  # newest release allowed: nothing captured in 2026
LAST_CAPTURE = date(2025, 12, 31)
MAX_RES_M = 0.6                              # sharp pictures only
MIN_COVER = 0.90                             # the picture must cover 90% of the 250 m square
START_LAG = 25                               # days after the window start before a crop can show
TARGET_LAG = 70                              # preferred: closest to 70 days in
HALF_SIDE_M = 125                            # the radar block square (canopy.data.sentinel1.plot_geometry)
SEED = 13
N_CONTROL = 15                               # per control stratum
N_REPEAT = 6
OPTICAL_BAD = -0.15                          # anomaly cut, as stage P
MIN_VIEWS = 2

# Which metadata layer describes the picture shown at which zoom (Esri: 5 = 60 cm = zoom 18, 6 = 1.2 m = zoom 17).
LAYER_ZOOM = {5: 18, 6: 17}
# Releases fetched: every release from 2021-01 to 2023-01 at layer 6 (layer 5 errors on these), and about one a
# quarter from 2022-10 to LAST_RELEASE at layer 5.
L6_RANGE = ("2021-01-01", "2023-01-31")
L5_FROM = "2022-10-01"


def _releases():
    cfg = json.load(urllib.request.urlopen(CONFIG_URL, timeout=60))
    rel = {}
    for v in cfg.values():
        if not v.get("metadataLayerUrl"):
            continue
        d = v["itemTitle"].split("Wayback ")[1].rstrip(")")
        rel[d] = {"title": v["itemTitle"], "item": v["itemID"], "meta": v["metadataLayerUrl"]}
    return rel


def _quarterly(dates):
    pick, nxt = [], ""
    for d in dates:
        if not nxt or d[:7] >= nxt:
            pick.append(d)
            y, m = int(d[:4]), int(d[5:7]) + 3
            nxt = f"{y + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}"
    return pick


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    rel = _releases()
    allowed = sorted(d for d in rel if d <= LAST_RELEASE)
    jobs = [(d, 6) for d in allowed if L6_RANGE[0] <= d <= L6_RANGE[1]]
    jobs += [(d, 5) for d in _quarterly([d for d in allowed if d >= L5_FROM]) if (d, 6) not in jobs]
    json.dump({d: rel[d] for d, _ in jobs}, open(CACHE / "releases.json", "w"), indent=1)

    def get(job):
        d, lyr = job
        out = CACHE / f"L{lyr}_{d}.json"
        if out.exists():
            return d, lyr, "cached"
        q = (f"{rel[d]['meta']}/{lyr}/query?geometry={BBOX}&geometryType=esriGeometryEnvelope&inSR=4326&outSR=4326"
             "&spatialRel=esriSpatialRelIntersects&outFields=SRC_DATE,SRC_RES,NICE_DESC&returnGeometry=true"
             "&geometryPrecision=5&maxAllowableOffset=0.0005&f=json")
        err = ""
        for _ in range(3):
            try:
                j = json.loads(urllib.request.urlopen(q, timeout=300).read())
                if "features" in j:
                    json.dump(j, open(out, "w"))
                    return d, lyr, len(j["features"])
                err = str(j.get("error"))
            except Exception as e:  # noqa: BLE001 - network; retried, then logged
                err = str(e)
        return d, lyr, "FAIL " + err

    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(get, jobs):
            print(r, flush=True)


def _footprints():
    rel = json.load(open(CACHE / "releases.json"))
    fp = []
    for f in sorted(CACHE.glob("L*_*.json")):
        lyr, d = int(f.stem[1]), f.stem.split("_", 1)[1]
        if d > LAST_RELEASE:
            continue
        for ft in json.load(open(f)).get("features", []):
            a, rings = ft["attributes"], [r for r in ft["geometry"].get("rings", []) if len(r) >= 4]
            if not rings or a["SRC_RES"] is None or a["SRC_RES"] > MAX_RES_M:
                continue
            cap = str(a["SRC_DATE"])
            cap = date(int(cap[:4]), int(cap[4:6]), int(cap[6:8]))
            if cap > LAST_CAPTURE:
                continue
            poly = unary_union([Polygon(r).buffer(0) for r in rings])
            if not poly.is_empty:
                fp.append(dict(release=d, layer=lyr, capture=cap, res=a["SRC_RES"], source=a.get("NICE_DESC"), poly=poly))
    return fp, rel


def _square(lon, lat):
    dlat = HALF_SIDE_M / 111_320
    dlon = HALF_SIDE_M / (111_320 * math.cos(math.radians(lat)))
    return box(lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def _optical(audit):
    """Block-level greenness key from the label audit: season peak minus the median of the block's
    other 2021-2025 seasons (each with at least MIN_VIEWS clear views); bad if <= OPTICAL_BAD."""
    a = audit[(audit.window_start < "2026") & (audit.clear_views >= MIN_VIEWS)][["plot", "window_id", "ndvi_p90"]]
    out = {}
    for p, g in a.groupby("plot"):
        for _, r in g.iterrows():
            others = g[g.window_id != r.window_id].ndvi_p90
            if len(others) >= 2:
                out[(p, r.window_id)] = r.ndvi_p90 - others.median()
    return out


def _season_name(ws):
    d = date.fromisoformat(ws)
    return f"{d.year} {'off-season' if d.month <= 6 else 'main season'}"


def sample():
    fp, rel = _footprints()
    tree = STRtree([f["poly"] for f in fp])
    blocks = json.load(open(ROOT / "data/site/data/portfolio.json"))["plots"]
    lab = pd.read_csv(ROOT / "data/labels/season_labels.csv")
    lab = lab[lab.window_start < "2026"]
    opt = _optical(pd.read_csv(ROOT / "data/evaluation/label_audit_ndvi.csv"))

    pics = {}                                        # block -> {(capture, layer): earliest release covering the square}
    sq = {}
    for b in blocks:
        s = _square(b["lon"], b["lat"])
        sq[b["plot"]] = (s, b["lon"], b["lat"])
        seen = {}
        for i in tree.query(s):
            f = fp[i]
            if f["poly"].intersection(s).area / s.area >= MIN_COVER:
                k = (f["capture"], f["layer"])
                if k not in seen or f["release"] < seen[k]["release"]:
                    seen[k] = f
        pics[b["plot"]] = seen

    rows = []
    for _, r in lab.iterrows():
        ws, we = date.fromisoformat(r.window_start), date.fromisoformat(r.window_end)
        lo, hi = ws + timedelta(days=START_LAG), min(we, LAST_CAPTURE)
        ok = [f for (c, _), f in pics.get(r["plot"], {}).items() if lo <= c <= hi]
        if not ok:
            continue
        target = ws + timedelta(days=TARGET_LAG)
        f = min(ok, key=lambda f: (abs((f["capture"] - target).days), -f["layer"], f["release"]))
        o = opt.get((r["plot"], r.window_id))
        rows.append(dict(plot=r["plot"], window_id=r.window_id, window_start=r.window_start, window_end=r.window_end,
                         radar_bad=int(r.label), radar_flag=r.criteria_flags,
                         optical_anom=None if o is None else round(float(o), 4),
                         optical_bad=None if o is None else int(o <= OPTICAL_BAD),
                         capture=f["capture"].isoformat(), days_in=(f["capture"] - ws).days, res_m=f["res"],
                         release=f["release"], layer=f["layer"], max_zoom=LAYER_ZOOM[f["layer"]],
                         layer_title=rel[f["release"]]["title"],
                         item_url=f"https://www.arcgis.com/home/item.html?id={rel[f['release']]['item']}"))
    el = pd.DataFrame(rows)
    rng = random.Random(SEED)

    def take(df, n):
        idx = sorted(df.index)
        return idx if n is None or len(idx) <= n else sorted(rng.sample(idx, n))

    a = el[el.radar_bad == 1]
    b = el[(el.radar_bad == 0) & (el.optical_bad == 1)]
    c = el[(el.radar_bad == 0) & (el.optical_bad == 0)]
    chosen = [(i, "A") for i in take(a, None)] + [(i, "B") for i in take(b, N_CONTROL)] + [(i, "C") for i in take(c, N_CONTROL)]
    reps = rng.sample(chosen, min(N_REPEAT, len(chosen)))
    items = [(i, s, False) for i, s in chosen] + [(i, s, True) for i, s in reps]
    rng.shuffle(items)
    # Work one release at a time (one imagery layer per sitting); random order within a release.
    items.sort(key=lambda t: el.loc[t[0], "release"])

    key, feats = [], []
    for n, (i, stratum, rep) in enumerate(items, 1):
        e = el.loc[i]
        hc = f"HC-{n:03d}"
        key.append({"hc_id": hc, "stratum": stratum, "repeat": int(rep), **e.to_dict()})
        s, lon, lat = sq[e["plot"]]
        feats.append({"type": "Feature",
                      "geometry": {"type": "Polygon", "coordinates": [[list(map(lambda v: round(v, 6), xy)) for xy in s.exterior.coords]]},
                      "properties": {"hc_id": hc, "season": _season_name(e.window_start),
                                     "season_from": e.window_start, "season_to": e.window_end,
                                     "capture": e.capture, "days_in": int(e.days_in), "layer": e.layer_title,
                                     "max_zoom": int(e.max_zoom), "item_url": e.item_url,
                                     "lat": round(lat, 6), "lon": round(lon, 6),
                                     "verdict": "", "sure": "", "notes": ""}})
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump({"type": "FeatureCollection", "features": feats}, open(OUT / "upload.geojson", "w"), indent=1)
    pd.DataFrame(key).to_csv(OUT / "key.csv", index=False)
    pd.DataFrame([{k: v for k, v in f["properties"].items()} for f in feats]).to_csv(OUT / "answer_sheet.csv", index=False)
    summary = {"eligible": int(len(el)), "eligible_by_stratum": {"A": len(a), "B": len(b), "C": len(c),
               "radar_normal_no_optical": int(((el.radar_bad == 0) & el.optical_bad.isna()).sum())},
               "sampled": {s: sum(1 for _, t, r in items if t == s and not r) for s in "ABC"}, "repeats": len(reps),
               "releases": sorted(el.loc[[i for i, _, _ in items], "release"].unique().tolist()),
               "rules": {"LAST_RELEASE": LAST_RELEASE, "MAX_RES_M": MAX_RES_M, "MIN_COVER": MIN_COVER,
                         "START_LAG": START_LAG, "TARGET_LAG": TARGET_LAG, "SEED": SEED}}
    json.dump(summary, open(OUT / "sample_summary.json", "w"), indent=1)
    print(json.dumps(summary, indent=1))


# ---------------- scoring ----------------
def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def newcombe(k1, n1, k2, n2):
    """Difference p1 - p2 with Newcombe's hybrid score interval (method 10)."""
    p1, l1, u1 = wilson(k1, n1)
    p2, l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


CODES = {"P": "planted", "M": "mixed", "F": "flooded, no crop yet", "N": "not planted", "X": "can't tell"}
F_CUT_DAYS = 60                              # F under 60 days in = planting under way (P); otherwise N


def score(path):
    ans = pd.read_csv(path, dtype=str).fillna("")
    ans["verdict"] = ans.verdict.str.strip().str.upper().str[:1]
    bad = ans[~ans.verdict.isin(CODES)]
    if len(bad):
        sys.exit(f"Unreadable verdicts: {bad.hc_id.tolist()}")
    key = pd.read_csv(OUT / "key.csv")
    df = key.merge(ans[["hc_id", "verdict", "sure"]], on="hc_id", how="left", validate="1:1")
    if df.verdict.isna().any():
        sys.exit(f"Missing answers: {df[df.verdict.isna()].hc_id.tolist()}")
    out = {"counts_as_answered": df[df.repeat == 0].groupby(["stratum", "verdict"]).size().unstack(fill_value=0).to_dict("index")}
    f = df.verdict == "F"
    df.loc[f, "verdict"] = df.loc[f, "days_in"].lt(F_CUT_DAYS).map({True: "P", False: "N"})
    main = df[df.repeat == 0]
    out["counts"] = main.groupby(["stratum", "verdict"]).size().unstack(fill_value=0).to_dict("index")
    for name, eye_bad in [("primary (N)", {"N"}), ("secondary (N or M)", {"N", "M"})]:
        res = {}
        dec = main[main.verdict != "X"]
        k = {s: int(dec[dec.stratum == s].verdict.isin(eye_bad).sum()) for s in "ABC"}
        n = {s: int((dec.stratum == s).sum()) for s in "ABC"}
        for s in "ABC":
            p, lo, hi = wilson(k[s], n[s])
            res[s] = {"eye_bad": k[s], "decided": n[s], "share": p, "ci": [lo, hi], "too_few": n[s] < 10}
        for s in "AB":
            d, lo, hi = newcombe(k[s], n[s], k["C"], n["C"])
            read = ("too few to read" if min(n[s], n["C"]) < 10 else
                    "eyes side with this key beyond normal seasons" if lo > 0 else "no sign this key finds what the eye sees")
            res[f"{s}-C"] = {"diff": d, "ci": [lo, hi], "read": read}
        a = dec[dec.stratum == "A"]
        res["A_by_flag"] = {f: {"eye_bad": int(g.verdict.isin(eye_bad).sum()), "decided": len(g)} for f, g in a.groupby("radar_flag")}
        res["A_by_optical"] = {str(o): {"eye_bad": int(g.verdict.isin(eye_bad).sum()), "decided": len(g)}
                               for o, g in a.groupby(a.optical_bad.fillna(-1).astype(int))}
        out[name] = res
    rep = df[df.repeat == 1]
    pairs = [(r.verdict, main[(main["plot"] == r.plot) & (main.window_id == r.window_id)].verdict.iloc[0]) for r in rep.itertuples()]
    out["repeats"] = {"same": sum(a == b for a, b in pairs), "of": len(pairs), "pairs": pairs}
    OUT.joinpath("score.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "sample", "score"])
    ap.add_argument("answers", nargs="?")
    a = ap.parse_args()
    {"fetch": fetch, "sample": sample}.get(a.cmd, lambda: score(a.answers))()
