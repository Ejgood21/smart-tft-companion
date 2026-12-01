"""Port the observable parts of Carousel's augment chooser to the Windows app."""

from collections import Counter
from dataclasses import dataclass
import re

from .live_data import COMP_TIERS, Augment, Catalog, Comp
from .ocr_names import glyph_key, normalize_name, single_glyph_change
from .roster import BOARD_SLOTS, OwnedUnit

OFFER_STAGES = ("2-1", "3-2", "4-2")

# Optional opener routes from Carousel's bundled BunnyMuffins 18.3b rules.
OPENER_ROUTES = {
    "DA_PrismaticTicket": "set-18-solar-kayle",
    "DA_EarlyLearnings": "set-18-dark-mages",
    "DA_SeraphimsStaff": "set-18-6-juggernaut-ap",
    "DA_SoloPlate": "set-18-soraka-flex",
}

LEVELING = re.compile(r"fast\s*(8|9|10)\b", re.I)
XP = re.compile(r"\bxp\b|\blevel up\b", re.I)
GOLD = re.compile(r"\bgain\s+\d+\s+gold\b|\binterest\b", re.I)
REROLLS = re.compile(r"shop rerolls?|shop refresh(?:es)?|free rerolls?|duplicator", re.I)
DELAYED = re.compile(r"after (?:\d+|every)|next \d+ rounds|every \d+ player|hatches in|reach level", re.I)
COMBAT = re.compile(r"\b(?:armor|magic resist|durability|max health|ability power|attack damage|attack speed|damage amp)\b", re.I)
CONDITIONAL_EQUIPMENT = re.compile(r"\bholders? of\b|\bequipped\b|\bwith (?:an? |\d+ )?(?:items?|components?)\b", re.I)
UNIT_BENEFITS = (
    (r"starting mana|mana regen|restore mana|gain \d+ mana", r"caster", "Mana helps"),
    (r"ability power", r"magic (?!tank)", "Ability power helps"),
    (r"attack damage", r"attack (?!tank)", "Attack damage helps"),
    (r"attack speed", r"marksman", "Attack speed helps"),
    (r"damage amp|critical strike", r"^(?!.*tank).+", "Combat damage helps"),
    (r"armor|magic resist|durability|max health", r"tank", "Defensive stats help"),
)


def eligible(augment: Augment, stage: str) -> bool:
    return not augment.stages or stage in augment.stages


def name_groups(catalog: Catalog, stage: str) -> dict[str, list[Augment]]:
    groups: dict[str, list[Augment]] = {}
    for augment in catalog.augments:
        if eligible(augment, stage):
            groups.setdefault(normalize_name(augment.name), []).append(augment)
    return groups


def same_effect(rows: list[Augment]) -> Augment | None:
    effects = {(a.rarity, " ".join(a.description.casefold().split())) for a in rows}
    return rows[0] if len(effects) == 1 else None


def has_longer_variant(name: str, groups: dict[str, list[Augment]]) -> bool:
    for key, rows in groups.items():
        if key.startswith(name) and key != name:
            base = re.sub(r"(?:\+{1,3}|\s+(?:I{1,3}|IV|[0-9]+))$", "", rows[0].name, flags=re.I)
            if normalize_name(base) == name:
                return True
    return False


def match_name(text: str, confidence: float, groups: dict[str, list[Augment]]) -> Augment | None:
    key = normalize_name(text)
    if not key or confidence < 0.70:
        return None

    # Do not turn a missing suffix into a different effect, such as Epoch+ into Epoch.
    folded = glyph_key(key)
    possible = [name for name in groups if glyph_key(name) == folded]
    if key in groups:
        if len(possible) != 1 or has_longer_variant(key, groups):
            return None
        return same_effect(groups[key])

    if confidence < 0.78 or len(key) < 7:
        return None
    # Allow one characteristic OCR substitution. Preserve suffixes and refuse
    # ambiguity across the entire eligible catalog.
    if len(possible) != 1:
        return None
    name = possible[0]
    if has_longer_variant(name, groups):
        return None
    return same_effect(groups[name]) if single_glyph_change(name, key) else None


