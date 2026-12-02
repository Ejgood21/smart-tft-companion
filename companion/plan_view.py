"""Present the pinned Academy item queue using observed loose components."""

from collections import Counter
from functools import lru_cache

from .live_data import Catalog, Comp, Item

IMPORTANT_ROLES = frozenset(("sunder", "shred", "anti-heal", "mana", "sustain", "team size", "attack speed", "fighter"))


def pivot_options(original: Item, items: dict[str, Item], guide_ids: set[str], excluded: set[str],
                  pool: Counter, pending: Counter, known: bool) -> list[dict]:
    """Port v1's similar-item fit without inventing a MetaTFT holder build."""
    origin = Counter(original.recipe)
    options = []
    for candidate in items.values():
        if candidate.kind == "components" or candidate.id == original.id or candidate.id in excluded:
            continue
        endorsed = candidate.id in guide_ids
        shared = [role for role in original.roles if role in candidate.roles]
        if not endorsed and (original.kind != "craftables" or candidate.kind != "craftables" or not shared):
            continue
        costs = Counter(candidate.recipe)
        covered = sum((costs & pool).values())
        fit = sum(5 if role in IMPORTANT_ROLES else 3 for role in shared)
        if original.roles and original.roles[0] in candidate.roles:
            fit += 5
        lost = sum(role in IMPORTANT_ROLES and role not in candidate.roles for role in original.roles)
        score = (fit * 10 + covered * 18 + sum((costs & origin).values()) * 4
                 - lost * 10 - pending[candidate.id] * 8)
        options.append((endorsed, score, candidate, shared))
    options.sort(key=lambda entry: (-entry[0], -entry[1], entry[2].name.casefold()))
    return [{
        "id": item.id, "name": item.name,
        "parts": [{"id": part, "name": items[part].name} for part in item.recipe],
        "craftable": bool(known and item.recipe and not (Counter(item.recipe) - pool)),
        "reason": "Academy alternate" if endorsed else "Similar " + (" and ".join(shared) if shared else "item roles"),
    } for endorsed, _, item, shared in options[:8]]


@lru_cache(maxsize=32)
def pinned_plan(catalog: Catalog, comp: Comp, components: tuple[tuple[str, int], ...], known: bool) -> dict:
    items = {item.id: item for item in catalog.items}
    champions = {unit.id: unit.name for unit in catalog.champions}
    queue = []
    pool = Counter(dict(components))
    pending = Counter(comp.item_targets)
    for offset, ident in enumerate(comp.item_targets):
        item = items.get(ident)
        if item is None:
            continue
        holder = comp.target_holders[offset] if offset < len(comp.target_holders) else ""
        available = pool.copy()
        parts = []
        for part in item.recipe:
            owned = pool[part] > 0
            if owned:
                pool[part] -= 1
            parts.append({"id": part, "name": items[part].name, "owned": owned if known else None})
        planned = {target for target, recipient in zip(comp.item_targets, comp.target_holders) if recipient == holder}
        pivots = {candidate for recipient, build in comp.alt_builds if holder and recipient == holder for candidate in build}
        queue.append({
            "id": ident, "name": item.name, "holder": champions.get(holder), "holderId": holder or None,
            "parts": parts, "ready": bool(parts) and all(part["owned"] for part in parts),
            "pivots": pivot_options(item, items, pivots, planned, available, pending, known),
        })
    return {"id": comp.id, "name": comp.name, "tier": comp.tier, "queue": queue, "carryId": comp.carry}
