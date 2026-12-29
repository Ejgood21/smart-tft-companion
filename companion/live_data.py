"""Load patch-matched recommendation data from Academy and MetaTFT."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import Event, Lock, Thread
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ACADEMY = "tftacademy.com"
METATFT = "api-hc.metatft.com"
MAX_RESPONSE = 8 * 1024 * 1024
REFRESH_SECONDS = 120
DATA_TTL_SECONDS = 300
RANKS = "CHALLENGER,DIAMOND,EMERALD,GRANDMASTER,MASTER,PLATINUM"
COMP_TIERS = ("S", "A", "B", "X", "C", "D")
AUGMENT_TYPES = frozenset(("ITEMS", "ECON", "COMBAT", "EMBLEM", "HERO"))
DAY_MS = 86_400_000
CACHE_SCHEMA = 1
# Set of the recipe snapshot embedded in carousel.js.
BUNDLED_SET = 18
DATA_ERRORS = (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError, IndexError)


def catalog_cache_path() -> Path:
    if local_app_data := os.environ.get("LOCALAPPDATA"):
        return Path(local_app_data) / "Smart TFT Companion" / "catalog.json"
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return data / "smart-tft-companion" / "catalog.json"


@dataclass(frozen=True)
class Augment:
    id: str
    name: str
    description: str
    stages: tuple[str, ...]
    rarity: int


@dataclass(frozen=True)
class Champion:
    id: str
    name: str
    cost: int


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    kind: str
    recipe: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class AugmentCarry:
    name: str
    role: str
    cost: int
    board_index: int | None


@dataclass(frozen=True)
class LevelUpUnit:
    id: str
    items: tuple[str, ...]
    predecessors: tuple[str, ...]


@dataclass(frozen=True)
class Comp:
    id: str
    slug: str
    name: str
    tier: str
    style: str
    featured: str | None
    listed: tuple[str, ...]
    final_units: frozenset[str] = frozenset()
    item_targets: tuple[str, ...] = ()
    core_units: frozenset[str] = frozenset()
    early_units: frozenset[str] = frozenset()
    gate: tuple[str, str] | None = None
    primary_emblems: frozenset[str] = frozenset()
    flex_emblems: frozenset[str] = frozenset()
    target_holders: tuple[str, ...] = ()
    component_priorities: tuple[str, ...] = ()
    carry: str | None = None
    alt_builds: tuple[tuple[str, tuple[str, ...]], ...] = ()
    damage_type: str | None = None
    augment_carries: tuple[AugmentCarry, ...] = ()
    augment_types: tuple[str, ...] = ()
    level_up_units: tuple[LevelUpUnit, ...] = ()


@dataclass(frozen=True)
class Catalog:
    patch: str
    game_set: int
    augments: tuple[Augment, ...]
    comps: tuple[Comp, ...]
    champions: tuple[Champion, ...] = ()
    items: tuple[Item, ...] = ()
    carousel_snapshot: bytes = b""
    carousel_revision: str | None = None
    augment_tiers: tuple[tuple[str, int, str, str], ...] = ()
    fetched_at: str | None = None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_json(host: str, path: str, **query) -> dict:
    if host not in (ACADEMY, METATFT) or not path.startswith("/") or path.startswith("//"):
        raise ValueError("Unexpected data endpoint")
    url = f"https://{host}{path}" + ("?" + urlencode(query) if query else "")
    request = Request(url, headers={"Accept": "application/json", "Cache-Control": "no-cache",
                                    "User-Agent": "SmartTFTCompanion/6"}, method="GET")
    with build_opener(NoRedirect()).open(request, timeout=6) as response:
        data = response.read(MAX_RESPONSE + 1)
    if len(data) > MAX_RESPONSE:
        raise ValueError("Oversized response")
    result = json.loads(data)
    if not isinstance(result, dict):
        raise ValueError("Unexpected data response")
    return result


def patch_id(patch, revision="") -> str:
    value = f"{patch}{revision or ''}"
    return value.lower() if re.fullmatch(r"[0-9]+\.[0-9]+[a-z]?", value, re.I) else ""


def game_patch(row: dict) -> str:
    value = row["patch"]
    return patch_id(*value) if isinstance(value, list) else patch_id(value)


def numeric_patch(label: str) -> str:
    return label.rstrip("abcdefghijklmnopqrstuvwxyz")


def guide_updated(timestamp) -> int:
    try:
        updated = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return 0
    return int(updated.timestamp() * 1000) if updated.tzinfo is not None else 0


def previous_numeric(label: str) -> str:
    major, minor = numeric_patch(label).split(".")
    return f"{major}.{int(minor) - 1}"


def resolved_patch(payload: dict) -> str:
    resolved = payload.get("resolved_patch") or {}
    return patch_id(resolved.get("patch"), resolved.get("b_patch_version"))


def academy_page_patch(fetch) -> str:
    # Svelte serializes fields as indexes into each node's data array.
    try:
        for node in fetch(ACADEMY, "/tierlist/comps/__data.json")["nodes"]:
            values = (node or {}).get("data")
            root = values[0] if values else None
            ref = root.get("patch") if isinstance(root, dict) else None
            if type(ref) is int and 0 <= ref < len(values) and (label := patch_id(values[ref])):
                return label
    except DATA_ERRORS:
        pass
    return ""


def patch_window(labels: list[tuple[int, str]], base: str, meta_updated: int) -> int:
    oldest = max((day for day, label in labels if label == base), default=0)
    first_other = min((day for day, label in labels if label != base), default=float("inf"))
    first_full_day = min(first_other - 1, oldest)
    return meta_updated // DAY_MS * DAY_MS - (first_full_day - 1) * DAY_MS if first_full_day >= 1 else 0


def verified_patch(game_set: int, guides: list[dict], sources: tuple[dict, ...],
                   overall: dict, items: dict, fetch) -> tuple[str, str]:
    days = [(row["day"], game_patch(row)) for row in overall["games"]
            if row.get("count", 0) > 0 and type(row.get("day")) is int and row["day"] > 0]
    latest_day = min((day for day, _ in days), default=None)
    current = {label for day, label in days if day == latest_day}
    builds = {patch_id(row["patch"], row.get("b_patch_version")) for row in items.get("build_games", ())}
    empty_builds = items.get("builds") == [] and not builds
    overall_patch, items_patch = resolved_patch(overall), resolved_patch(items)
    patch = max(current, default="")
    if overall_patch or items_patch:
        if overall_patch != items_patch:
            raise ValueError("Academy and MetaTFT patches differ")
        patch = overall_patch
    base = numeric_patch(patch)
    prefix = f"{game_set}."
    if not base.startswith(prefix):
        raise ValueError("Academy and MetaTFT patches differ")

    # On rollout day game counts can still include yesterday's patch. Only
    # both endpoints explicitly resolving to the new patch can disambiguate it.
    allowed_days = {base, previous_numeric(base)} if overall_patch else {base}
    current_revision = max((label for label in current if numeric_patch(label) == base), default="")
    builds_match = empty_builds or ({numeric_patch(label) for label in builds} == {base} and max(builds) == patch)
    if ({numeric_patch(label) for label in current} - allowed_days
            or (current_revision and current_revision != patch) or not builds_match):
        raise ValueError("Academy and MetaTFT patches differ")

    academy = {label for row in (*sources, *guides) if (label := patch_id(row.get("patch"))).startswith(prefix)}
    if not academy and (label := academy_page_patch(fetch)).startswith(prefix):
        academy.add(label)
    labels = [(day, numeric_patch(label)) for day, label in days]
    meta_updated = overall.get("updated", 0)
    academy_updated = max(guide_updated(sources[0].get("lastUpdated")),
                          max((guide_updated(g.get("updated")) for g in guides), default=0))

    if academy:
        academy_bases = {numeric_patch(label) for label in academy}
        if academy_bases == {base}:
            return patch, patch
        if academy_bases != {previous_numeric(base)}:
            raise ValueError("Academy and MetaTFT patches differ")
        old = next(iter(academy_bases))
        # An older numeric patch in the history gives a bounded start for the
        # Academy patch. A truncated history alone cannot prove staleness.
        older = [(day, label) for day, label in labels if label and label not in (base, old)]
        if older:
            window = patch_window([(day, label) for day, label in labels if label != base], old, meta_updated)
            if window and academy_updated and academy_updated < window:
                raise ValueError("Academy guides are stale")
        return patch, max(academy)

    # If Academy supplies no current-set label, keep the full-day window check.
    window = patch_window(labels, base, meta_updated)
    if not (0 < window <= academy_updated <= meta_updated):
        raise ValueError("Academy and MetaTFT patches could not be matched")
    return patch, patch


def augment_id(row) -> str | None:
    if isinstance(row, dict) and not row.get("disabled") and isinstance(row.get("apiName"), str):
        return row["apiName"]
    return None


# The v1 item pivot profile reads these tags from the verified Academy catalog.
ITEM_ROLE_TAGS = {"ad": "AD", "ap": "AP", "tank": "tank"}
ITEM_ROLE_TEXT = {
    "mana": r"\bmana\b", "sustain": r"\b(?:heal(?:s|ing)?|omnivamp)\b",
    "attack speed": r"\battack speed\b", "crit": r"\bcrit(?:ical)?\b",
    "armor": r"\barmor\b", "magic defense": r"\bmagic resist\b",
    "survival": r"\b(?:shield|non-lethal|immunity)\b", "sunder": r"\bsunder\b",
    "shred": r"\bshred\b", "anti-heal": r"\bwound\b", "scaling": r"\bstack(?:s|ing)?\b",
}


def item_roles(row: dict) -> tuple[str, ...]:
    tags = [ITEM_ROLE_TAGS[tag] for tag in row.get("filterType") or () if tag in ITEM_ROLE_TAGS]
    description = row.get("description") or ""
    tags.extend(label for label, pattern in ITEM_ROLE_TEXT.items() if re.search(pattern, description, re.I))
    return tuple(dict.fromkeys(tags))


def guide_targets(guide: dict, items: tuple[Item, ...]) -> tuple[tuple[str, str], ...]:
    """Apply the guide's Item Priority order to the actual lineup, one copy at a time."""
    recipes = {item.id: item.recipe for item in items if item.kind != "components"}
    components = {item.id for item in items if item.kind == "components"}
    carry = (guide.get("mainChampion") or {}).get("apiName")
    units = sorted(guide["finalComp"], key=lambda unit: unit.get("apiName") != carry)
    available = [(ident, unit.get("apiName", "")) for unit in units for ident in unit.get("items") or ()
                 if ident in recipes]
    priorities = [row.get("apiName") for row in guide.get("carousel") or ()]
    chosen = {}
    for index, ident in enumerate(priorities):
        entry = next((row for row in available if row[0] == ident), None)
        if entry:
            chosen[index] = entry
            available.remove(entry)

    ordered = []
    if not any(ident in recipes for ident in priorities):
        for unit in guide.get("earlyComp") or ():
            for ident in unit.get("items") or ():
                entry = next((row for row in available if row[0] == ident), None)
                if entry:
                    ordered.append(entry)
                    available.remove(entry)
    for index, ident in enumerate(priorities):
        if index in chosen:
            ordered.append(chosen[index])
        elif ident in components:
            match = next((target for target in available if ident in recipes[target[0]]), None)
            if match:
                ordered.append(match)
                available.remove(match)
    return tuple(ordered + available)


