"""Invoke the registered handlers using synthetic inputs and official SDK objects."""
import asyncio
from unittest.mock import AsyncMock

from astrbot.api.agents import ContextWrapper, TextPart
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Face, Plain
from astrbot.api.provider import LLMResponse, ProviderRequest
from astrbot.core.platform.astrbot_message import AstrBotMessage, MessageMember, MessageType
from astrbot.core.platform.platform_metadata import PlatformMetadata
from astrbot.core.star.star_handler import EventType, star_handlers_registry

from ..main import RealEmoji


async def main():
    plugin = RealEmoji(None, {})
    plugin.ledger.read = AsyncMock(return_value=None)
    plugin.ledger.write = AsyncMock()
    handlers = {h.handler_name: h for h in star_handlers_registry
                if h.handler_module_path == RealEmoji.__module__}
    capture = handlers["capture"]
    assert capture.event_type == EventType.AdapterMessageEvent
    assert any(isinstance(f, filter.EventMessageTypeFilter) and f.event_message_type == filter.EventMessageType.ALL
               for f in capture.event_filters)
    assert handlers["prepare"].event_type == EventType.OnLLMRequestEvent
    assert handlers["finish"].event_type == EventType.OnAgentDoneEvent
    for n, (segments, matched) in enumerate([
            ([Plain("🌶️"), Plain(":hot_pepper:")], True),
            ([Plain("说说🍬")], False), ([Face(id=1)], False),
            ([Plain("🍎"), Face(id=1)], False)]):
        msg = AstrBotMessage()
        msg.type = MessageType.FRIEND_MESSAGE if n % 2 == 0 else MessageType.GROUP_MESSAGE
        msg.sender = MessageMember("sample", "fixture")
        msg.message, msg.message_id = segments, str(n)
        event = AstrMessageEvent("fixture", msg, PlatformMetadata("aiocqhttp", "test", "fixture"), "room")
        passed = all(f.filter(event, {}) for f in capture.event_filters)
        assert passed == matched
        if passed:
            await capture.handler(plugin, event)
        req = ProviderRequest(prompt="fixture", system_prompt="unchanged")
        await handlers["prepare"].handler(plugin, event, req)
        assert bool(req.extra_user_content_parts) == matched and req.system_prompt == "unchanged"
        if matched:
            part, = req.extra_user_content_parts
            assert isinstance(part, TextPart) and '"quantity": 2' in part.text
        await handlers["finish"].handler(plugin, event, ContextWrapper(context=None, run_end_reason="completed"),
                                         LLMResponse(role="assistant", completion_text="fixture"))
    plugin.ledger.write.assert_awaited_once()
    await plugin.terminate()
    print("PASS: registered ALL + food filter, request, done; four SDK message chains")


if __name__ == "__main__":
    asyncio.run(main())
