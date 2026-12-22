#!/usr/bin/env python3
"""One test per rule in validate_cards.py's check_abilities, check_printings,
check_rulings and check_legality. No network.

Each test starts from a record the rule accepts, breaks the one thing the rule
guards, and expects exactly one error carrying the rule's message. A test that
only expected "some error" would still pass after its own rule was loosened,
as long as a neighbouring rule caught the record.
"""

from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import shutil
import sys
import tempfile
from collections.abc import Callable, Generator
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location(
    "validate_cards", SCRIPTS / "validate_cards.py"
)
assert spec and spec.loader
validate_cards = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(SCRIPTS))
spec.loader.exec_module(validate_cards)


def run(check: Callable[..., int], *args: object) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        errors = check(*args)
    return errors, out.getvalue()


def fails_once(result: tuple[int, str], message: str) -> None:
    errors, out = result
    assert errors == 1 and message in out, (errors, out)


def passes(result: tuple[int, str]) -> None:
    errors, out = result
    assert errors == 0 and not out, (errors, out)


# --- check_abilities ------------------------------------------------------

GAIN = {"op": "do", "action": {"kind": "gain_credits", "amount": 1}}

GOOD = {
    "static": {
        "class": "static",
        "rule": "9.3.7a",
        "declaration": {"field": "f", "value": True},
    },
    "paid": {
        "class": "paid",
        "rule": "9.3.7b",
        "label": "[click]: Gain 1[credit].",
        "cost": {"clicks": 1},
        "instructions": GAIN,
    },
    "conditional": {
        "class": "conditional",
        "rule": "9.3.7c",
        "trigger": {"event": "turn_begins"},
        "instructions": GAIN,
    },
    "play": {"class": "play", "rule": "9.3.7d", "instructions": GAIN},
    "subroutine": {"class": "subroutine", "rule": "9.3.7e", "instructions": GAIN},
}


def ability(kind: str, **changes: object) -> dict:
    """A good ability of this class, with fields changed (None removes one)."""
    made = copy.deepcopy(GOOD[kind])
    for key, value in changes.items():
        if value is None:
            made.pop(key, None)
        else:
            made[key] = value
    return made


def abilities(*items: object, card_type: str = "event") -> tuple[int, str]:
    raw = {"type": card_type, "abilities": list(items)}
    return run(validate_cards.check_abilities, Path("card.json"), raw)


def test_a_good_ability_of_each_class_passes() -> None:
    passes(abilities(*(ability(kind) for kind in GOOD)))
    passes(run(validate_cards.check_abilities, Path("card.json"), {"type": "event"}))


def test_abilities_that_are_not_a_list_fail() -> None:
    raw = {"type": "event", "abilities": GOOD["play"]}
    fails_once(
        run(validate_cards.check_abilities, Path("card.json"), raw),
        "abilities is not an array",
    )


def test_an_ability_that_is_not_an_object_fails() -> None:
    fails_once(abilities("play"), "abilities[0]: not an object")


def test_an_ability_class_outside_cr_9_3_fails() -> None:
    fails_once(
        abilities(ability("play", **{"class": "trigger"})),
        "class 'trigger' is not a CR 9.3 ability",
    )


def test_a_static_ability_with_instructions_fails() -> None:
    fails_once(
        abilities(ability("static", instructions=GAIN)),
        "a static ability cannot contain instructions",
    )


def test_a_static_ability_with_no_declaration_or_restriction_fails() -> None:
    fails_once(
        abilities(ability("static", declaration=None)),
        "a static ability needs a declaration or a restriction",
    )
    restriction = {"appliesTo": "rez"}
    passes(abilities(ability("static", declaration=None, restrictions=[restriction])))


def test_a_paid_ability_with_no_cost_fails() -> None:
    fails_once(abilities(ability("paid", cost=None)), "a paid ability needs a cost")
    fails_once(abilities(ability("paid", cost=1)), "a paid ability needs a cost")


def test_a_paid_ability_with_no_instructions_fails() -> None:
    fails_once(
        abilities(ability("paid", instructions=None)),
        "a paid ability needs instructions",
    )


def test_a_conditional_ability_with_no_trigger_fails() -> None:
    fails_once(
        abilities(ability("conditional", trigger=None)),
        "a conditional ability needs a trigger",
    )


