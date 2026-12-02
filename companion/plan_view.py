"""Present the pinned Academy item queue using observed loose components."""

from collections import Counter
from functools import lru_cache

from .live_data import Catalog, Comp


@lru_cache(maxsize=32)
def pinned_plan(catalog: Catalog, comp: Comp, components: tuple[tuple[str, int], ...], known: bool) -> dict:
    items = {item.id: item for item in catalog.items}
    champions = {unit.id: unit.name for unit in catalog.champions}
    queue = []
    pool = Counter(dict(components))
    for offset, ident in enumerate(comp.item_targets):
        item = items.get(ident)
        if item is None:
            continue
        holder = comp.target_holders[offset] if offset < len(comp.target_holders) else ""
        parts = []
        for part in item.recipe:
            owned = pool[part] > 0
            if owned:
                pool[part] -= 1
            parts.append({"id": part, "name": items[part].name, "owned": owned if known else None})
        planned = {target for target, recipient in zip(comp.item_targets, comp.target_holders) if recipient == holder}
        pivots = dict.fromkeys(candidate for recipient, build in comp.alt_builds if holder and recipient == holder
                              for candidate in build if candidate not in planned and candidate in items)
        queue.append({
            "id": ident, "name": item.name, "holder": champions.get(holder), "holderId": holder or None,
            "parts": parts, "ready": bool(parts) and all(part["owned"] for part in parts),
            "pivots": [{"id": pivot, "name": items[pivot].name,
                        "parts": [{"id": part, "name": items[part].name} for part in items[pivot].recipe],
                        "craftable": bool(known and items[pivot].recipe
                                          and not (Counter(items[pivot].recipe) - Counter(dict(components))))}
                       for pivot in pivots],
        })
    return {"id": comp.id, "name": comp.name, "tier": comp.tier, "queue": queue, "carryId": comp.carry}