@dataclass(frozen=True)
class MatchContext:
    stage: str
    gold: int | None = None
    hp: int | None = None
    level: int | None = None
    units: tuple[OwnedUnit, ...] = ()


@dataclass(frozen=True)
class Fit:
    points: int
    academy: int
    reasons: tuple[str, ...]


def effect_ids(augment: Augment, catalog: Catalog, stage: str) -> set[str]:
    # Same-name catalog rows with identical effects can use different IDs.
    return {row.id for row in catalog.augments if eligible(row, stage)
            and normalize_name(row.name) == normalize_name(augment.name)
            and row.rarity == augment.rarity
            and " ".join(row.description.casefold().split()) == " ".join(augment.description.casefold().split())}


def roster_fit(text: str, units: tuple[OwnedUnit, ...], comp: Comp | None) -> tuple[int, str] | None:
    if REROLLS.search(text):
        near = [unit.champion.name for unit in units if unit.next_upgrade in ((2, 1), (3, 1))
                and (comp is None or unit.champion.id in comp.final_units)]
        if near:
            return 3, f"More copies can finish an upgrade for {', '.join(near)}."
    if CONDITIONAL_EQUIPMENT.search(text) or not re.search(r"\b(?:your|allied|allies)\b", text, re.I):
        return None
    cost = re.search(r"(?:your|allied) (\d)-cost champions", text, re.I)
    back_row = re.search(r"back row", text, re.I)
    eligible_units = [unit for unit in units if unit.board_stars
                      and (not cost or unit.champion.cost == int(cost[1]))
                      and (not back_row or any(21 <= index < BOARD_SLOTS for index, _ in unit.slots))]
    for effect, role, reason in UNIT_BENEFITS:
        if not re.search(rf"\b(?:{effect})\b", text, re.I):
            continue
        matched = [unit for unit in eligible_units if re.search(role, unit.champion.role, re.I)]
        if matched:
            return 4 + int(any(unit.board_stars >= 2 for unit in matched)), (
                f"{reason} {', '.join(unit.champion.name for unit in matched)} on your board.")
    return None


def evaluate(augment: Augment, ids: set[str], comp: Comp | None, ctx: MatchContext, catalog: Catalog) -> Fit:
    text = augment.description
    round_index = OFFER_STAGES.index(ctx.stage)
    urgent = ctx.hp is not None and ctx.hp <= (85, 65, 45)[round_index]
    low_gold = ctx.gold is not None and ctx.gold < (10, 20, 30)[round_index]
    expected_level = (4, 6, 8)[round_index]
    behind_level = ctx.level is not None and ctx.level < expected_level
    delayed = bool(DELAYED.search(text) and not re.search(r"\b(?:now|immediately)\b", text, re.I))
    fast = LEVELING.search(f"{comp.style} {comp.name}") if comp else None
    academy = 0
    points = 0
    reasons = []
    if comp and comp.featured in ids:
        academy, points = 2, 18
        reasons.append(f"Academy features it for {comp.name}.")
    elif comp and ids.intersection(comp.listed):
        academy, points = 1, 14
        reasons.append(f"Academy lists it for {comp.name}.")
    elif comp:
        if fast and XP.search(text):
            points += 7
            reasons.append(f"Extra XP helps {comp.name} reach level {fast[1]}.")
        elif REROLLS.search(text) and "reroll" in f"{comp.style} {comp.name}".lower():
            points += 5
            reasons.append(f"Shop refreshes or extra copies support {comp.name}.")
        elif fast and GOLD.search(text) and not re.search(r"item|component|champion|combat", text, re.I):
            payoff = re.search(r"reach level (\d+)", text, re.I)
            if not payoff or int(payoff[1]) <= int(fast[1]):
                points += 4
                reasons.append(f"Extra gold helps fund {comp.name}.")

    if low_gold and GOLD.search(text) and not delayed:
        points += 3
        reasons.append(f"Immediate economy helps at {ctx.gold} gold.")
    if behind_level and XP.search(text) and not delayed and (not comp or fast):
        points += 2
        reasons.append(f"Level {ctx.level} is below the level {expected_level} round target.")
    if urgent and COMBAT.search(text) and not delayed and not CONDITIONAL_EQUIPMENT.search(text):
        points += 4
        reasons.append(f"Immediate combat strength helps at {ctx.hp} HP.")
    if urgent and delayed:
        points -= 3
        reasons.append(f"The payoff is delayed while you are at {ctx.hp} HP.")
    if ctx.units and not delayed and (unit_fit := roster_fit(text, ctx.units, comp)):
        points += unit_fit[0]
        reasons.append(unit_fit[1])
    if (comp and catalog.game_set == 18 and catalog.patch == "18.3b" and ctx.stage == "2-1"
            and any(OPENER_ROUTES.get(ident) == comp.slug for ident in ids)):
        points += 2
        reasons.append(f"BunnyMuffins suggests {comp.name} as an opener with this augment.")
    if not reasons:
        reasons.append(f"No supported fit for {comp.name}." if comp else "No supported comp or live-state fit.")
    return Fit(points, academy, tuple(reasons))


