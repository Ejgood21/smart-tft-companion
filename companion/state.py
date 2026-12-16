"""Values admitted by the HUD reader and the original feed's game object."""

from dataclasses import dataclass
from time import perf_counter
from typing import Literal, TypedDict

type Field = Literal["gold", "hp", "level", "stage", "xp"]
type Value = int | str
FIELDS: tuple[Field, ...] = ("gold", "hp", "level", "stage")
HUD_FIELDS: tuple[Field, ...] = (*FIELDS, "xp")
FRESH_SECONDS = 2.5
MAX_ANALYSIS_AGE = 4.0


class GameState(TypedDict):
    gold: int | None
    hp: int | None
    level: int | None
    stage: str | None
    stageEstimate: str | None
    xp: str | None
    gameTimeSeconds: None
    players: list[object]


@dataclass(frozen=True)
class Reading:
    value: Value | None = None
    confidence: float = 0.0


@dataclass(frozen=True)
class Vote:
    reading: Reading
    captured: float
    confirmed: bool
    missed: bool = False


class ConfirmReadings:
    """Require two agreeing frames for new values and reacquire after one miss."""

    def __init__(self, fields: tuple[str, ...] = HUD_FIELDS) -> None:
        self._fields = fields
        self._votes: dict[str, Vote] = {}

    def reset(self) -> None:
        self._votes.clear()

    def update(self, readings: dict[str, Reading], captured: float | None = None) -> dict[str, Reading]:
        if captured is None:
            captured = perf_counter()
        confirmed = {}
        for field in self._fields:
            current = readings.get(field, Reading())
            vote = self._votes.get(field)
            if vote and not 0 <= captured - vote.captured < FRESH_SECONDS:
                vote = None
            if current.value is None:
                # Keep evidence for one frame. A missing value still goes stale immediately.
                if vote and vote.confirmed and not vote.missed:
                    self._votes[field] = Vote(vote.reading, vote.captured, confirmed=True, missed=True)
                else:
                    self._votes.pop(field, None)
                confirmed[field] = current
            elif vote and current.value == vote.reading.value:
                self._votes[field] = Vote(current, captured, confirmed=True)
                confirmed[field] = Reading(current.value, min(current.confidence, vote.reading.confidence))
            else:
                self._votes[field] = Vote(current, captured, confirmed=False)
                confirmed[field] = Reading(confidence=current.confidence)
        return confirmed


def game_state(readings: dict[Field, Reading]) -> GameState:
    stage = readings["stage"].value
    return {
        "gold": readings["gold"].value,
        "hp": readings["hp"].value,
        "level": readings["level"].value,
        "stage": stage,
        "stageEstimate": stage,  # Compatibility with Slice 1 consumers.
        "xp": readings.get("xp", Reading()).value,
        "gameTimeSeconds": None,
        "players": [],
    }
