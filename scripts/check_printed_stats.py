#!/usr/bin/env python3
"""Compare every printed number on a card with the pinned official catalog.

Each rules file's cost, strength, trash cost, memory cost, agenda points,
advancement requirement, influence, deck size, influence limit, link and deck
limit must equal the number the Null Signal catalog gives for that card at the
pinned commit (bookkeeping/nsg-catalog-pin.json).

The catalog itself is not in this repository, so its numbers are kept in
bookkeeping/catalog-numbers.json, a generated copy marked with the commit it
came from. The everyday check reads that copy and needs no network. It fails
when:

- a number differs, or only one of the two sides has it;
- a card is missing from the copy;
- the copy was made at another commit than the pin;
- an icebreaker's `breaker` record holds another strength than the card's;
- an entry in NOT_IN_CATALOG no longer describes a real difference.

CI also runs --verify when a pull request changes the copy or the pin: it
downloads the pinned catalog and fails unless the copy is exactly what --write
would make, so the copy cannot be edited by hand to suit a card file.

    python3 scripts/check_printed_stats.py            # compare the cards
    python3 scripts/check_printed_stats.py --write    # remake the copy
    python3 scripts/check_printed_stats.py --verify   # check the copy itself
"""

from __future__ import annotations

import argparse
import json
import sys

from data_paths import CATALOG_NUMBERS_PATH, ROOT, RULES
from nsg_catalog import load_pin, load_v2_cards, nsg_id

REGENERATE = "python3 scripts/check_printed_stats.py --write"

# Rules-file field -> catalog field.
FIELDS = {
    "strength": "strength",
    "trashCost": "trash_cost",
    "memoryCost": "memory_cost",
    "agendaPoints": "agenda_points",
    "advancementRequirement": "advancement_requirement",
    "influence": "influence_cost",
    "minimumDeckSize": "minimum_deck_size",
    "influenceLimit": "influence_limit",
    "link": "base_link",
    "deckLimit": "deck_limit",
}
# The catalog has one `cost`. Here its name says how the card is paid for.
COST_FIELD = {
    "operation": "playCost",
    "event": "playCost",
    "ice": "rezCost",
    "asset": "rezCost",
    "upgrade": "rezCost",
    "hardware": "installCost",
    "program": "installCost",
    "resource": "installCost",
}
COST_NAMES = ("playCost", "rezCost", "installCost")
CATALOG_FIELDS = ("cost", *FIELDS.values())

# Numbers a rules file has and the catalog does not, each read from the card's
# printed text: (card id, field) -> (our number, why).
PRINTS_X = "prints X; 0 stands in for it"
NOT_IN_CATALOG: dict[tuple[str, str], tuple[int, str]] = {
    ("ad-blitz", "playCost"): (0, PRINTS_X),
    ("bribery", "playCost"): (0, PRINTS_X),
    ("brute-force-hack", "playCost"): (0, PRINTS_X),
    ("bug-out-bag", "installCost"): (0, PRINTS_X),
    ("darwin", "strength"): (0, PRINTS_X),
    ("psychographics", "playCost"): (0, PRINTS_X),
    ("recruiting-trip", "playCost"): (0, PRINTS_X),
    ("surveyor", "strength"): (0, PRINTS_X),
    ("backroom-machinations", "agendaPoints"): (
        1,
        'an operation: "as an agenda worth 1 agenda point"',
    ),
    ("myoshu", "agendaPoints"): (
        2,
        'an operation: "as an agenda worth 2 agenda points"',
    ),
}


def catalog_numbers(cards: dict[str, dict]) -> dict[str, dict[str, int]]:
    """The numbers of every catalog card. A null or missing field is left out."""
    return {
        card_id: {
            field: record[field]
            for field in CATALOG_FIELDS
            if record.get(field) is not None
        }
        for card_id, record in sorted(cards.items())
    }


def render(ref: str, cards: dict[str, dict[str, int]]) -> str:
    """The copy as text, one card per line so a catalog bump diffs by card."""
    note = f"Generated from the pinned Null Signal catalog by `{REGENERATE}`. Never edit by hand."
    lines = [
        f"    {json.dumps(card_id)}: {json.dumps(numbers)}"
        for card_id, numbers in cards.items()
    ]
    return (
        f'{{\n  "_comment": {json.dumps(note)},\n  "ref": {json.dumps(ref)},\n'
        '  "cards": {\n' + ",\n".join(lines) + "\n  }\n}\n"
    )


