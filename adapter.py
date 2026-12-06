"""Bridge normal conversation hooks to the single-instance ledger."""
import asyncio
from dataclasses import dataclass


@dataclass(eq=False)
class Reservation:
    turn: object
    deadline: float
    timer: asyncio.TimerHandle | None = None


class FeedAdapter:
    event_key = "astrbot_plugin_real_emoji.reservation"

    def __init__(self, ledger, text_part, timeout=120):
        self.ledger = ledger
        self.text_part = text_part
        self.timeout = timeout
        self.active = set()

    def discard(self, reservation):
        if reservation in self.active:
            self.active.remove(reservation)
            reservation.timer.cancel()
            reservation.turn.lock.release()

    def close(self):
        for reservation in tuple(self.active):
            self.discard(reservation)

    async def prepare(self, event, req, text, adult=False):
        loop = asyncio.get_running_loop()
        reservation = event.get_extra(self.event_key)
        if reservation is None:
            turn = await self.ledger.begin(event.unified_msg_origin, event.message_obj.message_id,
                                           text, adult)
            if turn is None:
                return
            reservation = Reservation(turn, loop.time() + self.timeout)
            reservation.timer = loop.call_at(reservation.deadline, self.discard, reservation)
            self.active.add(reservation)
        elif reservation not in self.active or loop.time() >= reservation.deadline:
            self.discard(reservation)
            return
        try:
            event.set_extra(self.event_key, reservation)
            hint = reservation.turn.hint
            if not any(getattr(part, "text", None) == hint for part in req.extra_user_content_parts):
                req.extra_user_content_parts.append(self.text_part(text=hint).mark_as_temp())
        except BaseException:
            self.discard(reservation)
            raise

    async def finish(self, event, context, response):
        reservation = event.get_extra(self.event_key)
        if reservation not in self.active:
            return
        # Claim exactly this reservation before any await. A slow KV write retains
        # its session lock until completion; an expired timer cannot release it.
        self.active.remove(reservation)
        reservation.timer.cancel()
        valid = asyncio.get_running_loop().time() < reservation.deadline
        success = (valid and context.run_end_reason == "completed" and not context.run_error
                   and response is not None and response.role == "assistant")
        await self.ledger.finish(reservation.turn, success)
