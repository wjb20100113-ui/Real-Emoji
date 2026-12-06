"""Exact, whole-message recognition. Repetitions must name the same food."""
import json
import re
from pathlib import Path

FOODS = json.loads(Path(__file__).with_name("foods.json").read_text(encoding="utf-8"))
BLOCKED = {"🚫", "💩"}
ALCOHOL = {"🍷", "🍺", "🍶"}
ALIASES = dict(zip(
    "candy coffee eggplant hot_pepper strawberry apple banana bread ramen pizza icecream doughnut bubble_tea grapes watermelon peach pineapple pear cherries carrot cucumber corn rice sushi dumpling hamburger cookie cake beverage_box wine_glass beer sake no_entry_sign poop".split(),
    "🍬☕🍆🌶🍓🍎🍌🍞🍜🍕🍦🍩🧋🍇🍉🍑🍍🍐🍒🥕🥒🌽🍚🍣🥟🍔🍪🍰🧃🍷🍺🍶🚫💩",
    strict=True))
ALIASES.update(soft_ice_cream="🍦", shortcake="🍰")
TOKEN = re.compile(r":([a-z_]+):|([" + "".join(FOODS.keys() | BLOCKED) + r"])[\ufe0e\ufe0f]?")


def parse(text):
    text = text.strip()
    pos = count = 0
    food = None
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        match = TOKEN.match(text, pos)
        if not match:
            return None
        token = match[2] or ALIASES.get(match[1])
        if token is None or (food is not None and token != food):
            return None
        food = token
        count += 1
        pos = match.end()
    return (food, count) if count else None