def test_a_conditional_ability_with_no_instruction_fails() -> None:
    fails_once(
        abilities(ability("conditional", instructions=None)),
        "a conditional ability needs an instruction",
    )


def test_a_play_or_subroutine_ability_with_no_instructions_fails() -> None:
    for kind in ("play", "subroutine"):
        fails_once(
            abilities(ability(kind, instructions=None)),
            f"a {kind} ability needs instructions",
        )


def test_an_ability_citing_the_wrong_cr_9_3_7_rule_fails() -> None:
    for kind in GOOD:
        fails_once(
            abilities(ability(kind, rule="9.3.7z")),
            f"rule must be {validate_cards.CLASS_RULE[kind]}",
        )


def test_an_unknown_flag_fails_through_check_abilities() -> None:
    fails_once(
        abilities(ability("paid", flag="sometimes", flagRule="9.3.6c")),
        "flag is unknown",
    )


def test_a_host_on_an_ability_that_is_not_conditional_fails() -> None:
    fails_once(
        abilities(ability("paid", host={"type": "ice"})),
        "host belongs on a conditional ability",
    )
    passes(abilities(ability("conditional", host={"type": "ice"})))


def test_a_host_ability_link_on_an_unhosted_ability_fails() -> None:
    linked = ability("paid", id="pay")
    fails_once(
        abilities(linked, ability("conditional", hostAbility="pay")),
        "hostAbility needs a hosted conditional ability",
    )
    hosted = ability("conditional", host={"type": "ice"}, hostAbility="pay")
    passes(abilities(linked, hosted))


def test_a_host_ability_link_to_a_missing_ability_fails() -> None:
    hosted = ability("conditional", host={"type": "ice"}, hostAbility="gone")
    fails_once(
        abilities(ability("paid", id="pay"), hosted),
        "hostAbility 'gone' is not an ability on this card",
    )


def test_a_restriction_on_an_unknown_target_fails() -> None:
    for bad in ({"appliesTo": "advance"}, "rez"):
        fails_once(
            abilities(ability("static", declaration=None, restrictions=[bad])),
            "restriction appliesTo is unknown",
        )


def test_a_lose_click_cost_written_as_clicks_fails_through_check_abilities() -> None:
    lose = ability("paid", label="Lose [click]: Gain 1[credit].")
    fails_once(abilities(lose), "loseClicks")


def test_an_ice_break_written_as_a_host_break_fails_through_check_abilities() -> None:
    action = {"kind": "break_host_subroutine"}
    breaker = ability("paid", instructions={"op": "do", "action": action})
    fails_once(abilities(breaker, card_type="ice"), "break_subroutine_on_self")


def test_a_pump_flagged_as_interface_fails_through_check_abilities() -> None:
    pump = {"op": "do", "action": {"kind": "pump_strength", "amount": 1}}
    flagged = ability("paid", instructions=pump, flag="interface", flagRule="9.3.6c")
    fails_once(abilities(flagged), "interface")


def choose(*options: tuple[str, dict]) -> dict:
    return {
        "op": "choose",
        "options": [{"label": label, "effect": effect} for label, effect in options],
    }


def test_a_pay_option_that_only_loses_fails_through_check_abilities() -> None:
    lose = {"op": "do", "action": {"kind": "lose_credits", "amount": 2}}
    offer = choose(("Pay 2[credit]", lose), ("Gain 1[credit]", GAIN))
    fails_once(
        abilities(ability("subroutine", instructions=offer)),
        "option 'Pay 2[credit]' pays by losing credits or clicks",
    )


def test_an_install_asked_twice_fails_through_check_abilities() -> None:
    install = {"op": "do", "action": {"kind": "install_from_hq_or_archives"}}
    decline = {"op": "do", "action": {"kind": "gain_credits", "amount": 0}}
    offer = choose(("Install a card", install), ("Decline", decline))
    fails_once(
        abilities(ability("play", instructions=offer)),
        "option 'Install a card' wraps an optional install",
    )


def test_a_play_gate_on_a_used_card_fails_through_check_abilities() -> None:
    gate = ability(
        "static", declaration={"field": "playRequiresSuccessfulHqRunThisTurn"}
    )
    fails_once(abilities(gate, ability("paid"), card_type="hardware"), "paid abilities")


# --- data directories -----------------------------------------------------


