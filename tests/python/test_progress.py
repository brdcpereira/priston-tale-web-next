from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.progress import (  # noqa: E402
    LEVEL_MAX,
    PrestigeLedger,
    PrestigeState,
)
from server.storage import GameStorage  # noqa: E402


class PrestigeStateTests(unittest.TestCase):
    def test_default_and_unlocks(self):
        state = PrestigeState()
        self.assertFalse(state.unlocked)
        self.assertEqual(
            state.unlocks(),
            {"maps": False, "quests": False, "skills": False},
        )
        prestiged = PrestigeState(prestige=2)
        self.assertTrue(prestiged.unlocked)
        self.assertTrue(all(prestiged.unlocks().values()))

    def test_roundtrip_and_clamping(self):
        state = PrestigeState(
            prestige=3, max_level=LEVEL_MAX, exp=99, last_level=7
        )
        self.assertEqual(PrestigeState.from_dict(state.to_dict()), state)
        clamped = PrestigeState.from_dict(
            {
                "prestige": -1,
                "max_level": 99999,
                "exp": -5,
                "last_level": "x",
            }
        )
        self.assertEqual(
            clamped,
            PrestigeState(
                prestige=0, max_level=LEVEL_MAX, exp=0, last_level=0
            ),
        )
        self.assertEqual(
            PrestigeState.from_dict("invalid"), PrestigeState()
        )


class PrestigeLedgerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = GameStorage(Path(self._tmp.name))
        self.now = [1000.0]
        self.ledger = PrestigeLedger(
            self.storage, clock=lambda: self.now[0]
        )

    def tearDown(self):
        self._tmp.cleanup()

    def test_tracks_max_level(self):
        self.assertIsNone(self.ledger.observe("Hero", 200))
        self.assertIsNone(self.ledger.observe("Hero", 150))
        state = self.ledger.load("Hero")
        self.assertEqual(state.max_level, 200)
        self.assertEqual(state.last_level, 150)
        self.assertFalse(state.unlocked)

    def test_prestige_when_returning_to_level_one(self):
        self.ledger.observe("Hero", LEVEL_MAX)
        self.now[0] += 10
        event = self.ledger.observe("Hero", 1)
        self.assertIsNotNone(event)
        assert event is not None
        self.assertEqual(event.character, "Hero")
        self.assertEqual(event.prestige, 1)
        self.assertEqual(event.previous_max, LEVEL_MAX)
        self.assertEqual(event.timestamp, self.now[0])
        state = self.ledger.load("Hero")
        self.assertEqual(state.max_level, 1)
        self.assertEqual(state.prestige, 1)
        self.assertTrue(all(state.unlocks().values()))
        reloaded = PrestigeLedger(self.storage)
        self.assertEqual(reloaded.load("Hero"), state)

    def test_no_double_prestige_at_level_one(self):
        self.ledger.observe("Hero", LEVEL_MAX)
        self.ledger.observe("Hero", 1)
        self.assertIsNone(self.ledger.observe("Hero", 1))
        self.assertEqual(self.ledger.load("Hero").prestige, 1)

    def test_second_cycle(self):
        self.ledger.observe("Hero", LEVEL_MAX)
        self.ledger.observe("Hero", 1)
        self.ledger.observe("Hero", LEVEL_MAX)
        event = self.ledger.observe("Hero", 1)
        assert event is not None
        self.assertEqual(event.prestige, 2)

    def test_level_above_cap_is_clamped(self):
        self.ledger.observe("Hero", LEVEL_MAX + 500)
        self.assertEqual(self.ledger.load("Hero").max_level, LEVEL_MAX)
        self.assertIsNotNone(self.ledger.observe("Hero", 1))

    def test_corrupt_file_falls_back_to_default(self):
        path = self.storage.prestige_path("Hero")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{bad", encoding="utf-8")
        self.assertEqual(self.ledger.load("Hero"), PrestigeState())
        self.assertIsNone(self.ledger.observe("Hero", 5))

    def test_unsafe_name_is_ignored(self):
        self.assertIsNone(self.ledger.observe("../bad", 1))
        self.assertEqual(self.ledger.load("../bad"), PrestigeState())


if __name__ == "__main__":
    unittest.main()
