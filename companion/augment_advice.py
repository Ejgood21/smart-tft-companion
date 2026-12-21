"""Port the observable parts of Carousel's augment chooser to the Windows app."""

from collections import Counter
from dataclasses import dataclass
import re

from .live_data import COMP_TIERS, Augment, Catalog, Comp
from .ocr_names import glyph_key, normalize_name, one_edit, single_glyph_change, variant_base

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
DAMAGE_STATS = {"attack damage": "AD", "ability power": "AP"}
DAMAGE_STAT = re.compile(r"\b(?:attack damage|ability power)\b", re.I)
GRANT = re.compile(r"\b(?:gains?|grants?|gets?|gives?|receives?|provides?)\b", re.I)
REQUIREMENT = re.compile(r"\b(?:if|when(?:ever)?|while|unless|once|after)\b", re.I)
SHARED_REWARD = re.compile(r"\b(?:random (?:completed )?items?|component anvils?|"
                           r"random (?:item )?components?|\d+ (?:item )?components?)\b", re.I)
BOARD_UNITS = (r"(?:your (?:board|(?:fielded )?(?:champions|units))|"
               r"(?<!enemy )(?<!opposing )(?:champions|units|(?:each|every) (?:champion|unit)) on your board)")
BOARD_TRANSFORM = re.compile(
    rf"\b{BOARD_UNITS} (?:all )?(?:(?:will|are|is) )?(?:permanently )?"
    r"(?:transforms? (?:into|to)|(?:transformed|replaced|swapped) (?:into|with|by|for))\b"
    rf"|\b(?:transform|replace|swap) (?:all (?:of )?|every )?{BOARD_UNITS} (?:into|with|for)\b"
    r"|\b(?:transform|replace|swap) (?:each|every) (?:champion|unit) on your board (?:into|with|for)\b",
    re.I,
)
TEMPORARY_TRANSFORM = re.compile(r"\b(?:temporarily|until (?:the end of )?combat|"
                                 r"for (?:this|next|the next|the (?:rest|duration) of) combat)\b", re.I)


def eligible(augment: Augment, stage: str | None) -> bool:
    return stage is None or not augment.stages or stage in augment.stages


def name_groups(catalog: Catalog, stage: str | None = None) -> dict[str, list[Augment]]:
    groups: dict[str, list[Augment]] = {}
    for augment in catalog.augments:
        if stage is None or eligible(augment, stage):
            groups.setdefault(normalize_name(augment.name), []).append(augment)
    return groups


def same_effect(rows: list[Augment]) -> Augment | None:
    effects = {(a.rarity, " ".join(a.description.casefold().split())) for a in rows}
    return rows[0] if len(effects) == 1 else None


def has_longer_variant(name: str, groups: dict[str, list[Augment]]) -> bool:
    for key, rows in groups.items():
        if key.startswith(name) and key != name:
            if variant_base(rows[0].name) == name:
                return True
    return False


