#!/usr/bin/env python3
"""Checks for the printed number check (scripts/check_printed_stats.py). No network."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_printed_stats import (
    CATALOG_FIELDS,
    COST_NAMES,
    FIELDS,
    NOT_IN_CATALOG,
    breaker_problems,
    catalog_numbers,
    compare_all,
    compare_card,
    load_cards,
    render,
)
from data_paths import CATALOG_NUMBERS_PATH

DOCUMENT = json.loads(CATALOG_NUMBERS_PATH.read_text(encoding="utf-8"))
CARDS = load_cards()
ICE = {"id": "wall", "type": "ice", "rezCost": 2, "strength": 1}
ICE_CATALOG = {"cost": 2, "strength": 1}


def problems(card: dict, catalog: dict, exceptions: dict | None = None) -> list[str]:
    return compare_card(card, catalog, exceptions or {})[1]


def test_equal_numbers_pass() -> None:
    assert compare_card(ICE, ICE_CATALOG, {}) == (2, [])


def test_wrong_number_fails() -> None:
    assert problems({**ICE, "strength": 2}, ICE_CATALOG) == [
        "wall: strength is 2, the catalog has 1"
    ]


def test_missing_number_fails() -> None:
    card = {key: value for key, value in ICE.items() if key != "strength"}
    assert problems(card, ICE_CATALOG) == [
        "wall: strength is missing, the catalog has 1"
    ]


def test_new_null_fails() -> None:
    assert problems(ICE, {"cost": 2}) == [
        "wall: strength is 1, the catalog has no number"
    ]


def test_cost_under_the_wrong_name_fails() -> None:
    card = {"id": "wall", "type": "ice", "playCost": 2, "strength": 1}
    assert problems(card, ICE_CATALOG) == [
        "wall: playCost is 2, the catalog has no number",
        "wall: rezCost is missing, the catalog has 2",
    ]
    agenda = {"id": "plan", "type": "agenda"}
    assert problems(agenda, {"cost": 3}) == ["plan: cost is missing, the catalog has 3"]


def test_exception_covers_only_its_own_number() -> None:
    known = {("wall", "strength"): (0, "prints X")}
    assert problems({**ICE, "strength": 0}, {"cost": 2}, known) == []
    assert problems({**ICE, "strength": 1}, {"cost": 2}, known) == [
        "wall: strength is 1, the catalog has no number"
    ]
    assert problems({**ICE, "strength": 0}, {"cost": 2, "strength": 0}, known) == [
        "wall: strength is now 0 in the catalog; remove it from NOT_IN_CATALOG"
    ]


def test_breaker_record_repeats_the_strength() -> None:
    def breaker(strength: int) -> dict:
        record = {"field": "breaker", "value": {"strength": strength}}
        return {"id": "axe", "strength": 2, "abilities": [{"declaration": record}]}

    assert breaker_problems(breaker(2)) == []
    assert breaker_problems(breaker(0)) == [
        "axe: the breaker record has strength 0, the card has 2"
    ]


def test_stale_exception_and_unknown_card_fail() -> None:
    document = {"ref": "a", "cards": {}}
    assert compare_all([ICE], document, "a", {("gone", "strength"): (0, "")})[1] == [
        "wall: not in the catalog copy",
        "gone: no longer has strength; remove it from NOT_IN_CATALOG",
    ]


def test_copy_from_another_commit_fails() -> None:
    found = compare_all([], {"ref": "a", "cards": {}}, "b", {})[1]
    assert len(found) == 1 and "the pin is b" in found[0], found


def test_copy_leaves_out_null_and_round_trips() -> None:
    raw = {"wall": {"cost": 2, "strength": None, "text": "End the run."}}
    text = render("a", catalog_numbers(raw))
    assert json.loads(text)["cards"] == {"wall": {"cost": 2}}
    assert render(DOCUMENT["ref"], DOCUMENT["cards"]) == CATALOG_NUMBERS_PATH.read_text(
        encoding="utf-8"
    )


def test_every_number_raised_by_one_is_caught() -> None:
    """On the real cards: no printed number can move without a failure."""
    seen = set()
    for card in CARDS:
        for field in (*COST_NAMES, *FIELDS):
            if type(card.get(field)) is not int:
                continue
            seen.add(field)
            wrong = copy.copy(card)
            wrong[field] += 1
            found = compare_all([wrong], DOCUMENT, DOCUMENT["ref"], NOT_IN_CATALOG)[1]
            assert any(
                line.startswith(f"{card['id']}: {field} is {wrong[field]},")
                for line in found
            ), (card["id"], field)
    assert seen == {*COST_NAMES, *FIELDS}, seen
    assert set(CATALOG_FIELDS) == {"cost", *FIELDS.values()}


def main() -> int:
    tests = [
        value for name, value in sorted(globals().items()) if name.startswith("test_")
    ]
    for test in tests:
        test()
    print(f"check_printed_stats: {len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