def compare_card(
    card: dict, catalog: dict[str, int], exceptions: dict
) -> tuple[int, list[str]]:
    """How many numbers were compared, and each problem."""
    card_id, kind = card["id"], card["type"]
    pairs = dict(FIELDS)
    # A cost under the wrong name reads as one number missing and one extra.
    cost_field = COST_FIELD.get(kind, "cost")
    pairs[cost_field] = "cost"
    problems: list[str] = []
    compared = 0
    for field in dict.fromkeys((*COST_NAMES, *pairs)):
        ours = card.get(field)
        theirs = catalog.get(pairs[field]) if field in pairs else None
        if ours is None and theirs is None:
            continue
        compared += 1
        known = exceptions.get((card_id, field))
        if known and theirs is not None:
            problems.append(
                f"{card_id}: {field} is now {theirs} in the catalog; "
                "remove it from NOT_IN_CATALOG"
            )
        # `type` too: True == 1 in Python, and 2.0 == 2.
        if type(ours) is type(theirs) and ours == theirs:
            continue
        if known and theirs is None and type(ours) is int and ours == known[0]:
            continue
        if theirs is None:
            problems.append(f"{card_id}: {field} is {ours}, the catalog has no number")
        elif ours is None:
            problems.append(f"{card_id}: {field} is missing, the catalog has {theirs}")
        else:
            problems.append(f"{card_id}: {field} is {ours}, the catalog has {theirs}")
    return compared, problems


def breaker_problems(card: dict) -> list[str]:
    """A breaker record repeats the card's strength, so the two must be equal."""
    problems = []
    for ability in card.get("abilities") or []:
        declaration = ability.get("declaration") or {}
        if declaration.get("field") != "breaker":
            continue
        strength = declaration["value"].get("strength")
        if strength != card.get("strength"):
            problems.append(
                f"{card['id']}: the breaker record has strength {strength}, "
                f"the card has {card.get('strength')}"
            )
    return problems


def compare_all(
    cards: list[dict], document: dict, pin_ref: str, exceptions: dict
) -> tuple[int, list[str]]:
    if document.get("ref") != pin_ref:
        return 0, [
            f"the copy was made at {document.get('ref')}, the pin is {pin_ref}. "
            f"Run `{REGENERATE}`"
        ]
    total, problems = 0, []
    fields_by_id = {}
    for card in cards:
        fields_by_id[card["id"]] = card
        numbers = document["cards"].get(nsg_id(card["id"]))
        if numbers is None:
            problems.append(f"{card['id']}: not in the catalog copy")
            continue
        compared, found = compare_card(card, numbers, exceptions)
        total += compared
        problems += found + breaker_problems(card)
    for card_id, field in sorted(exceptions):
        if fields_by_id.get(card_id, {}).get(field) is None:
            problems.append(
                f"{card_id}: no longer has {field}; remove it from NOT_IN_CATALOG"
            )
    return total, problems


def load_cards() -> list[dict]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(RULES.glob("*/*/*.json"))
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="remake the copy")
    mode.add_argument(
        "--verify", action="store_true", help="check the copy against the catalog"
    )
    args = parser.parse_args(argv)
    name = CATALOG_NUMBERS_PATH.relative_to(ROOT)
    pin_ref = load_pin()["ref"]

    if args.write or args.verify:
        text = render(pin_ref, catalog_numbers(load_v2_cards()))
        if args.write:
            CATALOG_NUMBERS_PATH.write_text(text, encoding="utf-8")
            print(f"wrote {name}")
        elif CATALOG_NUMBERS_PATH.read_text(encoding="utf-8") != text:
            print(f"{name} is not what the pinned catalog says. Run `{REGENERATE}`.")
            return 1
        else:
            print(f"{name} matches the catalog at {pin_ref}")
        return 0

    document = json.loads(CATALOG_NUMBERS_PATH.read_text(encoding="utf-8"))
    cards = load_cards()
    total, problems = compare_all(cards, document, pin_ref, NOT_IN_CATALOG)
    for line in problems:
        print(line)
    if problems:
        print(f"{len(problems)} printed number problem(s)")
        return 1
    print(
        f"{total} printed numbers on {len(cards)} cards match the catalog "
        f"({len(NOT_IN_CATALOG)} known exceptions)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
