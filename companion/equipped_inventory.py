"""Combine observed counts with the tracker without assigning a holder."""

from collections import Counter
from dataclasses import replace

from .live_data import Comp


def remaining_targets(comp: Comp | None, completed: Counter) -> Comp | None:
    """A completed copy covers one target, even when its holder is unknown."""
    if comp is None or not completed:
        return comp
    covered = completed.copy()
    items, holders = [], []
    for index, ident in enumerate(comp.item_targets):
        if covered[ident]:
            covered[ident] -= 1
        else:
            items.append(ident)
            holders.append(comp.target_holders[index] if index < len(comp.target_holders) else "")
    return replace(comp, item_targets=tuple(items), target_holders=tuple(holders))


def craft_count(recipe: tuple[str, ...], loose: Counter, equipped: Counter) -> tuple[int, int]:
    """Return total feasible copies and the copies possible using loose parts alone."""
    if len(recipe) != 2:
        return 0, 0
    left, right = recipe
    if left == right:
        available = loose[left]
        in_place = min(available, equipped[left])
        return in_place + (available - in_place) // 2, available // 2
    loose_only = min(loose[left], loose[right])
    total = max(
        copies + min(loose[left] - copies, equipped[right]) + min(loose[right] - copies, equipped[left])
        for copies in range(loose_only + 1)
    )
    return total, loose_only


def allocate_recipe(recipe: tuple[str, ...], loose: Counter, equipped: Counter) -> tuple[str, ...]:
    """Allocate at most one equipped component to a target and return its open slots."""
    preferred = next((part for part in recipe if equipped[part] and not loose[part]), None)
    if preferred is None and all(loose[part] >= count for part, count in Counter(recipe).items()):
        for part in recipe:
            loose[part] -= 1
        return ()
    if preferred is None:
        preferred = next((part for part in recipe if equipped[part]), None)
    slots = list(recipe)
    if preferred is not None:
        equipped[preferred] -= 1
        slots.remove(preferred)
    missing = []
    for part in slots:
        if loose[part]:
            loose[part] -= 1
        else:
            missing.append(part)
    return tuple(missing)