@contextlib.contextmanager
def data_tree(files: dict[str, object]) -> Generator[Path]:
    """A temporary data tree, with validate_cards reading its paths from it."""
    root = Path(tempfile.mkdtemp())
    names = {
        "ROOT": root,
        "PRINTINGS_DIR": root / "printings",
        "RULINGS_DIR": root / "rulings",
        "CARD_POOLS_DIR": root / "card-pools",
        "RESTRICTIONS_DIR": root / "restrictions",
        "FORMATS_DIR": root / "formats",
        "ROTATIONS_PATH": root / "rotations.json",
    }
    for name, value in files.items():
        if value is None:
            continue
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
    saved = {name: getattr(validate_cards, name) for name in names}
    try:
        for name, value in names.items():
            setattr(validate_cards, name, value)
        yield root
    finally:
        for name, value in saved.items():
            setattr(validate_cards, name, value)
        shutil.rmtree(root)


CARD_IDS = {"sure-gamble": Path("sure-gamble.json")}


def waves(**changes: object) -> dict:
    wave = {
        "cards": ["sure-gamble"],
        "dateRelease": "2012-09-06",
        "cycle": "core",
        "size": 1,
    }
    for key, value in changes.items():
        if value is None:
            wave.pop(key, None)
        else:
            wave[key] = value
    return {"core": wave}


# --- check_printings ------------------------------------------------------

PRINTING = {
    "code": "01050",
    "cardId": "sure-gamble",
    "pack": "core",
    "flavor": "Take a risk.",
    "illustrator": "Someone",
    "quantity": 3,
    "position": 50,
    "releasedBy": "fantasy-flight-games",
    "layoutId": "normal",
    "copyQuantity": 3,
    "faces": [{"flavor": "Front.", "copyQuantity": 1}],
}


def printings(
    name: str = "01050",
    wave_list: dict | None = None,
    changes: dict[str, object] | None = None,
) -> tuple[int, str]:
    """A good printing with fields changed (None removes one)."""
    record = copy.deepcopy(PRINTING)
    for key, value in (changes or {}).items():
        if value is None:
            record.pop(key, None)
        else:
            record[key] = value
    with data_tree({f"printings/{name}.json": record}):
        return run(validate_cards.check_printings, CARD_IDS, wave_list or waves())


def test_a_good_printing_passes() -> None:
    passes(printings())


def test_a_missing_printings_folder_fails() -> None:
    with data_tree({}):
        fails_once(
            run(validate_cards.check_printings, CARD_IDS, waves()),
            "printings directory missing",
        )


def test_a_printing_whose_code_is_not_its_file_name_fails() -> None:
    fails_once(printings(name="01051"), "code '01050' != filename")


def test_a_printing_of_a_card_with_no_rules_file_fails() -> None:
    fails_once(
        printings(changes={"cardId": "hedge-fund"}, wave_list={"core": {"cards": []}}),
        "cardId 'hedge-fund' has no rules file",
    )


def test_a_printing_in_a_pack_that_does_not_list_its_card_fails() -> None:
    other = {"genesis": {"cards": []}}
    fails_once(
        printings(changes={"pack": "genesis"}, wave_list=other),
        "pack 'genesis' does not list sure-gamble",
    )


def test_a_printing_flavor_or_illustrator_that_is_not_text_fails() -> None:
    for field in ("flavor", "illustrator"):
        fails_once(printings(changes={field: 7}), f"{field} is not a string")


def test_a_printing_quantity_or_position_that_is_not_a_whole_number_fails() -> None:
    for field in ("quantity", "position"):
        for bad in (None, "3", True):
            fails_once(printings(changes={field: bad}), f"{field} must be an integer")


def test_a_printing_with_no_publisher_fails() -> None:
    for bad in (None, ""):
        fails_once(
            printings(changes={"releasedBy": bad}),
            "releasedBy must be a non-empty string",
        )


def test_a_printing_layout_that_is_not_text_fails() -> None:
    fails_once(printings(changes={"layoutId": 1}), "layoutId is not a string")


def test_a_printing_copy_quantity_that_is_not_a_whole_number_fails() -> None:
    fails_once(
        printings(changes={"copyQuantity": "3"}), "copyQuantity must be an integer"
    )


def test_printing_faces_that_are_not_a_list_fail() -> None:
    for bad in ([], {"flavor": "x"}):
        fails_once(printings(changes={"faces": bad}), "faces must be a non-empty list")