def name_match(text: str, confidence: float, groups: dict[str, list[Augment]],
               stage: str | None = None) -> tuple[Augment | None, bool]:
    """Return a match and whether conflicting evidence must veto a second OCR pass."""
    key = normalize_name(text)
    if not key or confidence < 0.65:
        return None, False

    # Do not turn a missing suffix into a different effect, such as Epoch+ into Epoch.
    folded = glyph_key(key)
    possible = [name for name in groups if glyph_key(name) == folded]
    if key in groups:
        if len(possible) != 1 or has_longer_variant(key, groups):
            return None, True
        name = key
    else:
        if not possible and confidence >= 0.93 and len(key) >= 13 and len(text.split()) >= 2:
            # A clipped multiword title can match all but one word. Require a
            # unique prefix or suffix across the catalog and keep variants out.
            possible = [name for name, rows in groups.items() if (name.startswith(key) or name.endswith(key)) and any(
                key in (normalize_name(" ".join(a.name.split()[:-1])),
                        normalize_name(" ".join(a.name.split()[1:]))) for a in rows)]
            if len(possible) == 1 and not has_longer_variant(possible[0], groups):
                name = possible[0]
                if (any(variant_base(a.name) != name for a in groups[name]) or
                        any(other != name and (other.startswith(key) or other.endswith(key)) for other in groups)):
                    return None, True
                rows = [a for a in groups[name] if eligible(a, stage)]
                match = same_effect(rows) if rows and same_effect(groups[name]) else None
                return match, match is None
            if possible:
                return None, True
        if confidence < 0.78 or len(key) < 7 or not possible:
            return None, False
        name = possible[0]
        # An ordinary edit is only a veto. Only characteristic OCR changes
        # can earn a fuzzy match, and another nearby name defeats that match.
        if (len(possible) != 1 or has_longer_variant(name, groups)
                or any(other != name and one_edit(key, other) for other in groups)):
            return None, True
        if not single_glyph_change(name, key):
            return None, False
    rows = [a for a in groups[name] if stage is None or eligible(a, stage)]
    match = same_effect(rows) if rows and same_effect(groups[name]) else None
    return match, match is None


def match_name(text: str, confidence: float, groups: dict[str, list[Augment]]) -> Augment | None:
    return name_match(text, confidence, groups)[0]


@dataclass(frozen=True)
class MatchContext:
    stage: str | None
    gold: int | None = None
    hp: int | None = None
    level: int | None = None


@dataclass(frozen=True)
class AugmentPlan:
    owned: tuple[tuple[str, int], ...] = ()
    targets: tuple[str, ...] | None = None
    completed: tuple[str, ...] = ()
    held: tuple[str, ...] = ()
    urgent: bool = False


@dataclass(frozen=True)
class Fit:
    points: int
    academy: int
    reasons: tuple[str, ...]
    damage_mismatch: bool = False
    contextual: bool = False
    live_bonus: int = 0
    board_transform: bool = False

    @property
    def blocked(self) -> bool:
        return self.damage_mismatch or self.board_transform


def effect_ids(augment: Augment, catalog: Catalog, stage: str | None) -> set[str]:
    # Same-name catalog rows with identical effects can use different IDs.
    return {row.id for row in catalog.augments if eligible(row, stage)
            and normalize_name(row.name) == normalize_name(augment.name)
            and row.rarity == augment.rarity
            and " ".join(row.description.casefold().split()) == " ".join(augment.description.casefold().split())}


def primary_damage_stat(text: str) -> str | None:
    if not DAMAGE_STAT.search(text) or any(rule.search(text) for rule in (GOLD, XP, REROLLS, SHARED_REWARD)):
        return None
    stats = set()
    for sentence in re.split(r"(?<=[.!?])\s+|[;\n]", text):
        grant = GRANT.search(sentence)
        if grant:
            reward = REQUIREMENT.split(sentence[grant.end():], maxsplit=1)[0]
            stats.update(stat.casefold() for stat in DAMAGE_STAT.findall(reward))
    return next(iter(stats)) if len(stats) == 1 else None


MANA_ITEMS = frozenset(f"DA_{name}" for name in ("BlueBuff", "SpearOfShojin", "AdaptiveHelm", "NashorsTooth", "ProtectorsVow"))
BENEFITS = (
    (r"\b(?:starting mana|mana regen|restore mana|gain \d+ mana)\b", r"caster", "Mana helps your casters"),
    (r"\bability power\b", r"magic (?!tank)", "Ability Power helps your magic damage dealers"),
    (r"\battack damage\b", r"attack (?!tank)", "Attack Damage helps your physical damage dealers"),
    (r"\battack speed\b", r"marksman", "Attack Speed helps your marksmen"),
    (r"\b(?:damage amp|critical strike)\b", r"^(?!.*tank)", "Combat stats help your damage dealers"),
    (r"\b(?:armor|magic resist|durability|max health)\b", r"tank", "Defensive stats help your tanks"),
)


