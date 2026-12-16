"""Combine observed counts with the tracker without assigning a holder."""

from collections import Counter
from dataclasses import dataclass, field, replace

from .live_data import Comp

ITEM_EXPIRY_SECONDS = 20.0
ITEM_AGREEMENT_SECONDS = 6.0
ITEM_MAX_FRAME_AGE = 8.0


@dataclass
class ItemLocations:
    """Keep counts by location and expire each copy that stops being observed."""

    patch: str | None = None
    loose: Counter = field(default_factory=Counter)
    equipped: Counter = field(default_factory=Counter)
    tray_at_board_read: Counter = field(default_factory=Counter)
    tray_seen_at: dict[str, tuple[float, ...]] = field(default_factory=dict)
    board_seen_at: dict[str, tuple[float, ...]] = field(default_factory=dict)

    def expire(self, now: float) -> None:
        for counts, seen_at in ((self.loose, self.tray_seen_at), (self.equipped, self.board_seen_at)):
            for ident, stamps in list(seen_at.items()):
                recent = tuple(stamp for stamp in stamps if now - stamp < ITEM_EXPIRY_SECONDS)
                if counts is self.loose and len(recent) != len(stamps):
                    remaining = self.tray_at_board_read[ident] - (len(stamps) - len(recent))
                    if remaining > 0:
                        self.tray_at_board_read[ident] = remaining
                    else:
                        self.tray_at_board_read.pop(ident, None)
                if recent:
                    seen_at[ident] = recent
                    counts[ident] = len(recent)
                else:
                    seen_at.pop(ident)
                    counts.pop(ident, None)

    def record(self, patch: str | None, loose: Counter | None, equipped: Counter | None,
               recipes: dict[str, tuple[str, ...]], captured: float, *,
               tray_partial: bool = False, board_partial: bool = False, tray_cleared: Counter | None = None) -> None:
        if loose is None and equipped is None:
            return
        if patch != self.patch:
            self.patch = patch
            self.loose, self.equipped, self.tray_at_board_read = Counter(), Counter(), Counter()
            self.tray_seen_at.clear()
            self.board_seen_at.clear()
        self.expire(captured)
        previous = self.loose + self.equipped
        observed_tray, observed_board = loose, equipped
        if loose is not None and tray_partial:
            loose = (self.loose - (tray_cleared or Counter())) | loose
        if equipped is not None and board_partial:
            equipped = self.equipped | equipped
        if loose is None:
            loose = self.loose & (previous - equipped)
            # An equipped craft can be confirmed before the tray agrees.
            spent = (self.tray_at_board_read - loose) + (self.equipped - equipped)
            for item, copies in (equipped - previous).items():
                parts = Counter(recipes.get(item, ()))
                for _ in range(copies):
                    missing = parts - spent
                    if missing <= loose:
                        loose -= missing
                        spent -= parts
        if equipped is None:
            equipped = self.equipped & (previous - loose)

        self.loose, self.equipped = loose, equipped
        self.tray_seen_at = self.refresh_times(loose, self.tray_seen_at, observed_tray, captured)
        self.board_seen_at = self.refresh_times(equipped, self.board_seen_at, observed_board, captured)
        if observed_board is not None:
            self.tray_at_board_read = loose.copy()

    @staticmethod
    def refresh_times(counts: Counter, seen: dict[str, tuple[float, ...]],
                      observed: Counter | None, captured: float) -> dict[str, tuple[float, ...]]:
        latest = observed or Counter()
        return {ident: ((captured,) * min(count, latest[ident]) +
                        seen.get(ident, ())[latest[ident]:count])
                for ident, count in counts.items()}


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
