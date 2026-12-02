#!/usr/bin/env python3
"""Unit checks for validate_cards.py rules. No network."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location(
    "validate_cards", SCRIPTS / "validate_cards.py"
)
assert spec and spec.loader
validate_cards = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(SCRIPTS))
spec.loader.exec_module(validate_cards)


def paid(label: str, cost: dict) -> dict:
    return {"class": "paid", "rule": "9.3.7b", "label": label, "cost": cost}


def test_lose_click_cost_is_lose_clicks() -> None:
    check = validate_cards._lose_click_cost_error
    assert (
        check(paid("Lose [click]: Break 1 subroutine on Markus 1.0", {"loseClicks": 1}))
        is None
    )
    assert (
        check(
            paid(
                "Once per turn → Lose [click][click]: Break 1 subroutine",
                {"loseClicks": 2},
            )
        )
        is None
    )


def test_lose_click_cost_written_as_clicks_fails() -> None:
    check = validate_cards._lose_click_cost_error
    err = check(paid("Lose [click]: Break 1 subroutine on Markus 1.0", {"clicks": 1}))
    assert err and "loseClicks" in err, err
    err = check(
        paid(
            "Once per turn → Lose [click][click]: Break 1 subroutine", {"loseClicks": 1}
        )
    )
    assert err and "loses 2" in err, err


def test_click_cost_is_not_a_lose_click_cost() -> None:
    check = validate_cards._lose_click_cost_error
    assert check(paid("[click]: Gain 3[credit].", {"clicks": 1})) is None
    # "lose" inside the effect text is not the cost.
    assert check(paid("[click]: The Runner loses [click].", {"clicks": 1})) is None


def static(field: str) -> dict:
    return {
        "class": "static",
        "rule": "9.3.7a",
        "declaration": {"field": field, "value": True},
    }


def test_play_gate_on_hardware_with_paid_ability_fails() -> None:
    # Unregistered S&W '35 as cards v1.147.22 wrote it: the static play gate
    # never stopped its paid ability.
    check = validate_cards._play_gate_on_used_card_error
    card = {
        "type": "hardware",
        "abilities": [
            static("playRequiresSuccessfulHqRunThisTurn"),
            paid("[click][click]: Trash 1 rezzed bioroid", {"clicks": 2}),
        ],
    }
    err = check(card)
    assert err and "paid abilities" in err, err


def test_use_restriction_on_paid_ability_passes() -> None:
    check = validate_cards._play_gate_on_used_card_error
    ability = paid("[click][click]: Trash 1 rezzed bioroid", {"clicks": 2})
    ability["requiresSuccessfulHqRunThisTurn"] = True
    assert check({"type": "hardware", "abilities": [ability]}) is None


def test_play_gate_on_event_passes() -> None:
    check = validate_cards._play_gate_on_used_card_error
    card = {
        "type": "event",
        "abilities": [static("playRequiresSuccessfulHqRunThisTurn")],
    }
    assert check(card) is None


def ice_break(action: dict, **extra: object) -> dict:
    return {
        "class": "paid",
        "rule": "9.3.7b",
        "label": "3¢: Break 1 subroutine on N-Pot",
        "cost": {"credits": 3},
        "windows": ["encounter_paw"],
        "instructions": {"op": "do", "action": action},
        **extra,
    }


def test_ice_break_is_runner_self_break() -> None:
    check = validate_cards._ice_self_break_error
    ice = {"type": "ice"}
    good = ice_break(
        {"kind": "break_subroutine_on_self", "amount": 1}, usableByRunnerOnSelfIce=True
    )
    assert check(ice, good) is None


def test_ice_break_written_as_host_break_fails() -> None:
    check = validate_cards._ice_self_break_error
    err = check({"type": "ice"}, ice_break({"kind": "break_host_subroutine"}))
    assert err and "break_subroutine_on_self" in err, err


def test_ice_self_break_needs_runner_flag() -> None:
    check = validate_cards._ice_self_break_error
    err = check(
        {"type": "ice"}, ice_break({"kind": "break_subroutine_on_self", "amount": 1})
    )
    assert err and "usableByRunnerOnSelfIce" in err, err


def test_program_host_break_is_not_ice() -> None:
    check = validate_cards._ice_self_break_error
    assert (
        check({"type": "program"}, ice_break({"kind": "break_host_subroutine"})) is None
    )


FALSE_LEAD_TEXT = {
    "strippedTitle": "False Lead",
    "strippedText": "Forfeit this agenda: If the Runner has 2 or more click remaining, they lose click click.",
}


def test_forfeit_this_agenda_pays_forfeit_self() -> None:
    check = validate_cards._forfeit_self_cost_error
    rules = {"abilities": [paid("Forfeit", {"forfeitSelf": True})]}
    assert check(FALSE_LEAD_TEXT, rules) is None


def test_forfeit_this_agenda_written_as_trash_self_fails() -> None:
    check = validate_cards._forfeit_self_cost_error
    rules = {"abilities": [paid("Forfeit", {"trashSelf": True})]}
    err = check(FALSE_LEAD_TEXT, rules)
    assert err and "forfeitSelf" in err, err


def test_forfeit_self_without_printed_cost_fails() -> None:
    check = validate_cards._forfeit_self_cost_error
    printed = {
        "strippedTitle": "Data Dealer",
        "strippedText": "click, forfeit 1 agenda: Gain 9 credit.",
    }
    rules = {"abilities": [paid("Forfeit", {"forfeitSelf": True})]}
    assert check(printed, rules)
    assert (
        check(printed, {"abilities": [paid("Forfeit", {"forfeitAgenda": True})]})
        is None
    )


URTICA_TEXT = {
    "strippedTitle": "Urtica Cipher",
    "strippedText": "You can advance this asset. When the Runner accesses this asset while it is installed, do 2 net damage plus 1 net damage for each hosted advancement counter.",
}
ON_ACCESS = {"class": "conditional", "rule": "9.3.7c", "trigger": "access"}
REQUIRES_INSTALLED = {
    "class": "static",
    "rule": "9.3.7a",
    "declaration": {"field": "onAccessRequiresInstalled", "value": True},
}


def test_access_while_installed_needs_requires_installed() -> None:
    check = validate_cards._access_while_installed_error
    err = check(URTICA_TEXT, {"abilities": [ON_ACCESS]})
    assert err and "onAccessRequiresInstalled" in err, err
    assert check(URTICA_TEXT, {"abilities": [REQUIRES_INSTALLED, ON_ACCESS]}) is None


def test_access_while_installed_matches_title_and_passive_wording() -> None:
    check = validate_cards._access_while_installed_error
    prisec = {
        "strippedTitle": "Prisec",
        "strippedText": "If the Runner accesses Prisec while installed, you may pay 2 credit to give the Runner 1 tag and do 1 meat damage.",
    }
    sakai = {
        "strippedTitle": "Toshiyuki Sakai",
        "strippedText": "If Toshiyuki Sakai is accessed while installed, you may swap him with an agenda or asset from HQ.",
    }
    capitalised = {
        "strippedTitle": "Example",
        "strippedText": "This asset is accessed while it is installed: do 1 net damage.",
    }
    on_face = {
        "strippedTitle": "Example",
        "strippedText": "",
        "faces": [{"strippedText": URTICA_TEXT["strippedText"]}],
    }
    for printed in (prisec, sakai, capitalised, on_face):
        assert check(printed, {"abilities": [ON_ACCESS]}), printed
        assert check(printed, {"abilities": [REQUIRES_INSTALLED, ON_ACCESS]}) is None


def test_access_anywhere_needs_no_requires_installed() -> None:
    check = validate_cards._access_while_installed_error
    snare = {
        "strippedTitle": "Snare!",
        "strippedText": "When the Runner accesses this agenda, you may pay 4 credit to do 3 net damage.",
    }
    assert check(snare, {"abilities": [ON_ACCESS]}) is None
    err = check(snare, {"abilities": [REQUIRES_INSTALLED, ON_ACCESS]})
    assert err and "printed text has no" in err, err


def test_access_while_installed_without_access_trigger_passes() -> None:
    # Mumbad Virtual Tour and Psychic Field carry the condition in another
    # field or trigger, so they need no declaration.
    check = validate_cards._access_while_installed_error
    mumbad = {
        "strippedTitle": "Mumbad Virtual Tour",
        "strippedText": "When the Runner accesses this upgrade while it is installed, they must trash it, if able.",
    }
    assert check(mumbad, {"abilities": []}) is None


def test_pump_flagged_as_interface_fails() -> None:
    check = validate_cards._interface_pump_error
    pump = {
        "class": "paid",
        "rule": "9.3.7b",
        "flagRule": "9.3.6c",
        "flag": "interface",
        "id": "wyrm-pump",
        "cost": {"credits": 1},
        "instructions": {"op": "do", "action": {"kind": "pump_strength", "amount": 1}},
    }
    err = check(pump)
    assert err and "interface" in err, err
    unflagged = {k: v for k, v in pump.items() if k not in ("flag", "flagRule")}
    assert check(unflagged) is None


def test_interface_ability_that_does_not_pump_passes() -> None:
    check = validate_cards._interface_pump_error
    weaken = {
        "class": "paid",
        "rule": "9.3.7b",
        "flagRule": "9.3.6c",
        "flag": "interface",
        "id": "wyrm-weaken",
        "cost": {"credits": 1},
        "instructions": {"op": "do", "action": {"kind": "weaken_ice", "amount": 1}},
    }
    assert check(weaken) is None


def lose(kind: str, amount: int = 1) -> dict:
    return {"op": "do", "action": {"kind": kind, "amount": amount}}


def choose(*options: tuple[str, dict]) -> dict:
    return {
        "op": "choose",
        "options": [{"label": label, "effect": effect} for label, effect in options],
    }


def test_a_pay_option_that_only_loses_credits_or_clicks_fails() -> None:
    # A loss resolves as far as it can, so a player with nothing could still
    # pick "Pay"; a nested cost must be payable in full (CR 1.16.11b).
    find = validate_cards._payments_offered_as_losses
    offer = choose(
        ("Pay 2[credit]", lose("lose_credits", 2)),
        ("End the run", {"op": "do", "action": {"kind": "end_the_run"}}),
    )
    assert find({"op": "seq", "effects": [offer]}) == ["Pay 2[credit]"]
    both = choose(
        (
            "Spend [click] and 1[credit]",
            {"op": "seq", "effects": [lose("lose_clicks"), lose("lose_credits")]},
        ),
        ("Take 1 tag", {"op": "do", "action": {"kind": "give_tags", "amount": 1}}),
    )
    assert find(both) == ["Spend [click] and 1[credit]"]


def test_a_pay_option_that_does_more_than_lose_passes() -> None:
    find = validate_cards._payments_offered_as_losses
    unless = {"op": "unless", "cost": {"credits": 2}}
    assert (
        find(choose(("Pay 2[credit]", unless), ("End the run", lose("end_the_run"))))
        == []
    )
    gain = choose(
        (
            "Pay 1[credit]",
            {"op": "seq", "effects": [lose("lose_credits"), lose("gain_credits")]},
        )
    )
    assert find(gain) == []
    assert find(choose(("Lose 2[credit]", lose("lose_credits", 2)))) == []


def test_an_optional_install_wrapped_in_a_second_yes_or_no_fails() -> None:
    find = validate_cards._installs_asked_twice
    install = {"op": "do", "action": {"kind": "install_from_hq_or_archives"}}
    decline = {"op": "do", "action": {"kind": "gain_credits", "amount": 0}}
    assert find(choose(("Install a card", install), ("Decline", decline))) == [
        "Install a card"
    ]
    assert find(choose(("Decline", decline), ("Install a card", install))) == [
        "Install a card"
    ]


def test_a_required_install_or_a_real_second_option_passes() -> None:
    find = validate_cards._installs_asked_twice
    required = {
        "op": "do",
        "action": {"kind": "install_from_hq_or_archives", "required": True},
    }
    install = {"op": "do", "action": {"kind": "install_from_hq_or_archives"}}
    decline = {"op": "do", "action": {"kind": "gain_credits", "amount": 0}}
    gain = {"op": "do", "action": {"kind": "gain_credits", "amount": 1}}
    assert find(choose(("Install a card", required), ("Decline", decline))) == []
    assert find(choose(("Install a card", install), ("Gain 1[credit]", gain))) == []


def test_an_unknown_flag_or_a_flag_rule_that_does_not_match_fails() -> None:
    check = validate_cards._check_flag
    assert check({"flag": "interface", "flagRule": "9.3.6c"}, "x") is None
    assert (
        check(
            {"flag": ["access", {"threat": 3}], "flagRule": ["9.3.6b", "9.3.6f"]}, "x"
        )
        is None
    )
    assert check({}, "x") is None
    for bad in (
        {"flag": "sometimes", "flagRule": "9.3.6c"},
        {"flag": ["interface", "interface"], "flagRule": ["9.3.6c", "9.3.6c"]},
        {"flag": [{"threat": 1}, {"threat": 2}], "flagRule": ["9.3.6f", "9.3.6f"]},
        {"flag": {"threat": -1}, "flagRule": "9.3.6f"},
        {"flag": 7},
    ):
        err = check(bad, "x")
        assert err and "flag is unknown" in err, (bad, err)
    err = check({"flag": "interface", "flagRule": "9.3.6b"}, "x")
    assert err and "flagRule must be ['9.3.6c']" in err, err
    err = check({"flagRule": "9.3.6c"}, "x")
    assert err and "flagRule does not match flag" in err, err


def test_rules_files_and_word_lists_are_read_from_data_rules() -> None:
    import data_paths

    rules = data_paths.RULES
    dirs = validate_cards.storage_dirs()
    assert len(dirs) == 11, dirs
    for directory in dirs:
        assert directory.parent.parent == rules, directory
        assert directory.is_dir() and any(directory.glob("*.json")), directory
    assert data_paths.SCHEMA_PATH.parent == rules
    assert data_paths.POOL_PATH.parent == rules
    for name in ("card-types.json", "factions.json", "sides.json", "subtypes.json"):
        assert data_paths.REFERENCE_FILES[name] == rules / name
    for path in data_paths.REFERENCE_FILES.values():
        assert path.is_file(), path


def test_print_files_are_read_from_data_print() -> None:
    import data_paths

    print_dir = data_paths.PRINT
    assert data_paths.PRINTED_DIR == print_dir / "printed"
    assert data_paths.PRINTINGS_DIR == print_dir / "printings"
    for directory in (data_paths.PRINTED_DIR, data_paths.PRINTINGS_DIR):
        assert directory.is_dir() and any(directory.glob("*.json")), directory
    for name in (
        "card-cycles.json",
        "card-layouts.json",
        "card-set-types.json",
        "card-sets.json",
    ):
        assert data_paths.REFERENCE_FILES[name] == print_dir / name


def test_format_files_are_read_from_data_formats() -> None:
    import data_paths

    formats = data_paths.FORMATS
    assert data_paths.FORMATS_DIR == formats / "formats"
    assert data_paths.CARD_POOLS_DIR == formats / "card-pools"
    assert data_paths.RESTRICTIONS_DIR == formats / "restrictions"
    assert data_paths.ROTATIONS_PATH == formats / "rotations.json"
    for directory in (
        data_paths.FORMATS_DIR,
        data_paths.CARD_POOLS_DIR,
        data_paths.RESTRICTIONS_DIR,
    ):
        assert directory.is_dir() and any(directory.glob("*.json")), directory
    assert data_paths.ROTATIONS_PATH.is_file()
    # Only folders and the rotations file sit at the top of data/formats/, so no
    # format glob can read rotations.json as a format.
    assert [p.name for p in formats.glob("*.json")] == ["rotations.json"]


def test_rulings_are_read_from_data_rulings() -> None:
    import data_paths

    rulings = data_paths.RULINGS
    assert data_paths.RULINGS_DIR == rulings / "rulings"
    assert data_paths.RULINGS_DIR.is_dir()
    assert any(data_paths.RULINGS_DIR.glob("*.json"))
    assert data_paths.REFERENCE_FILES["ruling-sources.json"] == (
        rulings / "ruling-sources.json"
    )
    # build_rulings.py deletes every *.json in RULINGS_DIR before it writes, so
    # ruling-sources.json must sit outside that folder.
    assert [p.name for p in rulings.glob("*.json")] == ["ruling-sources.json"]


def test_bookkeeping_is_outside_data() -> None:
    import data_paths

    bookkeeping = data_paths.BOOKKEEPING
    assert bookkeeping == data_paths.ROOT / "bookkeeping"
    assert data_paths.MANIFESTS_DIR == bookkeeping / "manifests"
    assert any(data_paths.MANIFESTS_DIR.glob("*.json"))
    assert data_paths.ALLOWLIST_PATH.parent == bookkeeping
    assert data_paths.CATALOG_PIN_PATH.parent == bookkeeping
    assert validate_cards.ALLOWLIST_PATH == data_paths.ALLOWLIST_PATH
    for path in (data_paths.ALLOWLIST_PATH, data_paths.CATALOG_PIN_PATH):
        assert path.is_file(), path


def data_files() -> set[Path]:
    """Files under data/ that git tracks or would add (ignored files left out)."""
    import subprocess

    import data_paths

    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=data_paths.DATA,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return {(data_paths.DATA / p).resolve() for p in filter(None, listed.split("\0"))}


def test_data_holds_only_the_four_card_data_groups() -> None:
    import data_paths

    groups = sorted(
        {p.relative_to(data_paths.DATA.resolve()).parts[0] for p in data_files()}
    )
    assert groups == ["formats", "print", "rules", "rulings"], groups


_OPENED: set[Path] | None = None


def _record_open(event: str, args: tuple) -> None:
    if _OPENED is not None and event == "open" and isinstance(args[0], str):
        _OPENED.add(Path(args[0]).resolve())


def test_validator_reads_every_file_under_data() -> None:
    """A path the validator stops reading after a move would pass silently."""
    import contextlib
    import io

    import data_paths

    global _OPENED
    _OPENED = set()
    sys.addaudithook(_record_open)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            assert validate_cards.main() == 0
        opened = set(_OPENED)
    finally:
        _OPENED = None
    # The schema and the pool are read once, when validate_cards is imported.
    opened |= {data_paths.SCHEMA_PATH.resolve(), data_paths.POOL_PATH.resolve()}
    root = data_paths.ROOT.resolve()
    unread = sorted(str(p.relative_to(root)) for p in data_files() - opened)
    assert not unread, f"{len(unread)} files under data/ not read: {unread[:10]}"
    assert data_paths.ALLOWLIST_PATH.resolve() in opened


def main() -> int:
    tests = [
        value for name, value in sorted(globals().items()) if name.startswith("test_")
    ]
    for test in tests:
        test()
    print(f"validate-cards: {len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
