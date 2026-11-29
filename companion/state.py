"""Project Riot's response onto the small Slice 1 feed."""

from bisect import bisect_right
from math import isfinite
from typing import TypedDict

# Approximate standard TFT round starts, in seconds since the game began.
# See docs/architecture.md for provenance and limitations.
ROUND_STARTS = (
    (0, 30, 65, 100),
    (140, 175, 220, 265, 310, 355, 400),
    (445, 480, 530, 580, 630, 680, 730),
    (780, 815, 870, 925, 980, 1035, 1090),
    (1145, 1180, 1240, 1300, 1360),
    (1420, 1455, 1520, 1585, 1650),
    (1715,),
)
STAGE_STARTS = tuple(rounds[0] for rounds in ROUND_STARTS)

type Number = int | float


class LobbyPlayer(TypedDict):
    slot: int
    hp: Number | None
    level: int | None


class GameState(TypedDict):
    gold: Number | None
    hp: Number | None
    level: int | None
    xp: Number | None
    gameTimeSeconds: Number
    stageEstimate: str | None
    players: list[LobbyPlayer]


def estimate_stage(seconds: Number) -> str:
    if number(seconds, minimum=0) is None:
        raise ValueError("Game time must be finite and nonnegative")
    stage = bisect_right(STAGE_STARTS, seconds)
    round_number = bisect_right(ROUND_STARTS[stage - 1], seconds)
    return f"{stage}-{round_number}"


def object_fields(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def number(*values: object, minimum: int | None = None) -> Number | None:
    for value in values:
        if type(value) is int or (type(value) is float and isfinite(value)):
            if minimum is None or value >= minimum:
                return value
    return None


def level_number(value: object) -> int | None:
    level = number(value, minimum=1)
    if level is None or level != int(level):
        return None
    return int(level)


def health(row: dict) -> Number | None:
    return number(
        object_fields(row.get("scores")).get("health"),
        row.get("health"),
        object_fields(row.get("championStats")).get("currentHealth"),
    )


def player_ids(row: dict) -> set[str]:
    ids = {
        value for field in ("riotId", "summonerName")
        if isinstance(value := row.get(field), str) and value
    }
    name = row.get("riotIdGameName")
    tag = row.get("riotIdTagLine")
    if isinstance(name, str) and isinstance(tag, str) and name and tag:
        ids.add(f"{name}#{tag}")
    return ids


def parse_game(payload: object) -> GameState | None:
    root = object_fields(payload)
    game = object_fields(root.get("gameData"))
    active = object_fields(root.get("activePlayer"))
    mode = game.get("gameMode")
    if not isinstance(mode, str) or not (mode == "TFT" or mode.startswith("TFT_")):
        return None

    events = object_fields(root.get("events")).get("Events")
    if isinstance(events, list) and any(
        object_fields(event).get("EventName") == "GameEnd" for event in events
    ):
        return None

    seconds = number(game.get("gameTime"), minimum=0)
    if seconds is None or not active:
        return None

    gold = number(active.get("currentGold"), minimum=0)
    hp = number(object_fields(active.get("championStats")).get("currentHealth"))
    if hp is None:
        hp = health(active)
    level = level_number(active.get("level"))
    xp = number(active.get("currentXp"), active.get("experience"), minimum=0)

    players: list[LobbyPlayer] = []
    lobby = root.get("allPlayers")
    active_ids = player_ids(active)
    if isinstance(lobby, list):
        for slot, row in enumerate(lobby, start=1):
            if not isinstance(row, dict):
                continue
            row_hp = health(row)
            row_level = level_number(row.get("level"))
            if active_ids.intersection(player_ids(row)):
                if hp is None:
                    hp = row_hp
                if level is None:
                    level = row_level
                if row_hp is None:
                    row_hp = hp
                if row_level is None:
                    row_level = level
            players.append({"slot": slot, "hp": row_hp, "level": row_level})

    if gold is None and hp is None and level is None:
        return None
    return {
        "gold": gold,
        "hp": hp,
        "level": level,
        "xp": xp,
        "gameTimeSeconds": seconds,
        "stageEstimate": estimate_stage(seconds) if mode == "TFT" else None,
        "players": players,
    }
