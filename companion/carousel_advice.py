"""Allocate observed components and port v1's carousel priorities."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .comp_recommendation import MatchEvidence, round_number
from .equipped_inventory import allocate_recipe
from .live_data import Catalog, Comp, Item
from .state import FRESH_SECONDS

COMPONENT_ORDER = tuple("DA_Component_" + short for short in (
    "BFSword", "RecurveBow", "NeedlesslyLargeRod", "TearOfTheGoddess", "ChainVest",
    "NegatronCloak", "GiantsBelt", "SparringGloves", "Spatula", "FryingPan",
))
BAG_COMPONENTS = frozenset(COMPONENT_ORDER[:8])
PVE_OPENER = ("1-2", "1-3", "1-4")
# Count only standard component carousels and PvE rounds before completed-item drafts.
COMPONENT_CHANCES = tuple((stage, round_) for stage in (2, 3, 4) for round_ in (4, 7))


class OpenerLoot:
    """Observational opener-only bag history. Later PvE lacks item provenance."""

    def __init__(self) -> None:
        self.counts = Counter()
        self._previous: tuple[str, float, Counter] | None = None
        self._eligible = False
        self._complete = False
        self._observed_rounds: set[str] = set()

    def record(self, stage: str | None, timestamp: float, inventory: tuple[tuple[str, int], ...] | None) -> None:
        if self._complete or stage is None:
            return
        if stage not in ("1-1", *PVE_OPENER):
            if self._eligible and self._previous is not None:
                self._complete = (stage == "2-1" and set(PVE_OPENER) <= self._observed_rounds
                                  and 0 < timestamp - self._previous[1] < 2 * FRESH_SECONDS)
                self._eligible = self._complete
            return
        if inventory is None:
            return
        current = Counter(dict(inventory))
        if self._previous is None:
            self._eligible = stage == "1-1" and not current
        elif self._eligible:
            before_stage, before_time, previous = self._previous
            valid = (round_number(stage) >= round_number(before_stage)
                     and 0 < timestamp - before_time < 2 * FRESH_SECONDS
                     and not (previous - current))
            if not valid:
                self._eligible = False
            elif stage in PVE_OPENER and stage == before_stage:
                self.counts.update({ident: count for ident, count in (current - previous).items() if ident in BAG_COMPONENTS})
            elif current - previous:
                # A gain spanning a round change cannot be attributed to a PvE window.
                self._eligible = False
        self._observed_rounds.add(stage)
        self._previous = (stage, timestamp, current)

    def snapshot(self) -> tuple[tuple[str, int], ...]:
        return tuple(sorted(self.counts.items())) if self._complete else ()


@dataclass(frozen=True)
class Candidate:
    item: str | None
    champion: str | None
    x: float
    y: float


@dataclass(frozen=True)
class CarouselReading:
    patch: str
    stage: str
    candidates: tuple[Candidate, ...]


RING_FRESH_SECONDS = .85


def target_rows(comp: Comp, index: dict[str, Item]) -> tuple[tuple[int, Item, str], ...]:
    holders = comp.target_holders
    return tuple((rank, index[ident], holders[rank] if rank < len(holders) else "")
                 for rank, ident in enumerate(comp.item_targets) if ident in index and index[ident].recipe)


def allocation(targets, counts, equipped=()):
    pool = Counter(dict(counts))
    attached = Counter(dict(equipped))
    missing = defaultdict(list)
    finished = set()
    for rank, item, holder in targets:
        parts = allocate_recipe(item.recipe, pool, attached)
        for ident in parts:
            missing[ident].append((rank, item, holder))
        if not parts:
            finished.add(rank)
    return missing, finished


def odds_reach(stage: str | None) -> int:
    """Bound how far ahead we can shop while the observed bag is still current."""
    position = round_number(stage)
    # OpenerLoot cannot attribute later PvE drops. Once the next PvE
    # round begins, the opener's undrawn components are no longer known.
    if position is None or not (2, 1) <= position < (2, 7):
        return 0
    return max(0, sum(round_ > position for round_ in COMPONENT_CHANCES) - 3)


@lru_cache(maxsize=32)
def component_priority(catalog: Catalog, comp: Comp, counts: tuple[tuple[str, int], ...],
                       bag: tuple[tuple[str, int], ...], stage: str | None,
                       equipped: tuple[tuple[str, int], ...] = (), pins: tuple[str, ...] = ()) -> tuple[dict, ...]:
    index = {item.id: item for item in catalog.items}
    targets = target_rows(comp, index)
    missing, base_finish = allocation(targets, counts, equipped)
    preference = {ident: n for n, ident in reversed(tuple(enumerate(comp.component_priorities)))}
    reach = odds_reach(stage)
    draws = dict(bag) if reach else {}
    order = {ident: n for n, ident in enumerate(COMPONENT_ORDER)}
    pool = Counter(dict(counts))
    rows = []
    for ident in COMPONENT_ORDER:
        if ident not in index or (ident not in BAG_COMPONENTS and ident not in missing):
            continue
        need = missing.get(ident, ())
        finishes = []
        if need:
            after = pool.copy()
            after[ident] += 1
            _, finished = allocation(targets, tuple(after.items()), equipped)
            finishes = list(dict.fromkeys(item.name for rank, item, _ in targets if rank in finished - base_finish))
        rows.append({"id": ident, "name": index[ident].name, "needed": len(need), "finishes": finishes,
                     "rank": need[0][0] if need else None, "pveDrops": draws.get(ident, 0)})

    rows.sort(key=lambda row: (
        row["rank"] if row["rank"] is not None else len(comp.item_targets),
        preference.get(row["id"], len(comp.component_priorities)) if row["needed"] else 0,
        -min(2, row["pveDrops"]) if row["needed"] else 0, -row["needed"], row["id"] not in pins, order[row["id"]],
    ))
    if not rows:
        return ()
    first = rows[0]
    # Defer at most one component. The head of the queue must be one known
    # undrawn component short and the later component must have dropped.
    if reach and first["rank"] == 0 and first["id"] in BAG_COMPONENTS and not first["pveDrops"]:
        first_slots = sum(rank == 0 for needs in missing.values() for rank, _, _ in needs)
        if first_slots == 1:
            later = next((row for row in rows[1:] if row["rank"] is not None
                          and 0 < row["rank"] <= reach and row["pveDrops"] > 0), None)
            if later:
                rows.remove(later)
                rows.insert(0, {**later, "oddsReason": f"{first['name']} hasn’t dropped yet and has more chances in later rounds."})
    return tuple(rows)


def carousel_state(catalog: Catalog | None, comp: Comp | None, reading: CarouselReading | None,
                   evidence: MatchEvidence, bench_fresh: bool, bag: tuple[tuple[str, int], ...],
                   pins: tuple[str, ...] = ()) -> dict:
    result = {"status": "unavailable", "comp": None, "priority": [], "candidates": [], "pick": None,
              "fresh": False, "alternatives": [], "missingFirst": None,
              "bagSource": "observed opener PvE" if bag else None}
    if catalog is None:
        return result
    result["status"] = "prep"
    if comp is not None:
        result["comp"] = {"id": comp.id, "name": comp.name, "tier": comp.tier}
    items = {item.id: item for item in catalog.items}
    priority = ()
    result["priorityBasis"] = None
    if comp:
        priority = component_priority(catalog, comp, evidence.components if bench_fresh else (),
                                      bag if bench_fresh else (), evidence.stage,
                                      evidence.equipped if bench_fresh else (), pins)
        result["priorityBasis"] = "observed-components" if bench_fresh else "guide-order"
        if not bench_fresh:
            priority = tuple({**row, "needed": None} for row in priority)
    result["priority"] = priority
    if reading is None or reading.patch != catalog.patch:
        return result

    champions = {champ.id: champ.name for champ in catalog.champions}
    candidates = [
        {"slot": pos, "itemId": candidate.item, "item": items[candidate.item].name if candidate.item in items else None,
         "champion": champions.get(candidate.champion),
         "x": candidate.x, "y": candidate.y}
        for pos, candidate in enumerate(reading.candidates, 1) if candidate.item in items
    ]
    result.update(status="active" if any(row["item"] for row in candidates) else "unread",
                  candidates=candidates, stage=reading.stage, fresh=True)
    ranks = {row["id"]: index for index, row in enumerate(priority)}
    ranked = sorted((row for row in candidates if row["itemId"] in ranks), key=lambda row: ranks[row["itemId"]])
    if ranked:
        result.update(pick=ranked[0], alternatives=ranked[1:])
        reason = priority[ranks[ranked[0]["itemId"]]].get("oddsReason")
        if reason:
            result["pickReason"] = reason
        if priority[0]["id"] != ranked[0]["itemId"]:
            result["missingFirst"] = priority[0]["name"]
    return result
