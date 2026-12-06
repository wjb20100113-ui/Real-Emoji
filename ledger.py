"""Transactional per-session feeding ledger, scoped to one plugin instance."""
import asyncio
import json
import math
from collections import OrderedDict
from dataclasses import dataclass
from weakref import WeakValueDictionary

from .catalog import ALCOHOL, BLOCKED, FOODS, parse


@dataclass
class Policy:
    capacity: float = 6
    seconds_per_portion: float = 1800

    def __post_init__(self):
        for value in (self.capacity, self.seconds_per_portion):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("capacity and seconds_per_portion must be positive and finite")

    def evaluate(self, state, food, count, adult, now):
        level = state["fullness"]
        stamp = max(now, level["updated"])
        current = max(0, level["value"] - (stamp - level["updated"]) / self.seconds_per_portion)
        facts = dict(food=food, quantity=count, fullness=current, favorites=state["favorites"])
        update = None
        if food in BLOCKED:
            decision = "拒收此物"
        elif food in ALCOHOL and not adult:
            decision = "拒收酒类"
            if food == "🍷":
                facts["alternative"] = "🧃"
        elif current + count > self.capacity:
            decision = "拒收：会吃撑"
        else:
            decision = "接受"
            eaten = state["eaten"]
            consecutive = count
            if current > 0 and eaten["last"] == food:
                consecutive += eaten["consecutive"]
            facts.update(fullness=current + count, consecutive=consecutive,
                         above_suggestion=consecutive > FOODS[food]["suggested"],
                         previously_eaten=food in eaten["foods"])
            update = dict(fullness=dict(value=current + count, updated=stamp),
                          eaten=dict(foods=list(dict.fromkeys([*eaten["foods"], food])),
                                     last=food, consecutive=consecutive), favorites=state["favorites"])
        if food in FOODS:
            facts.update(FOODS[food])
        facts["decision"] = decision
        return facts, update


@dataclass
class Turn:
    key: str
    message_id: str
    lock: asyncio.Lock
    hint: str
    update: dict | None


class Ledger:
    def __init__(self, policy, read, write, clock):
        self.policy = policy
        self.read = read
        self.write = write
        self.clock = clock
        self.locks = WeakValueDictionary()
        self.seen = OrderedDict()

    async def begin(self, session, message_id, text, adult=False):
        offer = parse(text)
        if not offer or not session or not message_id:
            return None
        key = "ledger/v2/" + session
        lock = self.locks.setdefault(key, asyncio.Lock())
        await lock.acquire()
        try:
            if (key, message_id) in self.seen:
                lock.release()
                return None
            now = self.clock()
            state = await self.read(key, None)
            if state is None:
                state = dict(fullness=dict(value=0, updated=now), eaten=dict(foods=[], last=None, consecutive=0), favorites=[None]*3)
            facts, update = self.policy.evaluate(state, *offer, adult, now)
            hint = ("依照账本判定即兴回应。拒收时不要描述吃下；超过建议量时表现吃撑感。"
                    + json.dumps(facts, ensure_ascii=False))
            return Turn(key, message_id, lock, hint, update)
        except BaseException:
            lock.release()
            raise

    async def finish(self, turn, completed):
        try:
            if completed:
                if turn.update is not None:
                    await self.write(turn.key, turn.update)
                self.seen[turn.key, turn.message_id] = True
                if len(self.seen) > 2048:
                    self.seen.popitem(last=False)
        finally:
            turn.lock.release()
