"""Names, ages and villages for the simulated farmers (2026-11-21).

SIMULATED. The dashboard's cases are people, not land: each block's current holder (canopy.mobile.farmers) gets a
made-up name and age, and is shown near the real village closest to their block. Any match to a real person is
chance. The village names and positions are real (GeoNames, CC BY 4.0, config/villages_mada.csv).

None of this feeds the score or the decision. Names and ages are drawn from the farmer ID alone, so they are
independent of the farmer's record, phone answers and rank; nothing in canopy.models, canopy.reports.decide or the
phone layer reads this module (tests/test_people.py checks this). The dashboard can hide names and ages.

Assumptions, stated rather than sourced:
  - Names follow common Malaysian naming, mostly Malay as on the Muda plain (NAME_MIX), a fifth of farmers women.
  - Ages: a farmer who held the block from the start of the record is about 55 (sd 10); one who took it over is
    younger (about 41), and the one they took over from older (about 66). Ages are as of AS_OF_YEAR.
"""

import hashlib

import numpy as np
import pandas as pd

AS_OF_YEAR = 2026
SALT = "canopy-people-v1"
WOMEN_SHARE = 0.20                                       # ASSUMED
NAME_MIX = (("malay", 0.90), ("chinese", 0.06), ("indian", 0.04))   # ASSUMED
AGE = {"start": (55, 10, 28, 80), "took_over": (41, 8, 24, 65), "former": (66, 7, 45, 86)}   # mean, sd, min, max

MALAY_MEN = ("Ahmad", "Abdul Rahman", "Mohd Faizal", "Azman", "Rosli", "Zainal", "Hashim", "Ismail", "Kamarudin",
             "Mohd Noor", "Razak", "Salleh", "Shamsul", "Yusof", "Zulkifli", "Che Mat", "Mat Isa", "Hamzah", "Radzi",
             "Fauzi", "Nordin", "Ramli", "Saad", "Sulaiman", "Mohd Azhar", "Kamal", "Halim", "Shukri", "Othman",
             "Daud", "Mansor", "Jamaludin", "Idris", "Ghazali")
MALAY_WOMEN = ("Siti Aminah", "Rohani", "Zaleha", "Norhayati", "Fatimah", "Salmah", "Rokiah", "Hasnah", "Aishah",
               "Zainab", "Rosnah", "Faridah", "Nor Azizah", "Che Som", "Mek Yam", "Halimah", "Rahmah", "Asmah",
               "Wan Rohaya", "Kamariah", "Normah", "Hamidah")
# Names more common among people born from the 1980s: only for farmers under YOUNG.
YOUNG = 45
MALAY_MEN_YOUNG = ("Amirul", "Faris", "Aiman", "Hafiz", "Hairul", "Rizal", "Mohd Firdaus", "Syafiq", "Khairul Anuar")
MALAY_WOMEN_YOUNG = ("Nurul Huda", "Siti Hajar", "Suhaila", "Nur Aisyah", "Farah", "Nor Syafiqah")
MALAY_FATHERS = ("Abdullah", "Hassan", "Ismail", "Ahmad", "Osman", "Yaakob", "Mahmud", "Ali", "Hussin", "Ibrahim",
                 "Saad", "Daud", "Awang", "Mat Saman", "Che Hat", "Lebai Man", "Harun", "Musa", "Said", "Jusoh",
                 "Bakar", "Embong", "Jaafar", "Salleh", "Ramli", "Hamid", "Yusof", "Taib", "Kassim", "Omar")
CHINESE_SURNAMES = ("Tan", "Lim", "Lee", "Ong", "Teoh", "Khoo", "Goh", "Chuah", "Ooi", "Yeoh", "Low", "Cheah")
CHINESE_GIVEN = ("Ah", "Kok", "Chee", "Seng", "Hock", "Boon", "Wei", "Siew", "Mei", "Swee", "Lay", "Kim", "Beng",
                 "Choon", "Hong", "Peng", "Guat", "Soon")
INDIAN_MEN = ("Muthu", "Ravi", "Suresh", "Kumar", "Ganesan", "Selvam", "Rajan", "Murugan", "Subramaniam", "Arumugam")
INDIAN_WOMEN = ("Letchumi", "Kamala", "Saraswathy", "Devi", "Valli", "Meena", "Parvathy", "Shanthi")
INDIAN_FATHERS = ("Raman", "Krishnan", "Sinnasamy", "Perumal", "Velu", "Nadarajan", "Palaniappan", "Gopal")