def test_a_printing_face_with_other_fields_fails() -> None:
    for bad in ("front", {"title": "x"}):
        fails_once(
            printings(changes={"faces": [bad]}), "is not a flavor/copyQuantity record"
        )


def test_a_printing_face_flavor_that_is_not_text_fails() -> None:
    fails_once(
        printings(changes={"faces": [{"flavor": 1}]}), "face flavor is not a string"
    )


def test_a_printing_face_copy_quantity_that_is_not_a_whole_number_fails() -> None:
    fails_once(
        printings(changes={"faces": [{"copyQuantity": "1"}]}),
        "face copyQuantity must be an integer",
    )


def test_a_pack_card_with_no_printing_in_that_pack_fails() -> None:
    both = {**waves(), "genesis": {"cards": ["sure-gamble"]}}
    fails_once(printings(wave_list=both), "genesis/sure-gamble: no printing")


# --- check_rulings --------------------------------------------------------

RULING = {
    "dateUpdate": "2020-01-01",
    "rulesTeamVerified": True,
    "source": "rules_team",
    "sourceIds": ["nsg_rules_team"],
    "question": "Can I?",
    "answer": "Yes.",
}


def rulings(name: str = "sure-gamble", record: object = None) -> tuple[int, str]:
    if record is None:
        record = {"cardId": "sure-gamble", "rulings": [RULING]}
    with data_tree({f"rulings/{name}.json": record}):
        return run(validate_cards.check_rulings, CARD_IDS)


def one_ruling(**changes: object) -> tuple[int, str]:
    ruling = dict(RULING)
    for key, value in changes.items():
        if value is None:
            ruling.pop(key, None)
        else:
            ruling[key] = value
    return rulings(record={"cardId": "sure-gamble", "rulings": [ruling]})


def test_a_good_ruling_passes() -> None:
    passes(rulings())
    passes(one_ruling(question=None, answer=None, text="It does."))


def test_a_missing_rulings_folder_fails() -> None:
    with data_tree({}):
        fails_once(
            run(validate_cards.check_rulings, CARD_IDS), "rulings directory missing"
        )


def test_a_ruling_file_for_a_card_with_no_rules_file_fails() -> None:
    fails_once(rulings(name="hedge-fund"), "cardId 'sure-gamble' has no rules file")
    record = {"cardId": "hedge-fund", "rulings": [RULING]}
    fails_once(
        rulings(name="hedge-fund", record=record),
        "cardId 'hedge-fund' has no rules file",
    )


def test_a_ruling_file_with_no_rulings_fails() -> None:
    for bad in ([], None):
        record: dict[str, object] = {"cardId": "sure-gamble"}
        if bad is not None:
            record["rulings"] = bad
        fails_once(rulings(record=record), "rulings must be a non-empty list")


def test_a_ruling_that_is_not_an_object_fails() -> None:
    record = {"cardId": "sure-gamble", "rulings": ["Yes."]}
    fails_once(rulings(record=record), "rulings[0]: not an object")


def test_a_ruling_with_no_date_fails() -> None:
    for bad in (None, ""):
        fails_once(one_ruling(dateUpdate=bad), "dateUpdate is missing")


def test_a_ruling_the_rules_team_has_not_verified_passes() -> None:
    passes(
        one_ruling(
            rulesTeamVerified=False,
            source="faq",
            sourceIds=["ufaq_24", "michael_boggs"],
        )
    )


def test_a_ruling_with_no_verified_mark_fails() -> None:
    for bad in (None, "true", 1):
        fails_once(
            one_ruling(rulesTeamVerified=bad), "rulesTeamVerified is not true or false"
        )


def test_a_ruling_with_no_known_source_fails() -> None:
    for bad in (None, "forum", ""):
        fails_once(one_ruling(source=bad), "is not one of")


def test_a_ruling_naming_an_unknown_source_id_fails() -> None:
    for bad in (None, "nsg_rules_team", ["ufaq_99"], ["nsg_rules_team", "forum"]):
        fails_once(one_ruling(sourceIds=bad), "must name ruling-sources.json ids")
    passes(one_ruling(source="unattributed", sourceIds=[]))


def test_a_cut_follow_up_is_marked_only_on_a_question() -> None:
    passes(one_ruling(followUpCut=True, answer="Yes.\n\nAnd then?"))
    fails_once(one_ruling(followUpCut=False), "followUpCut is only true")
    fails_once(
        one_ruling(question=None, answer=None, text="It does.", followUpCut=True),
        "followUpCut is only true",
    )