def item_order(guide: dict, items: tuple[Item, ...]) -> tuple[str, ...]:
    return tuple(item for item, _ in guide_targets(guide, items))


def carry_damage_type(carry: str | None, units: list[dict], roles: dict[str, str]) -> str | None:
    """Use the guide's main champion and other itemized damage carries."""
    relevant = {unit.get("apiName") for unit in units if len(unit.get("items") or ()) >= 2
                and not roles.get(unit.get("apiName"), "").endswith(" tank")}
    if carry:
        relevant.add(carry)
    damage_by_role = {"magic": "AP", "attack": "AD"}
    damage = {damage_by_role.get(roles.get(ident, "").partition(" ")[0]) for ident in relevant}
    return next(iter(damage)) if len(damage) == 1 else None


def comp_from_guide(guide: dict, items: tuple[Item, ...], roles: dict[str, str], champion_assets: dict[str, dict]) -> Comp:
    units = guide["finalComp"]
    final = frozenset(u["apiName"] for u in units if isinstance(u.get("apiName"), str))
    carry = (guide.get("mainChampion") or {}).get("apiName")
    augment_carries = tuple(AugmentCarry(asset["name"], roles.get(unit["apiName"], ""), asset["cost"], unit.get("boardIndex"))
                            for unit in units if unit.get("items") or carry == unit.get("apiName")
                            if (asset := champion_assets.get(unit.get("apiName"))))
    core = frozenset(u["apiName"] for u in units if u.get("apiName") in final
                     and (u["apiName"] == carry or len(u.get("items") or ()) >= 2))
    by_id = {item.id: item for item in items}
    emblems = {item.id for item in items if item.kind == "emblems"}
    targets = guide_targets(guide, items)
    featured_item = (guide.get("mainItem") or {}).get("apiName")
    featured_augment = augment_id(guide.get("mainAugment"))
    primary = {ident for unit in units for ident in unit.get("items") or () if ident in emblems}
    if featured_item in emblems:
        primary.add(featured_item)
    flex = set()
    base = {ident for unit in units for ident in unit.get("items") or () if ident in emblems}
    for alt in guide.get("altBuilds") or ():
        if alt.get("apiName") in final:
            alternatives = set(alt.get("items") or ()) & emblems
            (primary if len(alternatives) == 1 else flex).update(alternatives)
    raw_gate = guide.get("gatedBy") or {}
    gate = None
    if raw_gate.get("type") in ("augment", "item", "emblem") and isinstance(raw_gate.get("id"), str):
        gate = raw_gate["type"], raw_gate["id"]
    elif guide["tier"] == "X":
        if featured_augment:
            gate = "augment", featured_augment
        elif featured_item in by_id and by_id[featured_item].kind != "components":
            gate = ("emblem" if featured_item in emblems else "item"), featured_item
        elif len(base) == 1:
            gate = "emblem", next(iter(base))
    preferences = tuple(row["apiName"] for row in guide.get("carousel") or ()
                        if row.get("apiName") in by_id and by_id[row["apiName"]].kind == "components")
    level_up = tuple(LevelUpUnit(row["apiName"], tuple(ident for ident in row.get("items") or () if ident in by_id),
                                tuple(value for value in row.get("predecessors") or () if isinstance(value, str)))
                     for row in guide.get("levelUpUnits") or () if isinstance(row.get("apiName"), str))
    return Comp(str(guide["id"]), guide.get("compSlug") or "", guide["title"], guide["tier"], guide.get("style") or "",
                featured_augment, tuple(filter(None, map(augment_id, guide.get("augments") or ()))), final,
                tuple(ident for ident, _ in targets), core,
                frozenset(u["apiName"] for u in guide.get("earlyComp") or () if isinstance(u.get("apiName"), str)),
                gate, frozenset(primary), frozenset(flex - primary), tuple(holder for _, holder in targets), preferences,
                carry, tuple((row["apiName"], tuple(ident for ident in row.get("items") or () if ident in by_id))
                             for row in guide.get("altBuilds") or () if row.get("apiName") in final),
                carry_damage_type(carry, units, roles), augment_carries,
                augment_types=tuple(kind for kind in guide.get("augmentTypes") or ()
                                    if isinstance(kind, str) and kind in AUGMENT_TYPES), level_up_units=level_up)


