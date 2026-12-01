"""Roster observations, copy progress, and native traits for the captured board."""

from collections import Counter, defaultdict
from dataclasses import dataclass

from .live_data import Catalog, Champion, Comp

BOARD_SLOTS = 28
BENCH_SLOTS = 9
COPIES_BY_STAR = (0, 1, 3, 9)


@dataclass(frozen=True)
class UnitSlot:
    champion: Champion | None = None
    stars: int | None = None
    confidence: float = 0.0
    occupied: bool = False


@dataclass(frozen=True)
class RosterReading:
    patch: str
    slots: tuple[UnitSlot, ...]


@dataclass(frozen=True)
class OwnedUnit:
    champion: Champion
    copies: int
    slots: tuple[tuple[int, int], ...]

    @property
    def board_stars(self) -> int:
        return max((stars for index, stars in self.slots if index < BOARD_SLOTS), default=0)

    @property
    def next_upgrade(self) -> tuple[int, int] | None:
        stars = max(stars for _, stars in self.slots)
        return (stars + 1, max(1, COPIES_BY_STAR[stars + 1] - self.copies)) if stars < 3 else None


def owned_units(reading: RosterReading | None, catalog: Catalog | None) -> dict[str, OwnedUnit]:
    if catalog is None or reading is None or reading.patch != catalog.patch:
        return {}
    champions = {c.id: c for c in catalog.champions}
    slots = defaultdict(list)
    for index, slot in enumerate(reading.slots):
        if slot.champion is not None and slot.stars in (1, 2, 3) and champions.get(slot.champion.id) == slot.champion:
            slots[slot.champion.id].append((index, slot.stars))
    return {ident: OwnedUnit(champions[ident], sum(COPIES_BY_STAR[stars] for _, stars in cells), tuple(cells))
            for ident, cells in slots.items()}


def native_traits(units: dict[str, OwnedUnit], catalog: Catalog) -> dict:
    counts = Counter()
    for unit in units.values():
        if unit.board_stars:
            counts.update(dict(unit.champion.traits))
    entries = []
    for trait in catalog.traits:
        if count := counts[trait.id]:
            entries.append({"name": trait.name, "count": count, "active": any(b <= count for b in trait.breakpoints),
                            "nextBreakpoint": next((b for b in trait.breakpoints if b > count), None)})
    return {"status": "observed" if entries else "unread",
            "counts": sorted(entries, key=lambda entry: (not entry["active"], -entry["count"], entry["name"]))}


def roster_state(reading: RosterReading | None, retained: RosterReading | None, catalog: Catalog | None,
                 comp: Comp | None, current: dict[str, OwnedUnit]) -> dict:
    if catalog is None:
        return {"status": "unavailable", "comp": None, "units": [], "slots": [],
                "traits": {"status": "unavailable", "counts": []}}
    if reading is None or reading.patch != catalog.patch:
        reading = retained if retained and retained.patch == catalog.patch else None
        units = owned_units(reading, catalog)
        status = "stale" if reading is not None else "idle"
    else:
        units = current
        status = "partial" if units else "unread"

    known_slots = {index: (unit.champion, stars) for unit in units.values() for index, stars in unit.slots}
    slots = []
    if reading is not None:
        for index, slot in enumerate(reading.slots):
            champion, stars = known_slots.get(index, (None, None))
            slots.append({
                "area": "board" if index < BOARD_SLOTS else "bench", "slot": 1 + (
                    index if index < BOARD_SLOTS else index - BOARD_SLOTS),
                "occupied": True if slot.occupied else None, "name": champion.name if champion else None,
                "stars": stars, "visibleStars": slot.stars if slot.occupied else None,
                "confidence": round(slot.confidence, 3), "fresh": status != "stale" and champion is not None,
            })

    rows = []
    for unit in sorted(units.values(), key=lambda unit: (not unit.board_stars, unit.champion.name.casefold())):
        progress = unit.next_upgrade
        rows.append({
            "name": unit.champion.name, "copies": unit.copies, "stars": max(stars for _, stars in unit.slots),
            "board": [stars for index, stars in unit.slots if index < BOARD_SLOTS],
            "bench": [stars for index, stars in unit.slots if index >= BOARD_SLOTS],
            "nextUpgrade": {"stars": progress[0], "copiesNeeded": progress[1]} if progress else None,
            "fresh": status != "stale",
        })
    traits = native_traits(units, catalog)
    if status == "stale":
        traits["status"] = "stale"
    return {"status": status, "comp": {"name": comp.name, "tier": comp.tier} if comp else None,
            "units": rows, "slots": slots, "traits": traits}
