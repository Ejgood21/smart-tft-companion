"""Live-format Academy data for deterministic Carousel parity checks."""
import json
from pathlib import Path

from companion.live_data import load_catalog
from test_augments import source_fixture

FIXTURES = Path(__file__).with_name("fixtures")
PARITY = json.loads((FIXTURES / "carousel_parity.json").read_text(encoding="utf-8"))


def carousel_catalog():
    source = source_fixture()
    source["/api/tierlist/comps"]["guides"] = [
        dict(row, set=18, compSlug=row["id"], isPublic=True,
             mainChampion={"apiName": row["main"], "cost": 4}, mainAugment={"apiName": row["augment"]})
        for row in PARITY["guides"]
    ]
    source["/api/assets/champions"]["champions"] = PARITY["champions"]
    source["/api/assets/items"]["items"] = json.loads((FIXTURES / "item_bench_catalog.json").read_text())["items"]
    for path in ("/tft-stat-api/unit_detail_overall", "/tft-stat-api/unit_detail_items"):
        source[path]["unit"] = PARITY["guides"][0]["main"]
    return load_catalog(lambda host, path, **query: source[path])
