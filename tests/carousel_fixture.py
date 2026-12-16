"""Live-format Academy data for deterministic Carousel parity checks."""
import json
from pathlib import Path

from companion.live_data import load_catalog
from test_augments import source_fixture

FIXTURES = Path(__file__).with_name("fixtures")
PARITY = json.loads((FIXTURES / "carousel_parity.json").read_text(encoding="utf-8"))
# Include 2-1 for the incident replay. Live data still controls offer eligibility.
CYBERNETIC_IMPLANTS = {
    "apiName": "DA_CyberneticImplants_Gold", "name": "Cybernetic Implants", "set": 19,
    "description": "Your champions holding an item gain 100 Health and 15% Attack Damage. Gain a B.F. Sword.",
    "stages": ["2-1", "3-2", "4-2"], "tier": 2,
}


def carousel_source(game_set=18):
    source = source_fixture()
    source["/api/tierlist/comps"]["guides"] = [
        dict(row, set=game_set, compSlug=row["id"], isPublic=True,
             mainChampion={"apiName": row["main"], "cost": 4}, mainAugment={"apiName": row["augment"]})
        for row in PARITY["guides"]
    ]
    source["/api/assets/champions"]["champions"] = PARITY["champions"]
    source["/api/assets/items"]["items"] = json.loads((FIXTURES / "item_bench_catalog.json").read_text())["items"]
    for kind in ("champions", "items", "augments"):
        assets = source[f"/api/assets/{kind}"]
        assets[kind] = [dict(row, set=game_set) for row in assets[kind]]
    for path in ("/tft-stat-api/unit_detail_overall", "/tft-stat-api/unit_detail_items"):
        source[path].update(unit=PARITY["guides"][0]["main"], tft_set=f"TFTSet{game_set}")
    return source


def carousel_catalog():
    source = carousel_source()
    return load_catalog(lambda host, path, **query: source[path])


def b_patch_source():
    source = carousel_source(19)
    guides = source["/api/tierlist/comps"]
    del guides["patch"]
    guides["lastUpdated"] = "2026-12-02T15:00:00Z"
    overall = source["/tft-stat-api/unit_detail_overall"]
    overall.update(updated=1796324400000, games=[
        {"day": 1, "count": 85, "patch": ["19.1", ""]},
        {"day": 1, "count": 120, "patch": ["19.1", "b"]},
        {"day": 2, "count": 200, "patch": ["19.1", ""]},
        {"day": 3, "count": 200, "patch": ["19.1", ""]},
        {"day": 4, "count": 200, "patch": ["18.7", ""]},
    ], levels=[{"lvl_items": [2, 3], "places": [100] * 8}])
    source["/tft-stat-api/unit_detail_items"].update(
        updated=overall["updated"], build_games=[{"patch": "19.1", "b_patch_version": "b"}],
        items=[{"places": [60] * 8}],
        builds=[{"places": [40, 20, 0, 0, 0, 0, 0, 0],
                 "buildNames": "DA_RabadonsDeathcap|DA_JeweledGauntlet|DA_SpearOfShojin"}],
    )
    return source


def patch_day_source():
    source = b_patch_source()
    source["/tierlist/comps/__data.json"] = {"nodes": [{"data": [{"patch": 1}, "19.1c"]}]}
    guide_data = source["/api/tierlist/comps"]
    guide_data["lastUpdated"] = "2026-12-15T21:30:00Z"
    resolved = {"patch": "19.2", "b_patch_version": ""}
    updated = 1797384210640
    source["/tft-stat-api/unit_detail_overall"].update(updated=updated, resolved_patch=resolved, games=[
        {"day": 1, "count": 2128, "patch": ["19.1", "c"]},
        {"day": 1, "count": 1040, "patch": ["19.2", ""]},
        {"day": 2, "count": 10000, "patch": ["19.1", "c"]},
        {"day": 2, "count": 4000, "patch": ["19.2", ""]},
        {"day": 4, "count": 10000, "patch": ["19.0", ""]},
    ])
    source["/tft-stat-api/unit_detail_items"].update(
        updated=updated, resolved_patch=resolved, build_games=[{"patch": "19.2", "b_patch_version": ""}])
    return source
