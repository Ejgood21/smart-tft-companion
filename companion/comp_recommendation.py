"""Rank current Academy guides from the evidence available on the capture feed."""

from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
import re

from .augment_advice import COMBAT, OFFER_STAGES, MatchContext, effect_ids, eligible, evaluate
from .equipped_inventory import allocate_recipe
from .live_data import Augment, Catalog, Comp, Item

TIER_POINTS = {"S": 24, "A": 12, "B": 0, "X": 0}
PRIMARY_EMBLEM_CAP = 40
FLEX_EMBLEM_CAP = 8
MILESTONES = (((2, 1), 4), ((2, 5), 5), ((3, 2), 6), ((4, 1), 7), ((4, 2), 8), ((5, 2), 9))


@dataclass(frozen=True)
class MatchEvidence:
    stage: str | None = None
    gold: int | None = None
    hp: int | None = None
    level: int | None = None
    components: tuple[tuple[str, int], ...] = ()
    shop: tuple[str, ...] = ()
    offered: tuple[str | None, tuple[str, ...]] | None = None
    held: tuple[tuple[str, str], ...] = ()
    completed: tuple[str, ...] = ()
    equipped: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class RankedComp:
    comp: Comp
    fit: float
    bonus: int
    driver: str
    blocked: bool = False
    primary_emblem: int = 0
    flex_emblem: int = 0

    @property
    def score(self) -> float:
        return round(self.fit + self.bonus, 2)


def round_number(stage: str | None) -> tuple[int, int] | None:
    if stage and re.fullmatch(r"[1-9]-[1-9]", stage):
        return int(stage[0]), int(stage[2])
    return None


def bleeding(evidence: MatchEvidence) -> bool:
    stage = round_number(evidence.stage)
    return bool(stage and stage[0] >= 2 and evidence.hp is not None
                and evidence.hp <= (85 if stage[0] == 2 else 65 if stage[0] == 3 else 45))


def desired_level(comp: Comp | None, stage: tuple[int, int]) -> int:
    route = re.search(r"([123])[- ]cost\s+reroll", comp.style, re.I) if comp else None
    limit = (4 + int(route[1])) if route else 9 if comp and re.search("fast 9", comp.style, re.I) else 8
    return min(limit, max((level for at, level in MILESTONES if at <= stage), default=3))


def level_roll(evidence: MatchEvidence, comp: Comp | None) -> dict:
    stage = round_number(evidence.stage)
    gold, level, hp = evidence.gold, evidence.level, evidence.hp
    target = desired_level(comp, stage) if stage else None
    if stage is None and gold is None and level is None and hp is None:
        return {"action": "unavailable", "text": "No confirmed tempo inputs."}
    if not stage or gold is None or level is None:
        notes = []
        if target is not None:
            notes.append(f"Level {target} is the target for {evidence.stage}.")
        if gold is not None:
            notes.append(f"{gold} gold available. XP costs 4 gold and a refresh costs 2.")
        elif hp is not None:
            notes.append(f"{hp} HP. Check gold before buying XP or refreshing.")
        elif level is not None:
            notes.append(f"Level {level}. Check the round before leveling or rolling.")
        return {"action": "plan", "text": " ".join(notes)}
    urgent = bleeding(evidence)
    if stage[0] < 2:
        return {"action": "save", "text": f"Save gold for the opener. You have {gold} gold."}
    if level < target:
        reserve = 0 if urgent or stage[0] == 2 else 10
        if gold >= reserve + 4:
            return {"action": "level", "text": f"Buy XP toward level {target}. One XP purchase costs 4 gold."}
        if gold < 4:
            return {"action": "save", "text": f"Save for XP toward level {target}. You need 4 gold for a purchase."}
        return {"action": "save", "text": f"Save for level {target} and keep {reserve} gold in reserve."}
    if urgent:
        if gold < 2:
            return {"action": "save", "text": f"Too little gold to roll at {hp} HP. A shop refresh costs 2."}
        return {"action": "roll", "text": f"Consider rolling for immediate strength at {hp} HP. Each refresh costs 2 gold."}
    reroll = comp and "reroll" in comp.style.casefold()
    if reroll and gold >= 52 and stage[0] >= 3:
        return {"action": "roll", "text": f"Slow roll above 50 gold. You can afford {(gold - 50) // 2} refreshes above interest."}
    return {"action": "save", "text": f"Save gold at level {level}. You have {gold} gold."}