def academy_augment_tiers(fetch, game_set: int) -> tuple[tuple[str, int, str, str], ...]:
    try:
        rows = fetch(ACADEMY, "/api/tierlist/augments", set=game_set)["augments_tierlists"]
        grades = {}
        for row in sorted(rows, key=lambda row: row.get("updated") or ""):
            stage, rarity = row.get("stage"), row.get("augmenttier")
            if row.get("set") != game_set or stage not in ("2-1", "3-2", "4-2", "All") or rarity not in (1, 2, 3):
                continue
            for letter in "SABC":
                for ident in row["tier"].get(letter, ()):
                    if isinstance(ident, str):
                        grades[stage, rarity, ident] = letter
        return tuple((*key, letter) for key, letter in grades.items())
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return ()


def academy_item_tiers(fetch, game_set: int) -> dict[tuple[str, str], str]:
    """Read the newest Academy tierlist for each item category in this set."""
    try:
        rows = fetch(ACADEMY, "/api/tierlist/items", set=game_set)["items_tierlists"]
        latest = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            kind = row.get("type")
            if (row.get("set") != game_set or row.get("disabled") or
                    kind not in ("radiants", "ornns", "craftables", "emblems") or not isinstance(row.get("tier"), dict)):
                continue
            published = guide_updated(row.get("updated"))
            if published > latest.get(kind, (0, {}))[0]:
                latest[kind] = published, row["tier"]
        grades = {}
        for kind, (_, tiers) in latest.items():
            for letter in "SABCD":
                items = tiers.get(letter)
                if isinstance(items, list):
                    for ident in items:
                        if isinstance(ident, str) and ident and ident != "TFT_Emblem_CHANGEME":
                            grades[kind, ident] = letter
        return grades
    except DATA_ERRORS:
        return {}


