import unittest
from unittest.mock import AsyncMock

from ..catalog import FOODS, parse
from ..ledger import Ledger, Policy


class FeedingRules(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 10
        self.rows = {}
        self.write = AsyncMock(side_effect=self.rows.__setitem__)
        self.ledger = Ledger(Policy(3, 10), AsyncMock(side_effect=self.rows.get), self.write, lambda: self.now)
        self.seq = 0

    async def feed(self, text, adult=False):
        self.seq += 1
        turn = await self.ledger.begin("A", str(self.seq), text, adult)
        await self.ledger.finish(turn, True)
        return turn.hint

    def test_exact_unicode_and_aliases(self):
        for s in ("🌶🌶️", ":hot_pepper: 🌶︎"):
            self.assertEqual(parse(s), ("🌶", 2))
        for s in ("吃🌶", ":hot_pepper:!", "🍎🍬", "🍎‍🍎", "🍎️️", ":unknown:", ""):
            self.assertIsNone(parse(s))
        for food in FOODS:
            self.assertEqual(parse(food), (food, 1))

    async def test_capacity_decay_and_repeated_pepper(self):
        self.assertIn('"above_suggestion": true', await self.feed("🌶🌶"))
        self.assertIn('"consecutive": 3', await self.feed(":hot_pepper:"))
        self.assertIn("会吃撑", await self.feed("🍎"))
        self.now += 9
        self.assertIn("会吃撑", await self.feed("🍎"))
        self.now += 1
        self.assertIn("接受", await self.feed("🍎"))
        self.now -= 2
        self.assertIn("会吃撑", await self.feed("🍎"))
        self.now += 100
        self.assertIn("接受", await self.feed("🍎🍎🍎"))
        state = self.rows["ledger/v2/A"]
        self.assertEqual(set(state), {"eaten","favorites","fullness"})
        self.assertEqual(state["eaten"]["foods"], ["🌶","🍎"])
        self.assertEqual(state["favorites"], [None]*3)

    async def test_interdictions(self):
        for token in ("🚫", "💩", "🍺", "🍶"):
            self.assertIn("拒收", await self.feed(token))
        self.assertIn("🧃", await self.feed("🍷"))
        self.write.assert_not_awaited()
        self.assertIn("接受", await self.feed("🍷", True))

    async def test_favorites_and_retry(self):
        self.rows["ledger/v2/A"] = dict(fullness=dict(value=0, updated=0), eaten=dict(foods=[], last=None, consecutive=0), favorites=["🍆",None,None])
        self.write.side_effect = OSError("test")
        with self.assertRaises(OSError):
            await self.feed("🍬")
        self.assertFalse(self.rows["ledger/v2/A"]["eaten"]["foods"])
        self.write.side_effect = self.rows.__setitem__
        await self.feed("🍬")
        self.assertEqual(self.rows["ledger/v2/A"]["favorites"], ["🍆",None,None])
        self.assertIsNone(await self.ledger.begin("A", str(self.seq), "🍬"))