def component_fit(index: dict[str, Item], targets: tuple[str, ...], owned: Counter):
    # The v1 beam allocates each physical copy once and gives earlier recipes
    # more weight. Deduplicate equivalent remaining pools before capping the beam.
    parts = tuple(sorted(owned))
    beam = [(0.0, (), (), tuple(owned[part] for part in parts))]
    for rank, ident in enumerate(targets):
        item = index.get(ident)
        if not item or len(item.recipe) != 2:
            continue
        weight = max(1, 4 - rank * .5)
        next_states = []
        for score, used, ready, pool in beam:
            for choice in ((), item.recipe[:1], item.recipe[1:], item.recipe):
                need = Counter(choice)
                if any(owned[part] == 0 for part in need):
                    continue
                remaining = tuple(have - need[part] for part, have in zip(parts, pool))
                if min(remaining, default=0) >= 0:
                    next_states.append((score + weight * len(choice) + (2 if len(choice) == 2 else 0),
                                        used + choice, ready + ((ident,) if len(choice) == 2 else ()), remaining))
        best = {}
        for entry in sorted(next_states, key=lambda row: (row[0], len(row[1]), len(row[2])), reverse=True):
            best.setdefault(entry[3], entry)
            if len(best) == 40:
                break
        beam = list(best.values())
    return beam[0][:3]


def emblem_fit(primary: int, flex: int) -> tuple[int, int]:
    return min(PRIMARY_EMBLEM_CAP, primary), min(FLEX_EMBLEM_CAP, flex)


def ready_emblems(comp: Comp, index: dict[str, Item], owned: Counter, used: tuple[str, ...],
                  ready: tuple[str, ...]) -> tuple[int, int, str | None]:
    direct = [ident for ident in ready if ident in comp.primary_emblems]
    pool = owned - Counter(used)
    primary = len(direct) * 40
    flex = 0
    match = direct[0] if direct else None
    for ident in sorted((comp.primary_emblems | comp.flex_emblems) - set(direct)):
        item = index.get(ident)
        if item is None or not item.recipe:
            continue
        need = Counter(item.recipe)
        if all(pool[part] >= count for part, count in need.items()):
            pool.subtract(need)
            if ident in comp.primary_emblems:
                primary += 32
            else:
                flex += 10
            match = match or ident
    capped = emblem_fit(primary, flex)
    return *capped, index[match].name if match else None


def augment_scores(comp: Comp, evidence: MatchEvidence, catalog: Catalog, by_id: dict[str, Augment]):
    def fit(stage, ident, held=False):
        row = by_id.get(ident)
        if row is None or (stage is not None and stage not in OFFER_STAGES) or not eligible(row, stage):
            return 0, ""
        ids = effect_ids(row, catalog, stage)
        result = evaluate(row, ids, comp, MatchContext(stage, evidence.gold, evidence.hp, evidence.level), catalog)
        if result.damage_mismatch:
            return 0, ""
        points = result.points + (10 if held and result.academy else 0)
        if not held and not result.academy:
            # Shared HP/econ pressure by itself does not favor one guide.
            baseline = evaluate(row, ids, None, MatchContext(stage, evidence.gold, evidence.hp, evidence.level), catalog)
            points -= baseline.points
        return points, row.name

    held_rows = [fit(stage, ident, True) for stage, ident in evidence.held]
    offered = (0, "")
    if evidence.offered:
        stage, ids = evidence.offered
        offered = max((fit(stage, ident) for ident in set(ids)), default=(0, ""))
    strongest = max((offered, *held_rows))
    return sum(points for points, _ in held_rows) + max(0, offered[0]), strongest[1] if strongest[0] > 0 else ""