def recommend(
    offers: tuple[str | None, ...], catalog: Catalog, ctx: MatchContext,
    selected: Comp | None = None, seen: frozenset[str] = frozenset(),
) -> list[dict]:
    by_id = {a.id: a for a in catalog.augments if eligible(a, ctx.stage)}
    count = Counter(offers)
    resolved = [by_id.get(ident) if count[ident] == 1 else None for ident in offers]
    complete = all(a is not None for a in resolved)

    def study(augment: Augment):
        ids = effect_ids(augment, catalog, ctx.stage)
        baseline = evaluate(augment, ids, None, ctx, catalog)
        fits = [(comp, evaluate(augment, ids, comp, ctx, catalog)) for comp in catalog.comps]
        fits.sort(key=lambda pair: (-pair[1].academy, -pair[1].points, COMP_TIERS.index(pair[0].tier), pair[0].name))
        matches = [comp for comp, fit in fits if fit.academy]
        if selected is not None:
            fit = evaluate(augment, ids, selected, ctx, catalog)
            if selected in matches:
                matches.remove(selected)
                matches.insert(0, selected)
            elif fit.points >= 4 and fit.points > baseline.points:
                matches.insert(0, selected)
        elif matches:
            fit = fits[0][1]
        else:
            contextual = [(comp, fit) for comp, fit in fits if fit.points >= 4 and fit.points > baseline.points]
            fit = contextual[0][1] if contextual else baseline
            matches = [comp for comp, _ in contextual]
        return fit, matches

    scored = [study(a) if a is not None else None for a in resolved]
    best = max((i for i, row in enumerate(scored) if row is not None),
               key=lambda i: (scored[i][0].academy, scored[i][0].points, -i), default=None)
    take = best if best is not None and (scored[best][0].academy or complete and scored[best][0].points >= 4) else None
    excluded = {a.name for a in resolved if a is not None} | {by_id[i].name for i in seen if i in by_id}
    result = []
    for i, augment in enumerate(resolved):
        if augment is None:
            result.append({"name": None, "tier": None, "action": "unread", "comps": [], "reason": "Offer unread."})
            continue
        fit, matches = scored[i]
        tier = "S" if fit.academy == 2 else "A" if fit.academy else "B" if fit.points >= 4 else "X"
        action, reasons = ("take" if i == take else "skip"), list(fit.reasons)
        if complete and not any(row and row[0].academy for row in scored) and fit.points < 4:
            comp_ids = {selected.featured, *selected.listed} if selected else {
                ident for c in catalog.comps for ident in (c.featured, *c.listed)
            }
            alternative = next((a for a in by_id.values() if a.id in comp_ids and a.rarity == augment.rarity
                                and a.name not in excluded), None)
            if alternative:
                action = "reroll"
                reasons.append(f"Same-rarity Academy option in the catalog: {alternative.name}.")
        result.append({"name": augment.name, "tier": tier, "action": action,
                       "comps": [{"name": comp.name, "tier": comp.tier} for comp in matches],
                       "reason": " ".join(reasons)})
    return result