def test_a_superseded_ruling_leads_to_a_current_one() -> None:
    def chain(*numbers: object) -> tuple[int, str]:
        listed = [
            dict(RULING) if n is None else {**RULING, "supersededBy": n}
            for n in numbers
        ]
        return rulings(record={"cardId": "sure-gamble", "rulings": listed})

    passes(chain(2, None))
    passes(chain(None, 1))
    passes(chain(2, 3, None))
    for bad in (0, 1, 3, "2", True, 2.0):
        fails_once(chain(bad, None), "supersededBy must be the number of another")
    fails_once(chain(None, True), "supersededBy must be the number of another")
    errors, _ = chain(2, 1)
    assert errors == 2


def test_a_ruling_with_both_or_neither_text_and_question_fails() -> None:
    fails_once(one_ruling(text="Also."), "needs text, or a question and an answer")
    fails_once(
        one_ruling(question=None, answer=None),
        "needs text, or a question and an answer",
    )
    for half in ("question", "answer"):
        fails_once(
            one_ruling(**{half: None}), "needs text, or a question and an answer"
        )


def test_a_ruling_with_an_unknown_field_fails() -> None:
    fails_once(one_ruling(restoredFrom="forum"), "unknown fields ['restoredFrom']")


# --- check_legality -------------------------------------------------------

LEGAL = {
    "card-pools/standard.json": {"id": "standard", "waves": ["core"]},
    "restrictions/ban.json": {
        "id": "ban",
        "banned": ["sure-gamble"],
        "restricted": ["sure-gamble"],
        "subtypes": {"banned": ["code-gate"]},
        "points": {"1": ["sure-gamble"]},
        "globalPenalty": {"1": ["sure-gamble"]},
        "universalFactionCost": {"3": ["sure-gamble"]},
    },
    "formats/standard.json": {
        "id": "standard",
        "snapshots": [{"cardPoolId": "standard", "restrictionId": "ban"}],
    },
    "rotations.json": [{"waves": ["core"]}],
}

SUBTYPES = {"code-gate"}


def legality(
    wave_list: dict | None = None,
    subtypes: set[str] | None = SUBTYPES,
    files: dict[str, object] | None = None,
) -> tuple[int, str]:
    """The good tree with whole files replaced, by path under the data tree."""
    tree = copy.deepcopy(LEGAL)
    tree.update(files or {})
    with data_tree(tree):
        return run(
            validate_cards.check_legality, CARD_IDS, wave_list or waves(), subtypes
        )


def merged(name: str, **fields: object) -> dict:
    record = copy.deepcopy(LEGAL[name])
    record.update(fields)
    return record


def restriction(**fields: object) -> dict:
    return merged("restrictions/ban.json", **fields)


def test_good_formats_pools_restrictions_and_rotations_pass() -> None:
    passes(legality())


def test_a_missing_card_pool_folder_fails() -> None:
    with data_tree({}):
        fails_once(
            run(validate_cards.check_legality, CARD_IDS, waves(), SUBTYPES),
            "card pool directory missing",
        )


def test_a_card_pool_whose_id_is_not_its_file_name_fails() -> None:
    fails_once(
        legality(
            files={"card-pools/standard.json": {"id": "startup", "waves": ["core"]}}
        ),
        "card-pools/standard.json: id != filename",
    )


def test_a_card_pool_naming_a_wave_outside_the_corpus_fails() -> None:
    fails_once(
        legality(
            files={"card-pools/standard.json": {"id": "standard", "waves": ["genesis"]}}
        ),
        "wave 'genesis' is not in the corpus",
    )


def test_a_missing_restrictions_folder_fails() -> None:
    files = {"card-pools/standard.json": LEGAL["card-pools/standard.json"]}
    with data_tree(files):
        fails_once(
            run(validate_cards.check_legality, CARD_IDS, waves(), SUBTYPES),
            "restrictions directory missing",
        )


def test_a_restriction_whose_id_is_not_its_file_name_fails() -> None:
    fails_once(
        legality(files={"restrictions/ban.json": restriction(id="mwl")}),
        "restrictions/ban.json: id != filename",
    )


