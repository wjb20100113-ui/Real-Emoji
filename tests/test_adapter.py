import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from ..adapter import FeedAdapter
from ..ledger import Ledger, Policy


class Event:
    def __init__(self, mid, text="🍎", session="A"):
        self.message_obj = SimpleNamespace(message_id=mid)
        self.message_str = text
        self.unified_msg_origin = session
        self.extra = {}
        self.set_extra = self.extra.__setitem__
        self.get_extra = self.extra.get


class Part(SimpleNamespace):
    def mark_as_temp(self):
        self.temporary = True
        return self


class TestAdapter(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rows = {}
        self.read = AsyncMock(side_effect=self.rows.get)
        self.write = AsyncMock(side_effect=self.rows.__setitem__)
        fixture = Policy(10, 10)
        self.adapter = FeedAdapter(Ledger(fixture, self.read, self.write, lambda: 1), Part)
        self.context = SimpleNamespace(run_end_reason="completed", run_error=None)
        self.response = SimpleNamespace(role="assistant")
        self.addCleanup(self.adapter.close)

    async def prepare(self, event):
        req = SimpleNamespace(extra_user_content_parts=[])
        await self.adapter.prepare(event, req, event.message_str)
        return req

    async def finish(self, event):
        await self.adapter.finish(event, self.context, self.response)

    async def test_normal_and_duplicate_hook(self):
        event = Event("1")
        req = await self.prepare(event)
        await self.adapter.prepare(event, req, event.message_str)
        self.assertEqual(len(req.extra_user_content_parts), 1)
        self.assertTrue(req.extra_user_content_parts[0].temporary)
        self.write.assert_not_awaited()
        await self.finish(event)
        await self.finish(event)
        self.write.assert_awaited_once()

    async def test_chat(self):
        event = Event("1", "今天吃了🍎")
        self.assertFalse((await self.prepare(event)).extra_user_content_parts)
        await self.finish(event)
        self.read.assert_not_awaited()
        self.write.assert_not_awaited()

    async def test_abandoned_and_late_callback(self):
        old, new, other = Event("1"), Event("2"), Event("1", session="B")
        self.adapter.timeout = 0.04
        await self.prepare(old)
        self.adapter.timeout = 5
        waiting = asyncio.create_task(self.prepare(new))
        await self.prepare(other)
        await self.finish(other)
        await asyncio.wait_for(waiting, 1)
        await self.finish(old)
        self.assertNotIn("ledger/v2/A", self.rows)
        self.assertFalse((await self.prepare(old)).extra_user_content_parts)
        await self.finish(new)
        self.assertEqual(self.rows["ledger/v2/A"]["fullness"]["value"], 1)

    async def test_expiry_before_timer_dispatch(self):
        event = Event("expired")
        self.adapter.timeout = 0
        await self.prepare(event)
        await self.finish(event)
        self.write.assert_not_awaited()

    async def test_cancelled_runner(self):
        failed, following = Event("1"), Event("2")
        await self.prepare(failed)
        await self.adapter.finish(failed, SimpleNamespace(run_end_reason="cancelled", run_error=None), None)
        await asyncio.wait_for(self.prepare(following), 1)
        await self.finish(following)
        self.write.assert_awaited_once()
