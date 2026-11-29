import json
from pathlib import Path
import unittest

from companion.state import estimate_stage, parse_game

FIXTURES = Path(__file__).with_name("fixtures")


class StageTests(unittest.TestCase):
    def test_round_and_stage_boundaries(self):
        for seconds, stage in (
            (0, "1-1"),
            (29.999, "1-1"),
            (30, "1-2"),
            (139.999, "1-4"),
            (140, "2-1"),
            (300, "2-4"),
            (444.999, "2-7"),
            (445, "3-1"),
            (502.75, "3-2"),
            (780, "4-1"),
            (1145, "5-1"),
            (1420, "6-1"),
            (1715, "7-1"),
            (3600, "7-1"),
        ):
            with self.subTest(seconds=seconds):
                self.assertEqual(estimate_stage(seconds), stage)

    def test_invalid_game_time(self):
        for seconds in (-1, float("nan"), float("inf"), True, None):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                estimate_stage(seconds)


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.game = json.loads((FIXTURES / "allgamedata.tft.json").read_bytes())

    def test_tft_payload_projection(self):
        result = parse_game(self.game)
        self.assertEqual(result, {
            "gold": 42,
            "hp": 86,
            "level": 6,
            "xp": 10,
            "gameTimeSeconds": 502.75,
            "stageEstimate": "3-2",
            "players": [
                {"slot": 1, "hp": 86, "level": 6},
                {"slot": 2, "hp": 92, "level": 6},
                {"slot": 3, "hp": 73, "level": 5},
                {"slot": 4, "hp": 100, "level": 5},
                {"slot": 5, "hp": 64, "level": 6},
                {"slot": 6, "hp": 94, "level": 6},
                {"slot": 7, "hp": 81, "level": 5},
                {"slot": 8, "hp": 67, "level": 6},
            ],
        })

    def test_zero_and_missing_values_are_distinct(self):
        self.game["activePlayer"].update(
            currentGold=0, championStats={"currentHealth": 0}, currentXp=None
        )
        self.game["allPlayers"][1]["scores"] = {"wardScore": 14}
        self.game["allPlayers"][1]["level"] = False
        result = parse_game(self.game)
        self.assertEqual((result["gold"], result["hp"], result["level"]), (0, 0, 6))
        self.assertIsNone(result["xp"])
        self.assertEqual(result["players"][1], {"slot": 2, "hp": None, "level": None})

    def test_local_row_fallback_preserves_signed_health(self):
        self.game["activePlayer"] = {
            "riotIdGameName": "Fixture", "riotIdTagLine": "0001", "experience": 0
        }
        self.game["allPlayers"][0]["scores"] = {"health": -4}
        result = parse_game(self.game)
        self.assertEqual((result["gold"], result["hp"], result["level"], result["xp"]), (None, -4, 6, 0))

    def test_active_metrics_can_fill_the_local_lobby_row(self):
        self.game["allPlayers"][0] = {"riotId": "Fixture#0001"}
        result = parse_game(self.game)
        self.assertEqual(result["players"][0], {"slot": 1, "hp": 86, "level": 6})

    def test_alternate_tft_mode_has_no_standard_stage_estimate(self):
        self.game["gameData"]["gameMode"] = "TFT_TURBO"
        self.assertIsNone(parse_game(self.game)["stageEstimate"])

    def test_non_tft_response_is_ignored(self):
        recorded = json.loads((FIXTURES / "allgamedata.riot-sample.json").read_bytes())
        self.assertIsNone(parse_game(recorded))

    def test_ended_match_is_ignored_even_with_metrics(self):
        self.game["events"]["Events"].append({"EventName": "GameEnd"})
        self.assertIsNone(parse_game(self.game))

    def test_missing_active_player_or_invalid_time_is_ignored(self):
        self.assertIsNone(parse_game({}))
        self.game["gameData"]["gameTime"] = "502.75"
        self.assertIsNone(parse_game(self.game))
        self.game["gameData"]["gameTime"] = 502.75
        self.game["activePlayer"] = None
        self.assertIsNone(parse_game(self.game))
