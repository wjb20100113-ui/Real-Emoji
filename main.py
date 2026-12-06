import time

from astrbot.api import AstrBotConfig
from astrbot.api.agents import TextPart
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Plain
from astrbot.api.provider import LLMResponse, ProviderRequest
from astrbot.api.star import Context, Star

from .adapter import FeedAdapter
from .catalog import parse
from .ledger import Ledger, Policy


def plain_offer(event):
    parts = event.get_messages()
    if not parts or not all(isinstance(part, Plain) for part in parts):
        return ""
    return "".join(part.text for part in parts)


class FoodOnly(filter.CustomFilter):
    def filter(self, event, cfg):
        return parse(plain_offer(event)) is not None


class RealEmoji(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        policy = Policy(config.get("capacity", 6), config.get("seconds_per_portion", 1800))
        self.adults = set(config.get("verified_adult_senders", []))
        self.ledger = Ledger(policy, self.get_kv_data, self.put_kv_data, time.time)
        self.adapter = FeedAdapter(self.ledger, TextPart)

    @filter.event_message_type(filter.EventMessageType.ALL)
    @filter.custom_filter(FoodOnly, False)
    async def capture(self, event: AstrMessageEvent):
        event.set_extra("real_emoji.input", plain_offer(event))

    @filter.on_llm_request()
    async def prepare(self, event: AstrMessageEvent, req: ProviderRequest):
        text = event.get_extra("real_emoji.input")
        if text is None:
            return
        identity = f"{event.platform_meta.id}:{event.get_sender_id()}"
        await self.adapter.prepare(event, req, text, identity in self.adults)

    @filter.on_agent_done()
    async def finish(self, event: AstrMessageEvent, run_context, resp: LLMResponse | None):
        await self.adapter.finish(event, run_context, resp)

    async def terminate(self):
        self.adapter.close()
