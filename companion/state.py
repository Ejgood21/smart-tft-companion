"""Values admitted by the HUD reader and the original feed's game object."""

from dataclasses import dataclass
from typing import Literal, TypedDict

type Field = Literal["gold", "hp", "level", "stage"]
type Value = int | str
FIELDS: tuple[Field, ...] = ("gold", "hp", "level", "stage")


class GameState(TypedDict):
    gold: int | None
    hp: int | None
    level: int | None
    stage: str | None
    stageEstimate: str | None
    xp: None
    gameTimeSeconds: None
    players: list[object]


@dataclass(frozen=True)
class Reading:
    value: Value | None = None
    confidence: float = 0.0


class ConfirmReadings:
    """Require consecutive independent frames before publishing a value."""

    def __init__(self) -> None:
        self.previous: dict[Field, Reading] = {}

    def update(self, readings: dict[Field, Reading]) -> dict[Field, Reading]:
        confirmed = {}
        for field in FIELDS:
            current = readings.get(field, Reading())
            previous = self.previous.get(field, Reading())
            if current.value is not None and current.value == previous.value:
                confirmed[field] = Reading(current.value, min(current.confidence, previous.confidence))
            else:
                confirmed[field] = Reading(confidence=current.confidence)
        self.previous = readings
        return confirmed


def game_state(readings: dict[Field, Reading]) -> GameState:
    stage = readings["stage"].value
    return {
        "gold": readings["gold"].value,
        "hp": readings["hp"].value,
        "level": readings["level"].value,
        "stage": stage,
        "stageEstimate": stage,  # Compatibility with Slice 1 consumers.
        "xp": None,
        "gameTimeSeconds": None,
        "players": [],
    }