def academy_traits(fetch, game_set: int) -> list[dict]:
    try:
        assets = fetch(ACADEMY, "/api/assets/traits", set=game_set)
        traits = []
        fields = ("id", "apiName", "name")
        for trait in assets["traits"]:
            if not isinstance(trait, dict) or trait.get("set") != game_set or trait.get("disabled"):
                continue
            if not all(isinstance(trait.get(field), str) and trait[field].strip() for field in fields):
                continue
            row = {field: trait[field] for field in fields}
            breakpoints = trait.get("breakpoints")
            if isinstance(breakpoints, list):
                row["breakpoints"] = sorted({n for n in breakpoints if type(n) is int and n > 0})
            traits.append(row)
        return traits
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return []


def load_catalog(fetch=get_json) -> Catalog:
    guide_data = fetch(ACADEMY, "/api/tierlist/comps")
    public = [g for g in guide_data["guides"] if g.get("isPublic") and isinstance(g.get("finalComp"), list)
              and type(g.get("set")) is int and g["set"] > 0]
    game_set = max((g["set"] for g in public), default=0)
    guides = [g for g in public if g["set"] == game_set]
    unit = next((main["apiName"] for g in guides if (main := g.get("mainChampion"))
                 and main.get("apiName") and main.get("cost", 0) > 0), None)
    if not unit:
        raise ValueError("No Academy guide with a playable champion")
    filters = dict(unit=unit, patch="current", queue=1100, days=3, rank=RANKS, permit_filter_adjustment="true")
    with ThreadPoolExecutor(max_workers=8) as pool:
        assets = pool.submit(fetch, ACADEMY, "/api/assets/augments", set=game_set)
        champion_assets = pool.submit(fetch, ACADEMY, "/api/assets/champions", set=game_set)
        item_assets = pool.submit(fetch, ACADEMY, "/api/assets/items", set=game_set)
        meta_overall = pool.submit(fetch, METATFT, "/tft-stat-api/unit_detail_overall", **filters)
        meta_items = pool.submit(fetch, METATFT, "/tft-stat-api/unit_detail_items", **filters, num_items=3)
        tiers = pool.submit(academy_augment_tiers, fetch, game_set)
        item_tiers = pool.submit(academy_item_tiers, fetch, game_set)
        trait_assets = pool.submit(academy_traits, fetch, game_set)
        augments_data, champion_data, item_data = assets.result(), champion_assets.result(), item_assets.result()
        overall, items = meta_overall.result(), meta_items.result()
        augment_tiers = tiers.result()
        item_grades = item_tiers.result()
        traits = trait_assets.result()

    if any(m.get("unit") != unit or m.get("tft_set") != f"TFTSet{game_set}" for m in (overall, items)):
        raise ValueError("Academy and MetaTFT sets differ")
    patch, academy_patch = verified_patch(game_set, guides, (guide_data, augments_data, champion_data, item_data),
                                          overall, items, fetch)
    graded_items = []
    for item in item_data["items"]:
        grade = item_grades.get((item.get("type"), item.get("apiName")))
        graded_items.append({**item, "academyTier": grade} if grade else item)
    snapshot = {
        "patch": patch, "set": game_set, "guides": guides, "champions": champion_data["champions"],
        "items": graded_items, "augments": augments_data["augments"], "traits": traits,
        "sourceUpdated": max((str(g.get("updated") or "") for g in guides), default=""),
    }
    if academy_patch != patch:
        snapshot["academyPatch"] = academy_patch
    return catalog_from_snapshot(snapshot, augment_tiers)


