"""Allocate observed components and port v1's carousel priorities."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cmp_to_key, lru_cache
from itertools import combinations

from .comp_recommendation import MatchEvidence, bleeding, round_number
from .equipped_inventory import allocate_recipe
from .live_data import Catalog, Comp, Item
from .state import FRESH_SECONDS

COMPONENT_ORDER = tuple("DA_Component_" + short for short in (
    "BFSword", "RecurveBow", "NeedlesslyLargeRod", "TearOfTheGoddess", "ChainVest",
    "NegatronCloak", "GiantsBelt", "SparringGloves", "Spatula", "FryingPan",
))
BAG_COMPONENTS = frozenset(COMPONENT_ORDER[:8])
PVE_OPENER = ("1-2", "1-3", "1-4")


class OpenerLoot:
    """Observational opener-only bag history. Later PvE lacks item provenance."""

    def __init__(self) -> None:
        self.counts = Counter()
        self._previous: tuple[str, float, Counter] | None = None
        self._eligible = False
        self._observed_rounds: set[str] = set()

    def record(self, stage: str | None, timestamp: float, inventory: tuple[tuple[str, int], ...] | None) -> None:
        if stage is None or inventory is None or stage not in ("1-1", *PVE_OPENER):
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
        return tuple(sorted(self.counts.items())) if self._eligible and set(PVE_OPENER) <= self._observed_rounds else ()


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


def craft_value(targets, counts, urgent, equipped=()):
    """v1's 64-pool craft beam with the Academy build as each holder's only variant."""
    if equipped:
        _, finished = allocation(targets, counts, equipped)
        return sum((42 if urgent else 28) + 4 * max(1, 12 - rank) for rank in finished)
    by_holder = defaultdict(list)
    for rank, item, holder in targets:
        by_holder[holder].append((rank, item))
    parts = tuple(sorted({part for _, item, _ in targets for part in item.recipe}))
    available = Counter(dict(counts))
    beam = [(0, tuple(available[part] for part in parts))]
    for items in by_holder.values():
        group_rank = items[0][0]
        benefit = (42 if urgent else 28) + 4 * max(1, 12 - group_rank)
        ready = [item for _, item in items if all(available[p] >= n for p, n in Counter(item.recipe).items())][:6]
        choices = []
        for count in range(len(ready) + 1):
            for combo in combinations(ready, count):
                needed = Counter(part for item in combo for part in item.recipe)
                if all(available[part] >= n for part, n in needed.items()):
                    choices.append((count * benefit, tuple(needed[part] for part in parts)))

        next_states = {}
        for value, pool in beam:
            for gain, need in choices:
                left = tuple(have - n for have, n in zip(pool, need))
                if min(left, default=0) >= 0:
                    next_states[left] = max(next_states.get(left, 0), value + gain)
        beam = sorted(((value, pool) for pool, value in next_states.items()), reverse=True)[:64]
    return beam[0][0]


@lru_cache(maxsize=32)
def component_priority(catalog: Catalog, comp: Comp, counts: tuple[tuple[str, int], ...],
                       bag: tuple[tuple[str, int], ...], urgent: bool,
                       equipped: tuple[tuple[str, int], ...] = ()) -> tuple[dict, ...]:
    index = {item.id: item for item in catalog.items}
    targets = target_rows(comp, index)
    missing, base_finish = allocation(targets, counts, equipped)
    holder_order = {holder: n for n, holder in enumerate(dict.fromkeys(holder for _, _, holder in targets))}
    baseline = {}
    preference = {ident: n for n, ident in reversed(tuple(enumerate(comp.component_priorities)))}
    draws = dict(bag)
    rows = []
    for fallback, ident in enumerate(COMPONENT_ORDER):
        if ident not in index or (ident not in BAG_COMPONENTS and ident not in missing):
            continue
        need = missing.get(ident, ())
        holder = min((holder_order[row[2]] for row in need), default=len(holder_order))
        score = 0
        names = []
        if need:
            if holder not in baseline:
                eligible = tuple(row for row in targets if holder_order[row[2]] <= holder)
                baseline[holder] = eligible, craft_value(eligible, counts, urgent, equipped)
            eligible, before = baseline[holder]
            after = Counter(dict(counts))
            after[ident] += 1
            gain = craft_value(eligible, tuple(after.items()), urgent, equipped) - before
            reach = sum(3 * max(1, 6 - rank) for rank in {row[0] for row in need})
            score = gain + min(20, reach) + 3 - min(preference.get(ident, 20), 20) * .15
            _, finished = allocation(targets, tuple(after.items()), equipped)
            names = list(dict.fromkeys(item.name for rank, item, _ in targets if rank in finished - base_finish))
        rows.append((fallback, holder, {"id": ident, "name": index[ident].name, "needed": len(need),
                                        "score": round(score, 2), "finishes": names, "pveDrops": draws.get(ident, 0)}))

    def compare(left, right):
        l_fallback, l_holder, l_row = left
        r_fallback, r_holder, r_row = right
        bag_delta = r_row["pveDrops"] - l_row["pveDrops"] if {l_row["id"], r_row["id"]} <= BAG_COMPONENTS else 0
        return (r_row["needed"] - l_row["needed"] or l_holder - r_holder or r_row["score"] - l_row["score"]
                or bag_delta or l_fallback - r_fallback)

    return tuple(entry for _, _, entry in sorted(rows, key=cmp_to_key(compare)))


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
    if comp and bench_fresh:
        priority = component_priority(catalog, comp, evidence.components, bag, bleeding(evidence), evidence.equipped)
        result["priorityBasis"] = "observed-components"
    elif comp:
        order = dict.fromkeys((*comp.component_priorities,
                               *(part for _, item, _ in target_rows(comp, items) for part in item.recipe)))
        priority = tuple({"id": ident, "name": items[ident].name, "needed": None, "finishes": []}
                         for ident in order if ident in items)
        result["priorityBasis"] = "guide-order"
    if pins:
        priority = tuple(sorted(priority, key=lambda row: row["id"] not in pins))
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
        if priority[0]["id"] != ranked[0]["itemId"]:
            result["missingFirst"] = priority[0]["name"]
    return result