def test_restriction_subtypes_that_are_not_grouped_lists_fail() -> None:
    fails_once(
        legality(files={"restrictions/ban.json": restriction(subtypes=["code-gate"])}),
        "subtypes must be an object of name lists",
    )


def test_a_restriction_naming_an_unknown_subtype_fails() -> None:
    fails_once(
        legality(
            files={"restrictions/ban.json": restriction(subtypes={"banned": ["gate"]})}
        ),
        "subtype 'gate' is not in subtypes.json",
    )
    passes(
        legality(
            files={"restrictions/ban.json": restriction(subtypes=["x"])}, subtypes=None
        )
    )


def test_a_banned_or_restricted_card_with_no_rules_file_fails() -> None:
    for field in ("banned", "restricted"):
        fails_once(
            legality(
                files={"restrictions/ban.json": restriction(**{field: ["hedge-fund"]})}
            ),
            f"{field} card 'hedge-fund' has no rules file",
        )


def test_restriction_points_that_are_not_grouped_lists_fail() -> None:
    for field in ("points", "globalPenalty", "universalFactionCost"):
        fails_once(
            legality(
                files={"restrictions/ban.json": restriction(**{field: ["sure-gamble"]})}
            ),
            f"{field} must be an object",
        )


def test_restriction_points_on_a_card_with_no_rules_file_fail() -> None:
    for field in ("points", "globalPenalty", "universalFactionCost"):
        fails_once(
            legality(
                files={
                    "restrictions/ban.json": restriction(
                        **{field: {"1": ["hedge-fund"]}}
                    )
                }
            ),
            f"{field} card 'hedge-fund' has no rules file",
        )


def test_a_missing_formats_folder_fails() -> None:
    files = {k: v for k, v in LEGAL.items() if not k.startswith("formats/")}
    with data_tree(files):
        fails_once(
            run(validate_cards.check_legality, CARD_IDS, waves(), SUBTYPES),
            "formats directory missing",
        )


def test_a_format_whose_id_is_not_its_file_name_fails() -> None:
    fails_once(
        legality(
            files={
                "formats/standard.json": merged("formats/standard.json", id="startup")
            }
        ),
        "formats/standard.json: id != filename",
    )


def test_a_format_snapshot_naming_a_missing_card_pool_fails() -> None:
    snapshot = {"cardPoolId": "startup", "restrictionId": "ban"}
    fails_once(
        legality(
            files={
                "formats/standard.json": merged(
                    "formats/standard.json", snapshots=[snapshot]
                )
            }
        ),
        "card pool 'startup' is missing",
    )


def test_a_format_snapshot_naming_a_missing_restriction_fails() -> None:
    snapshot = {"cardPoolId": "standard", "restrictionId": "mwl"}
    fails_once(
        legality(
            files={
                "formats/standard.json": merged(
                    "formats/standard.json", snapshots=[snapshot]
                )
            }
        ),
        "restriction 'mwl' is missing",
    )
    snapshot = {"cardPoolId": "standard"}
    passes(
        legality(
            files={
                "formats/standard.json": merged(
                    "formats/standard.json", snapshots=[snapshot]
                )
            }
        )
    )


def test_a_missing_rotations_file_fails() -> None:
    files = {k: v for k, v in LEGAL.items() if k != "rotations.json"}
    with data_tree(files):
        fails_once(
            run(validate_cards.check_legality, CARD_IDS, waves(), SUBTYPES),
            "rotations file missing",
        )


def test_a_rotation_naming_a_wave_outside_the_corpus_fails() -> None:
    fails_once(
        legality(files={"rotations.json": [{"waves": ["genesis"]}]}),
        "rotations.json: wave 'genesis' is not in the corpus",
    )


def test_a_pool_wave_with_no_release_date_or_cycle_fails() -> None:
    for field in ("dateRelease", "cycle"):
        for bad in (None, ""):
            fails_once(
                legality(wave_list=waves(**{field: bad})),
                f"pool.json core: {field} is missing",
            )


def test_a_pool_wave_size_that_is_not_a_whole_number_fails() -> None:
    for bad in (None, "1", 1.0):
        fails_once(legality(wave_list=waves(size=bad)), "size must be an integer")


def main() -> int:
    tests = [
        value for name, value in sorted(globals().items()) if name.startswith("test_")
    ]
    for test in tests:
        test()
    print(f"validator-rules: {len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