def _rng(farmer_id: str, attempt: int = 0) -> np.random.Generator:
    h = hashlib.sha256(f"{SALT}:{farmer_id}:{attempt}".encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def _name(rng: np.random.Generator, age: int) -> tuple:
    """(full name, short name, woman). Younger farmers can also get the newer names."""
    pick = lambda xs: xs[rng.integers(len(xs))]
    group = NAME_MIX[np.searchsorted(np.cumsum([s for _, s in NAME_MIX]), rng.random())][0]
    woman = bool(rng.random() < WOMEN_SHARE)
    if group == "malay":
        given = pick((MALAY_WOMEN + MALAY_WOMEN_YOUNG * (age < YOUNG)) if woman else (MALAY_MEN + MALAY_MEN_YOUNG * (age < YOUNG)))
        return f"{given} {'binti' if woman else 'bin'} {pick(MALAY_FATHERS)}", given, woman
    if group == "chinese":
        a, b = rng.choice(len(CHINESE_GIVEN), 2, replace=False)
        full = f"{pick(CHINESE_SURNAMES)} {CHINESE_GIVEN[a]} {CHINESE_GIVEN[b]}"
        return full, full, woman
    given = pick(INDIAN_WOMEN if woman else INDIAN_MEN)
    return f"{given} {'a/p' if woman else 'a/l'} {pick(INDIAN_FATHERS)}", given, woman


def _age(rng: np.random.Generator, kind: str) -> int:
    m, s, lo, hi = AGE[kind]
    return int(np.clip(round(rng.normal(m, s)), lo, hi))


def persona(farmer_id: str, kind: str = "start", taken: set = None) -> dict:
    """One farmer's name and age, from the farmer ID alone. kind: start | took_over | former. taken: full names
    already used; the draw moves on until the name is new, so no two farmers share a name."""
    age, attempt = _age(_rng(farmer_id, -1), kind), 0
    while True:
        full, short, woman = _name(_rng(farmer_id, attempt), age)
        if taken is None or full not in taken:
            break
        attempt += 1
    if taken is not None:
        taken.add(full)
    return {"id": farmer_id, "name": full, "short": short, "woman": woman, "age": age}


def read_villages(path) -> pd.DataFrame:
    return pd.read_csv(path, comment="#").fillna({"state": "", "district": ""})   # a few places have neither


def nearest_village(lat: float, lon: float, villages: pd.DataFrame) -> dict:
    k = np.cos(np.radians(lat))
    d = np.hypot((villages["lon"].to_numpy() - lon) * 111.32 * k, (villages["lat"].to_numpy() - lat) * 111.32)
    i = int(d.argmin())
    v = villages.iloc[i]
    return {"village": v["name"], "district": v["district"], "state": v["state"], "km": round(float(d[i]), 1),
            "geonameid": int(v["geonameid"])}


def people(holdings: pd.DataFrame, registry: pd.DataFrame, villages: pd.DataFrame) -> dict:
    """Per block: its current holder (name, age, village, since) and, for a block taken over, the former holder.
    holdings: canopy.mobile.farmers holdings (farmer_id, block_id, held_from, held_to). registry: name, lat, lon."""
    h = holdings.copy()
    h["held_from"], h["held_to"] = pd.to_datetime(h["held_from"]), pd.to_datetime(h["held_to"])
    start = h["held_from"].min()
    taken, out = set(), {}
    where = registry.set_index("name")[["lat", "lon"]]
    for b, g in h.sort_values(["block_id", "held_from"]).groupby("block_id", sort=True):
        cur = g[g["held_to"].isna()].iloc[-1]
        took = cur["held_from"] > start
        p = persona(cur["farmer_id"], "took_over" if took else "start", taken)
        p["since"] = cur["held_from"].strftime("%Y-%m-%d") if took else None
        p["prev"] = None
        if took:
            f = g[g["held_to"].notna()].iloc[-1]
            q = persona(f["farmer_id"], "former", taken)
            p["prev"] = {"id": q["id"], "name": q["name"], "short": q["short"], "age": q["age"],
                         "to": f["held_to"].strftime("%Y-%m-%d")}
        if b in where.index:
            p.update(nearest_village(float(where.at[b, "lat"]), float(where.at[b, "lon"]), villages))
        out[b] = p
    return out
