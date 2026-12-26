"""Exercise the production detector without starting Discord or AWS clients."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
import discord
from game_history import DynamoGameHistory
from tests.test_game_history import FakeTable, NOW


def load_detector():
    source = Path(__file__).resolve().parents[1] / "lounge_bot.py"
    tree = ast.parse(source.read_text())
    function = next(node for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == "get_member_game")
    namespace = {"discord": discord}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
    return namespace["get_member_game"]


class TestGameDetection(unittest.TestCase):
    def setUp(self):
        self.detect = load_detector()

    def member(self, *activities):
        return SimpleNamespace(activities=list(activities))

    def rich_game(self):
        return discord.Activity(type=discord.ActivityType.playing,
                                name="Call of Duty", application_id=123)

    def test_rich_presence_game(self):
        self.assertEqual(self.detect(self.member(self.rich_game())), "Call of Duty")

    def test_simple_game(self):
        self.assertEqual(self.detect(self.member(discord.Game(name="Marathon"))), "Marathon")

    def test_streaming_game(self):
        stream = discord.Streaming(name="Live", url="https://twitch.tv/example")
        stream.game = "Marathon"
        self.assertEqual(self.detect(self.member(stream)), "Marathon")

    def test_non_game_activity_types(self):
        for kind in (discord.ActivityType.listening, discord.ActivityType.watching,
                     discord.ActivityType.competing, discord.ActivityType.custom):
            with self.subTest(kind=kind):
                self.assertIsNone(self.detect(self.member(discord.Activity(type=kind, name="Not a game"))))

    def test_custom_status(self):
        self.assertIsNone(self.detect(self.member(discord.CustomActivity(name="Lunch"))))

    def test_empty_activities(self):
        self.assertIsNone(self.detect(self.member()))
        self.assertIsNone(self.detect(SimpleNamespace(activities=None)))

    def test_non_game_before_rich_game(self):
        activity = discord.Activity(type=discord.ActivityType.listening, name="Music")
        self.assertEqual(self.detect(self.member(activity, self.rich_game())), "Call of Duty")

    def test_detected_game_personalizes_announcement(self):
        history = DynamoGameHistory(FakeTable())
        game = self.detect(self.member(self.rich_game()))
        headline, context = history.announcement(10, 20, "Player", "Lounge", game, now=NOW)
        self.assertEqual(context, {"kind": "current", "game": "Call of Duty"})
        self.assertIn("Call of Duty", headline)
