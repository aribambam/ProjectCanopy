"""Village names for the case pages (2026-11-21): the populated places of the Muda plain from GeoNames.

Each simulated farmer is shown "near" the real village closest to their block (canopy.mobile.people). The place
names and positions are real; who lives there is not. This writes the small extract the dashboard reads,
config/villages_mada.csv, from the GeoNames Malaysia dump:

    curl -O https://download.geonames.org/export/dump/MY.zip && unzip MY.zip     # MY.txt, CC BY 4.0
    PYTHONPATH=src ~/.venvs/canopy/bin/python notebooks/villages.py path/to/MY.txt

Kept: feature class P (populated places) inside the plain's box plus a margin. GeoNames is credited on the page
and in the report (CC BY 4.0, https://www.geonames.org).
"""

import sys
from datetime import date
from pathlib import Path

import pandas as pd

OUT = Path("config/villages_mada.csv")
BOX = (5.85, 6.55, 100.08, 100.62)          # lat min, lat max, lon min, lon max: the 584 blocks plus about 10 km
STATES = {"02": "Kedah", "08": "Perlis"}    # GeoNames admin1 codes for Malaysia
COLS = ("geonameid name asciiname alternatenames lat lon fclass fcode cc cc2 a1 a2 a3 a4 population elevation dem "
        "timezone modified").split()


def extract(path: str) -> pd.DataFrame:
    g = pd.read_csv(path, sep="\t", names=COLS, quoting=3, dtype=str, keep_default_na=False)
    g = g[g.fclass == "P"].copy()
    g["lat"], g["lon"] = g.lat.astype(float), g.lon.astype(float)
    g = g[g.lat.between(BOX[0], BOX[1]) & g.lon.between(BOX[2], BOX[3])]
    g["state"] = g.a1.map(STATES).fillna("")
    return g[["geonameid", "name", "lat", "lon", "state"]].sort_values("geonameid", key=lambda s: s.astype(int))


if __name__ == "__main__":
    v = extract(sys.argv[1])
    with OUT.open("w") as f:
        f.write(f"# Populated places of the Muda plain from GeoNames (https://www.geonames.org), CC BY 4.0. "
                f"Extracted {date.today()} by notebooks/villages.py.\n")
        v.to_csv(f, index=False)
    print(f"wrote {len(v)} places to {OUT}")