def item_needs(catalog: Catalog, targets: tuple[str, ...], owned: tuple[tuple[str, int], ...]) -> Counter:
    recipes = {item.id: item.recipe for item in catalog.items}
    return Counter(part for ident in targets for part in recipes.get(ident, ())) - Counter(dict(owned))


def contextual_rule(text: str, comp: Comp, catalog: Catalog, plan: AugmentPlan | None) -> tuple[int, str]:
    text_name = normalize_name(text)
    if plan is not None:
        targets = comp.item_targets if plan.targets is None else plan.targets
        items = set(targets + plan.completed)
        needs = item_needs(catalog, targets, plan.owned)
        grants = re.search(r"\b(?:gain|grants?|choose|receive)\b", text, re.I)
        component = next((item for item in catalog.items if needs[item.id] and normalize_name(item.name) in text_name), None)
        if component and grants:
            return 4, f"{component.name} helps finish your {comp.name} items."
        item = next((item for item in catalog.items if item.id in items and len(item.name) > 5
                     and normalize_name(item.name) in text_name), None)
        if item and re.search(r"gain|grant|holders|give|receive|choose|works", text, re.I):
            return 5, f"Supports {item.name} for {comp.name}."
        if grants and re.search(r"\b(?:random (?:item )?components?|component anvils?|gain \d+ (?:item )?components?|choose \d+ of \d+ components?)\b", text, re.I):
            breadth = len(needs)
            casters = sum("caster" in unit.role for unit in comp.augment_carries)
            if breadth and casters and MANA_ITEMS.intersection(items) and re.search(r"\bmana spent\b", text, re.I):
                return min(8, 3 + casters + breadth // 3), f"Mana spent by your casters earns items for {comp.name}."
            return (min(4, (breadth + 1) // 2), f"Components help finish {comp.name} items.") if breadth else (0, "")
    style = f"{comp.style} {comp.name}"
    fast = LEVELING.search(style)
    if fast and XP.search(text):
        return 7, f"Extra XP helps {comp.name} reach level {fast[1]}."
    if REROLLS.search(text) and "reroll" in style.casefold():
        return 5, f"Shop refreshes or extra copies support {comp.name}."
    if fast and GOLD.search(text) and not re.search(r"item|component|champion|combat", text, re.I):
        payoff = re.search(r"reach level (\d+)", text, re.I)
        return (4, f"Extra gold helps fund {comp.name}.") if not payoff or int(payoff[1]) <= int(fast[1]) else (0, "")
    if (plan is None or re.search(r"\b(?:their holders|holders of|will always give your champions ideal items)\b", text, re.I)
            or not re.search(r"\b(?:gains?|gaining|grants?|gets?|deal|have|receive|increase)\b", text, re.I)):
        return 0, ""
    cost = re.search(r"(?:your|allied) (\d)-cost champions", text, re.I)
    back = bool(re.search(r"back row", text, re.I))
    carries = [unit for unit in comp.augment_carries if (not cost or unit.cost == int(cost[1]))
               and (not back or type(unit.board_index) is int and unit.board_index >= 21)]
    for effect, role, label in BENEFITS:
        names = [unit.name for unit in carries if re.search(role, unit.role)]
        if names and re.search(effect, text, re.I):
            return 4, f"{label} in {comp.name} ({', '.join(dict.fromkeys(names))})."
    return 0, ""


def evaluate(augment: Augment, ids: set[str], comp: Comp | None, ctx: MatchContext, catalog: Catalog,
             plan: AugmentPlan | None = None) -> Fit:
    text = augment.description
    if any(BOARD_TRANSFORM.search(clause) and ("permanently" in clause.casefold()
           or not TEMPORARY_TRANSFORM.search(clause)) for clause in re.split(r"[.!?;\n]", text)):
        carry = next((unit.name for unit in catalog.champions if comp and unit.id == comp.carry), None)
        who = f"the {carry} you’ve built" if carry else f"your {comp.name} champions" if comp else "the champions you’ve built"
        return Fit(0, 0, (f"Replaces your board — you’d lose {who}.",), board_transform=True)
    if comp and comp.damage_type and (stat := primary_damage_stat(text)) and DAMAGE_STATS[stat] != comp.damage_type:
        reason = f"{stat.title()} is a poor fit for {comp.name} ({comp.damage_type})."
        return Fit(0, 0, (reason,), damage_mismatch=True)
    round_index = OFFER_STAGES.index(ctx.stage) if ctx.stage in OFFER_STAGES else None
    urgent = round_index is not None and ctx.hp is not None and ctx.hp <= (85, 65, 45)[round_index]
    low_gold = round_index is not None and ctx.gold is not None and ctx.gold < (10, 20, 30)[round_index]
    expected_level = (4, 6, 8)[round_index] if round_index is not None else None
    behind_level = expected_level is not None and ctx.level is not None and ctx.level < expected_level
    delayed = bool(DELAYED.search(text) and not re.search(r"\b(?:now|immediately)\b", text, re.I))
    fast = LEVELING.search(f"{comp.style} {comp.name}") if comp else None
    academy = 0
    points = 0
    contextual = False
    reasons = []
    if comp and comp.featured in ids:
        academy, points = 2, 18
        reasons.append(f"Academy features it for {comp.name}.")
    elif comp and ids.intersection(comp.listed):
        academy, points = 1, 14
        reasons.append(f"Academy lists it for {comp.name}.")
    elif comp:
        points, reason = contextual_rule(text, comp, catalog, plan)
        contextual = points > 0
        if reason:
            reasons.append(reason)

    if plan:
        if plan.urgent and delayed:
            points -= 3
            reasons.append("The payoff is delayed while you need strength now.")
        if (comp and re.search(r"cannot choose your carousel", text, re.I)
                and item_needs(catalog, comp.item_targets if plan.targets is None else plan.targets, plan.owned)):
            points -= 3
            reasons.append("Gives up choosing the carousel components you need.")
        if "omnivamp" in text.casefold() and any(a.id in plan.held and "omnivamp" in a.description.casefold() for a in catalog.augments):
            points -= 1
            reasons.append("Already have an Omnivamp augment.")

    shared_points = points
    if low_gold and GOLD.search(text) and not delayed:
        points += 3
        reasons.append(f"Immediate economy helps at {ctx.gold} gold.")
    if behind_level and XP.search(text) and not delayed and (not comp or fast):
        points += 2
        reasons.append(f"Level {ctx.level} is below the level {expected_level} round target.")
    if urgent and COMBAT.search(text) and not delayed and not CONDITIONAL_EQUIPMENT.search(text):
        points += 4
        reasons.append(f"Immediate combat strength helps at {ctx.hp} HP.")
    if urgent and delayed and not (plan and plan.urgent):
        points -= 3
        reasons.append(f"The payoff is delayed while you are at {ctx.hp} HP.")
    if (comp and catalog.game_set == 18 and catalog.patch == "18.3b" and ctx.stage == "2-1"
            and any(OPENER_ROUTES.get(ident) == comp.slug for ident in ids)):
        points += 2
        reasons.append(f"BunnyMuffins suggests {comp.name} as an opener with this augment.")
    if not reasons:
        reasons.append(f"No supported fit for {comp.name}." if comp else "No supported comp or live-state fit.")
    return Fit(points, academy, tuple(reasons), contextual=contextual, live_bonus=points - shared_points)


def recommend(
    offers: tuple[str | None, ...], catalog: Catalog, ctx: MatchContext,
    selected: Comp | None = None, plan: AugmentPlan = AugmentPlan(),
    *, rerollable: tuple[bool | None, ...] = (None, None, None),
) -> list[dict]:
    by_id = {a.id: a for a in catalog.augments if eligible(a, ctx.stage) and a.id not in plan.held}
    count = Counter(offers)
    resolved = [by_id.get(ident) if count[ident] == 1 else None for ident in offers]

    def study(augment: Augment):
        ids = effect_ids(augment, catalog, ctx.stage)
        baseline = evaluate(augment, ids, None, ctx, catalog)
        fits = [(comp, evaluate(augment, ids, comp, ctx, catalog,
                                plan if comp == selected else general_plan)) for comp in catalog.comps]
        fits.sort(key=lambda pair: (-pair[1].academy, -pair[1].points, COMP_TIERS.index(pair[0].tier), pair[0].name))
        matches = [comp for comp, fit in fits if fit.academy]
        if selected is not None:
            fit = next((result for comp, result in fits if comp == selected), None)
            if fit is None:
                fit = evaluate(augment, ids, selected, ctx, catalog, plan)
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

    general_plan = AugmentPlan(plan.owned, held=plan.held, urgent=plan.urgent)
    scored = [study(a) if a is not None else None for a in resolved]
    published = {(stage, rarity, ident): letter for stage, rarity, ident, letter in catalog.augment_tiers}

    def tier(augment, fit):
        letter = published.get((ctx.stage, augment.rarity, augment.id)) or published.get(("All", augment.rarity, augment.id))
        fallback = "S" if fit.academy == 2 else "A" if fit.academy else "B" if fit.contextual or fit.points >= 4 else "C"
        return letter or fallback, bool(letter)

    def rank(i):
        fit = scored[i][0]
        letter = tier(resolved[i], fit)[0]
        return (-"SABC".index(letter) if selected is None else 0, bool(fit.academy), fit.points, -i)

    known = [i for i, row in enumerate(scored) if row is not None]
    best = max((i for i in known if not scored[i][0].blocked), key=rank, default=None)
    fit = scored[best][0] if best is not None else None
    suitable = fit and (fit.academy or fit.points >= 4 or fit.contextual and fit.points > 0)
    take = best if fit and (fit.academy or len(known) >= 2 and suitable) else None
    fallback = len(known) >= 2 and (selected is None or suitable or all(button is False for button in rerollable))
    # Spend a visible reroll on the worst card before committing to the best.
    # A veto outranks every ordinary reroll, even if the best card is strong.
    keep = best if take is not None or fallback else None
    reroll = min((i for i in known if i != keep and rerollable[i] is True),
                 key=lambda i: (not scored[i][0].blocked, rank(i)), default=None)
    result = []
    for i, augment in enumerate(resolved):
        if augment is None:
            result.append({"name": None, "tier": None, "action": "unread", "comps": [], "reason": "Offer unread."})
            continue
        fit, matches = scored[i]
        letter, academy_tier = tier(augment, fit)
        action, reasons = ("take" if i == take else "skip"), list(fit.reasons)
        if i == reroll:
            action = "reroll"
        result.append({"id": augment.id, "name": augment.name, "tier": letter, "academyTier": academy_tier, "action": action,
                       "comps": [{"name": comp.name, "tier": comp.tier} for comp in matches],
                       "reason": " ".join(reasons), "damageMismatch": fit.damage_mismatch,
                       "boardTransform": fit.board_transform,
                       "fitsSelected": selected is not None and selected in matches and not fit.blocked,
                       "rerollable": rerollable[i], "fallbackPick": bool(fallback and i == best)})
    return result


def offer_verdict(offers: list[dict]) -> dict:
    reroll = next((row for row in offers if row["action"] == "reroll" and row.get("rerollable") is True), None)
    if reroll:
        return {"action": "reroll", "name": reroll["name"]}
    selectable = [row for row in offers if not (row.get("damageMismatch") or row.get("boardTransform"))]
    taken = next((row for row in selectable if row["action"] == "take" or row.get("fallbackPick")), None)
    if taken:
        return {"action": "take", "name": taken["name"]}
    return {"action": "hold"} if sum(bool(row["name"]) for row in offers) < 2 else {"action": "pass"}
