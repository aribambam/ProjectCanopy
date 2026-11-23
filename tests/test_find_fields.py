"""Find fields here (canopy.reports.find_fields, /api/find-fields), 2026-11-23.

Asserts: (a) around a field in a production block, paddy fields are found from the images on disk; (b) no image from
the E4 seal date on is opened; (c) found fields that repeat a stored outline are left out of the answer; (d) a point
with no images on file finds nothing, and a point off the plain is refused."""

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import shape

from canopy.evaluation.fields import field_catalogue
from canopy.reports import api
from canopy.reports import find_fields as FF

needs = pytest.mark.skipif(not (FF.OUT / "tiles" / "t010_028").exists(), reason="Sentinel-2 tiles not on disk")
client = TestClient(api.app)
F = field_catalogue()["mada_0002__s7"]


@needs
def test_fields_are_found_from_images_before_the_seal_only(monkeypatch):
    opened, real = [], np.load
    monkeypatch.setattr(np, "load", lambda p, *a, **k: (opened.append(Path(p).stem), real(p, *a, **k))[1])
    FF.segment_tile.cache_clear()
    r = FF.find_fields(F["lat"], F["lon"])
    assert r["tile"] == "t010_028" and len(r["features"]) >= 5
    assert opened and max(opened) < FF.SEAL_DAY and r["days"] == len(opened)
    assert all(f["properties"]["metres"] <= FF.RADIUS_M and f["properties"]["area_ha"] >= 0.2 for f in r["features"])


@needs
def test_the_answer_leaves_out_fields_already_outlined():
    r = client.get("/api/find-fields", params={"lat": F["lat"], "lon": F["lon"]}).json()
    stored = [shape(v["geometry"]) for v in field_catalogue().values()
              if abs(v["lat"] - F["lat"]) < 0.01 and abs(v["lon"] - F["lon"]) < 0.01]
    for f in r["features"]:
        g = shape(f["geometry"])
        assert all(g.intersection(s).area / g.union(s).area < api.SAME_FIELD_IOU for s in stored)
    assert r["repeats_stored"] >= 1


def test_no_images_no_fields_and_off_the_plain_refused():
    assert client.get("/api/find-fields", params={"lat": 5.92, "lon": 100.15}).json()["tile"] is None
    assert client.get("/api/find-fields", params={"lat": 3.1, "lon": 101.7}).status_code == 422