def score_comp(comp: Comp, evidence: MatchEvidence, catalog: Catalog, index: dict[str, Item],
               champions: dict[str, str], augments: dict[str, Augment]) -> RankedComp:
    held_ids = {ident for _, ident in evidence.held}
    if comp.gate and comp.gate[0] == "augment":
        required = comp.gate[1]
        row = augments.get(required)
        unlocked = required in held_ids or bool(row and any(ident in effect_ids(row, catalog, stage)
                                                            for stage, ident in evidence.held if eligible(row, stage)))
    else:
        unlocked = bool(comp.gate and comp.gate[1] in evidence.completed)
    blocked = (comp.gate is not None or comp.tier == "X") and not unlocked
    bonus = 12 if comp.tier == "X" and unlocked else TIER_POINTS.get(comp.tier, 0)
    owned = Counter(dict(evidence.components))
    completed = Counter(evidence.completed)
    matched = []
    remaining = []
    item_fit = 0
    for priority, ident in enumerate(comp.item_targets):
        if not completed[ident]:
            remaining.append(ident)
            continue
        completed[ident] -= 1
        matched.append(ident)
        item_fit += 24 if priority < 3 else 18
    score, used, ready = component_fit(index, tuple(remaining), owned)
    primary, flex, emblem = ready_emblems(comp, index, owned, used, ready)
    if evidence.equipped:
        loose, attached = owned.copy(), Counter(dict(evidence.equipped))
        for ident in remaining:
            item = index.get(ident)
            if item and item.recipe:
                allocate_recipe(item.recipe, loose, attached)
        fitted = sum(count for _, count in evidence.equipped) - attached.total()
        score += min(12, fitted * 3)

    shop = [ident for ident in dict.fromkeys(evidence.shop) if ident in comp.final_units or ident in comp.early_units]
    shop.sort(key=lambda ident: ident not in comp.core_units)
    shop_fit = min(44, sum(3 if ident in comp.core_units else 2 if ident in comp.final_units else 0 for ident in shop))
    shop_fit += min(8, sum(.5 for ident in shop if ident not in comp.final_units))
    augment_fit, augment = augment_scores(comp, evidence, catalog, augments)

    drivers = []
    tempo_driver = None
    tempo = 0
    stage = round_number(evidence.stage)
    if stage and evidence.gold is not None and evidence.level is not None:
        target = desired_level(comp, stage)
        if bleeding(evidence):
            tempo += min(12, 4 * len(ready)) + (3 if shop and evidence.gold >= 2 else 0)
            if "fast 9" in comp.style.casefold() and evidence.level < 8:
                tempo -= 5
            if tempo > 0:
                tempo_driver = f"Immediate tempo at {evidence.hp} HP"
        elif evidence.gold >= 40 and evidence.level >= target and "fast" in comp.style.casefold() and stage[0] >= 3:
            tempo += 5
            tempo_driver = f"Level {evidence.level} and {evidence.gold} gold support leveling"
        elif "reroll" in comp.style.casefold() and evidence.level == target and evidence.gold >= 52 and stage[0] >= 3:
            tempo += 4
            tempo_driver = f"Level {target} and {evidence.gold} gold support slow rolling"

    if emblem:
        drivers.insert(0, f"Can craft {emblem}")
    elif matched and matched[0] in index:
        drivers.insert(0, f"Owns {index[matched[0]].name}")
    elif ready:
        drivers.insert(0, f"Can craft {index[ready[0]].name}")
    elif used:
        names = ", ".join(dict.fromkeys(index[part].name for part in used))
        drivers.insert(0, f"{len(used)} components fit ({names})")
    if shop:
        drivers.append(f"{', '.join(champions.get(ident, ident) for ident in shop[:2])} in shop")
    if augment:
        drivers.append(f"{augment} fits")
    if tempo_driver:
        drivers.append(tempo_driver)
    if blocked:
        if comp.gate:
            ident = comp.gate[1]
            requirement = augments.get(ident) or index.get(ident)
            drivers = [f"Requires {requirement.name if requirement else 'a verified Academy prerequisite'}"]
        else:
            drivers = ["Academy prerequisite unavailable"]
    elif unlocked:
        drivers.insert(0, f"Unlocked by {augments[comp.gate[1]].name}" if comp.gate[1] in augments else "Verified augment unlock")
    fit = round(min(36, score) + min(96, item_fit) + primary + flex + shop_fit + augment_fit + tempo, 2)
    return RankedComp(comp, fit, bonus, " · ".join(drivers[:3]) or "Academy tier · no observed fit yet", blocked, primary, flex)


@lru_cache(maxsize=24)
@lru_cache(maxsize=32)
def rank_comps(catalog: Catalog, evidence: MatchEvidence) -> tuple[RankedComp, ...]:
    by_item = {item.id: item for item in catalog.items}
    by_champion = {unit.id: unit.name for unit in catalog.champions}
    by_augment = {augment.id: augment for augment in catalog.augments}
    rows = [score_comp(comp, evidence, catalog, by_item, by_champion, by_augment) for comp in catalog.comps
            if comp.tier in TIER_POINTS and comp.item_targets]
    return tuple(sorted(rows, key=lambda row: (-row.score, -row.fit, row.comp.name.casefold(), row.comp.id)))


