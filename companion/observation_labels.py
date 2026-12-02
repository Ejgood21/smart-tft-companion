"""Local names and prices for confirming read-only screen observations."""

from functools import lru_cache
import json
from pathlib import Path

from .live_data import Champion


@lru_cache
def labels() -> tuple[dict[str, str], tuple[Champion, ...]]:
    path = Path(__file__).with_name("observation_labels.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["components"], tuple(Champion(*row) for row in data["champions"])