def catalog_from_snapshot(data: dict, augment_tiers: tuple[tuple[str, int, str, str], ...]) -> Catalog:
    patch, game_set = data["patch"], data["set"]
    if type(game_set) is not int or not patch_id(patch).startswith(f"{game_set}."):
        raise ValueError("Invalid catalog version")
    if "academyPatch" in data and numeric_patch(patch_id(data["academyPatch"])) != previous_numeric(patch):
        raise ValueError("Invalid Academy patch")
    guides, assets, unit_assets, item_rows = data["guides"], data["augments"], data["champions"], data["items"]
    if any(g.get("set") != game_set or not g.get("isPublic") for g in guides):
        raise ValueError("Invalid catalog guides")
    if any(a.get("set", game_set) != game_set for a in (*assets, *unit_assets, *item_rows)):
        raise ValueError("Academy returned mixed-set assets")
    components = {row["apiName"] for row in item_rows if not row.get("disabled") and row.get("type") == "components"}
    items = tuple(
        Item(row["apiName"], row["name"], row["type"], tuple(recipe)
             if row["type"] in ("craftables", "emblems") and len(recipe) == 2 and all(p in components for p in recipe) else (),
             item_roles(row))
        for row in item_rows for recipe in (row.get("composition") or (),)
        if not row.get("disabled") and row.get("apiName") and row.get("name") and row.get("type")
    )
    augments = tuple(
        Augment(a["apiName"], a["name"].strip(), a.get("description") or "",
                tuple(a.get("stages") or ()), a["tier"])
        for a in assets if augment_id(a) and isinstance(a.get("name"), str) and a["name"].strip()
        and a.get("tier") in (1, 2, 3)
    )
    roles = {c["apiName"]: c["role"].strip().casefold() for c in unit_assets
             if not c.get("disabled") and isinstance(c.get("apiName"), str) and isinstance(c.get("role"), str)}
    champions = tuple(dict.fromkeys(
        Champion(c["apiName"], c["name"].strip(), c["cost"])
        for c in unit_assets if not c.get("disabled") and isinstance(c.get("apiName"), str) and c["apiName"]
        and isinstance(c.get("name"), str) and c["name"].strip()
        and type(c.get("cost")) is int and 1 <= c["cost"] <= 5
    ))
    champion_assets = {c.id: {"name": c.name, "cost": c.cost} for c in champions}
    comps = tuple(comp_from_guide(g, items, roles, champion_assets)
                  for g in guides if g.get("id") and g.get("title") and g.get("tier") in COMP_TIERS)
    if not augments or not comps or not champions or not components or not any(item.recipe for item in items):
        raise ValueError("Empty Academy catalog")
    # Canonical order makes unchanged source objects compare identically.
    snapshot = json.dumps(data, separators=(",", ":"), allow_nan=False, sort_keys=True).encode()
    return Catalog(patch, game_set, augments, comps, champions, items, snapshot, sha256(snapshot).hexdigest()[:16], augment_tiers)