@lru_cache(maxsize=24)
def swing_component(catalog: Catalog, evidence: MatchEvidence, pinned: Comp, alternative: Comp) -> str | None:
    index = {item.id: item for item in catalog.items}
    champions = {champion.id: champion.name for champion in catalog.champions}
    augments = {augment.id: augment for augment in catalog.augments}
    parts = dict.fromkeys(part for ident in alternative.item_targets if ident in index for part in index[ident].recipe)
    for ident in parts:
        owned = Counter(dict(evidence.components))
        owned[ident] += 1
        changed = replace(evidence, components=tuple(sorted(owned.items())))
        a = score_comp(alternative, changed, catalog, index, champions, augments)
        p = score_comp(pinned, changed, catalog, index, champions, augments)
        if (a.score, a.fit) > (p.score, p.fit):
            return index[ident].name if ident in index else None
    return None


def comp_state(catalog: Catalog | None, evidence: MatchEvidence, selected: Comp | None,
               *, locked: bool = False) -> tuple[dict, Comp | None]:
    result = {"status": "unavailable", "top": [], "pinned": None, "alternative": None,
              "tempo": {"action": "unavailable", "text": "Waiting for verified live data."}}
    if catalog is None:
        return result, None
    result["status"] = "waiting"
    rows = rank_comps(catalog, evidence)
    candidates = [row for row in rows if not row.blocked]
    hud = [name for name, value in (("gold", evidence.gold), ("HP", evidence.hp), ("level", evidence.level),
                                    ("stage", evidence.stage)) if value is not None]
    result["basedOn"] = ["Academy tiers", *hud]
    result["basedOn"] += [label for label, used in (
        ("loose components", evidence.components), ("visible shop offers", evidence.shop),
        ("offered augments", evidence.offered), ("held augments", evidence.held), ("completed items", evidence.completed),
        ("equipped components", evidence.equipped),
    ) if used]
    any_evidence = len(result["basedOn"]) > 1
    standing = {row.comp.id: rank for rank, row in enumerate(candidates, 1)}

    def view(row):
        return {"id": row.comp.id, "name": row.comp.name, "tier": row.comp.tier, "rank": standing.get(row.comp.id),
                "score": row.score, "fit": row.fit, "tierPoints": row.bonus, "driver": row.driver, "blocked": row.blocked,
                "carryId": row.comp.carry}

    if any_evidence and candidates:
        result["status"] = "ready"
        result["top"] = [view(row) for row in candidates[:3]]
    chosen = selected or (candidates[0].comp if any_evidence and candidates else None)
    result["tempo"] = level_roll(evidence, chosen)
    result["tempo"]["basedOn"] = hud + ([chosen.name] if chosen and hud else [])
    if selected:
        pinned = next((row for row in rows if row.comp.id == selected.id), None)
        if pinned is None:
            pinned = score_comp(selected, evidence, catalog, {item.id: item for item in catalog.items},
                                {unit.id: unit.name for unit in catalog.champions},
                                {augment.id: augment for augment in catalog.augments})
        result["pinned"] = view(pinned)
        alternative = next((row for row in candidates if row.comp.id != selected.id), None) if any_evidence and not locked else None
        if alternative:
            result["alternative"] = view(alternative)
            outlook = alternative.driver
            if pinned.blocked:
                change = "Already playable while the pinned line has an unmet or unread requirement."
            elif selected.id not in standing:
                change = "The pinned line is outside the ranked recommendations."
            elif standing[alternative.comp.id] < standing[selected.id]:
                change = "Already ranks ahead on current evidence."
                outlook = f"{alternative.driver}. Already ranks ahead."
            else:
                ahead = pinned.score - alternative.score
                needed = round(ahead + (.01 if alternative.fit + ahead <= pinned.fit else 0), 2)
                change = f"Needs {needed:g} more fit points from components, shop offers, or augments to rank ahead."
                if part := swing_component(catalog, evidence, pinned.comp, alternative.comp):
                    change = f"Needs {needed:g} more fit points. One more {part} would put it ahead."
                    outlook = f"One more {part} would put it ahead."
            result["alternative"]["change"] = change
            result["alternative"]["outlook"] = outlook
    result["unitSignal"] = "Visible shop offers"
    return result, chosen