def load_saved_catalog(path: Path) -> Catalog | None:
    try:
        data = json.loads(path.read_bytes())
        if type(data["schemaVersion"]) is not int or data["schemaVersion"] != CACHE_SCHEMA:
            return None
        if not guide_updated(data["fetchedAt"]) or data["snapshot"]["set"] < BUNDLED_SET:
            return None
        tiers = []
        for stage, rarity, ident, tier in data["augmentTiers"]:
            if (stage not in ("All", "2-1", "3-2", "4-2") or rarity not in (1, 2, 3)
                    or not isinstance(ident, str) or tier not in ("S", "A", "B", "C")):
                raise ValueError("Invalid augment tier")
            tiers.append((stage, rarity, ident, tier))
        catalog = catalog_from_snapshot(data["snapshot"], tuple(tiers))
        return replace(catalog, fetched_at=data["fetchedAt"])
    except DATA_ERRORS:
        return None


def save_catalog(path: Path, catalog: Catalog) -> Catalog:
    fetched_at = datetime.now(timezone.utc).isoformat()
    record = dict(schemaVersion=CACHE_SCHEMA, fetchedAt=fetched_at, snapshot=json.loads(catalog.carousel_snapshot),
                  augmentTiers=catalog.augment_tiers)
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as file:
            tmp = Path(file.name)
            file.write(json.dumps(record, separators=(",", ":"), allow_nan=False, sort_keys=True).encode())
            file.flush()
            os.fsync(file.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    return replace(catalog, fetched_at=fetched_at)


class LiveCatalog:
    """Publish live data and retain the last successfully saved catalog."""

    def __init__(self, load=load_catalog, clock=perf_counter, cache_path: Path | None = None) -> None:
        self._load = load
        self._clock = clock
        self._cache_path = cache_path
        self._saved = load_saved_catalog(cache_path) if cache_path is not None else None
        self._lock = Lock()
        self._catalog = None
        self._loaded_at = None
        self._status = "loading"
        self._revision = 0
        self.stop = Event()
        self.thread = Thread(target=self._run, daemon=True)

    def read(self) -> tuple[Catalog | None, str]:
        with self._lock:
            if self._loaded_at is not None and self._clock() - self._loaded_at < DATA_TTL_SECONDS:
                return self._catalog, "live"
            if self._saved is not None and self._saved.game_set >= BUNDLED_SET:
                return self._saved, "saved"
            return None, "unavailable" if self._loaded_at is not None else self._status

    def refresh(self) -> None:
        with self._lock:
            revision = self._revision
        try:
            catalog = self._load()
        except DATA_ERRORS:
            catalog = None
        with self._lock:
            if revision != self._revision:
                return
            if catalog and self._cache_path is not None and (self._saved is None
                    or catalog.carousel_snapshot != self._saved.carousel_snapshot
                    or catalog.augment_tiers != self._saved.augment_tiers):
                try:
                    self._saved = save_catalog(self._cache_path, catalog)
                except (OSError, ValueError, TypeError):
                    pass
            self._catalog = catalog
            self._loaded_at = self._clock() if catalog else None
            self._status = "live" if catalog else "unavailable"

    def refresh_now(self) -> None:
        with self._lock:
            self._revision += 1
            self._catalog, self._loaded_at, self._status = None, None, "loading"
        Thread(target=self.refresh, daemon=True).start()

    def _run(self) -> None:
        while not self.stop.is_set():
            self.refresh()
            if self.stop.wait(REFRESH_SECONDS):
                break
