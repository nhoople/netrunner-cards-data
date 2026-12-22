#!/usr/bin/env python3
"""Offline checks for scripts/import_rulings.py and for scripts/build_rulings.py
keeping what it added. Every ruling here is made up, and a small stand-in plays
the project repo's matcher, so nothing needs the local copy of the site."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_rulings
import import_rulings

CARD = "test-card"


def held(question: str, answer: str, verified: bool = False, **more: object) -> dict:
    return {
        "dateUpdate": "2017-01-01",
        "rulesTeamVerified": verified,
        "source": "rules_team" if verified else "unattributed",
        "sourceIds": ["nsg_rules_team"] if verified else [],
        "question": question,
        "answer": answer,
        **more,
    }


def site(text: str, date: str = "2026-05-01", verified: bool = True) -> dict:
    return {"text": text, "date": date, "verified": verified}


# Reads the "page" (JSON here) and matches a pair to the ruling that asks the
# same question, with the arguments and output of the real matcher.
MATCHER = """
import argparse, json, pathlib
p = argparse.ArgumentParser()
for name in ("--from-html", "--copy", "--engine", "--flags"):
    p.add_argument(name, type=pathlib.Path, required=True)
a = p.parse_args()
page = json.loads(a.from_html.read_text())
vendor = a.engine / "vendor" / "cards-data"
assert (vendor / "PIN.json").is_file() and (vendor / "rules").is_dir()
for title in page["titles"].values():
    path = vendor / "rulings" / "rulings" / f"{title['cardId']}.json"
    ours = json.loads(path.read_text())["rulings"] if path.is_file() else []
    for entry in title["rulings"]:
        asked = [x for x in entry["text"].split("\\n") if x and x[0] not in "#>"]
        entry["pairs"] = []
        for q in asked:
            pin = next((f"{title['cardId']}#{n}" for n, r in enumerate(ours, 1)
                        if q in r.get("question", "")), None)
            kind = "answer differs" if pin else "not in the pin"
            entry["pairs"].append({"q": q, "pinMatch": {"kind": kind, "pin": pin}})
(a.copy / "rulings-page.json").write_text(json.dumps(page))
"""


@contextlib.contextmanager
def folder(records: list[dict], entries: list[dict]) -> Iterator[tuple]:
    """A rulings folder holding one card, and a copy of the site beside it."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rulings, local = root / "rulings", root / "site"
        rulings.mkdir()
        local.mkdir()
        page = {
            "fetched": "2026-05-02T00:00:00Z",
            "titles": {"Test Card": {"title": "Test Card", "cardId": CARD}},
        }
        page["titles"]["Test Card"]["rulings"] = entries
        for name in (import_rulings.PAGE_HTML, import_rulings.PAGE_JSON):
            (local / name).write_text(json.dumps(page), encoding="utf-8")
        matcher = root / "matcher.py"
        matcher.write_text(MATCHER, encoding="utf-8")
        with (
            mock.patch.object(build_rulings, "OUT", rulings),
            mock.patch.object(import_rulings, "RULINGS_DIR", rulings),
        ):
            if records:
                build_rulings.write_card(CARD, records)

            def run(*args: str) -> str:
                out = io.StringIO()
                line = ["--copy", str(local), "--matcher", str(matcher), *args]
                if "--supersede" in args:
                    line = list(args)
                with contextlib.redirect_stdout(out):
                    assert import_rulings.main(line) == 0
                return out.getvalue()

            yield run, rulings / f"{CARD}.json"


HELD = [
    held("Can it move?", "No.", verified=True),
    held("Is it red?", "Yes."),
    held("Is it big?", "Yes.\n\nWhat if it is small?", followUpCut=True),
    held("Does it fly?", "Never."),
]
SITE = [
    site("#### NSG Rules Team Update\nIs it round?\n\n> It is."),
    site("Is it big?\n\n> Yes.\n\nWhat if it is small?\n\n> Then no."),
    site("Is it red?\n\n> No, blue."),
    site("Can it move?\n\n> No."),
]


def test_an_import_keeps_every_number_and_marks_what_was_replaced() -> None:
    with folder(HELD, SITE) as (run, path):
        report = run()
        now = json.loads(path.read_text(encoding="utf-8"))["rulings"]
    # The four held rulings are still 1 to 4, with their first words unchanged.
    for before, after in zip(HELD, now):
        assert after["question"] == before["question"]
        assert after["answer"].startswith(before["answer"])
    assert len(now) == 6
    # Same words: the site's date and mark. A cut answer gets its follow-up.
    assert now[0]["dateUpdate"] == "2026-05-01"
    assert now[2]["rulesTeamVerified"] is True
    assert now[2]["answer"] == "Yes.\n\nWhat if it is small?\n\nThen no."
    assert "followUpCut" not in now[2]
    # A verified ruling that names no source is the rules team's own.
    assert (now[2]["source"], now[2]["sourceIds"]) == (
        "rules_team",
        ["nsg_rules_team"],
    )
    # Other words: a new ruling at the end, and the old one points at it.
    assert now[4]["question"] == "#### NSG Rules Team Update\nIs it round?"
    assert (now[4]["source"], now[4]["answer"]) == ("rules_team", "It is.")
    assert now[5]["answer"] == "No, blue."
    assert now[1]["supersededBy"] == 6
    assert (now[1]["answer"], now[1]["dateUpdate"]) == ("Yes.", "2017-01-01")
    # The site dropped this one without a replacement: listed, not marked.
    assert "supersededBy" not in now[3]
    assert f"{CARD}#4" in report and f"{CARD}#2" not in report


def test_a_second_import_changes_nothing() -> None:
    with folder(HELD, SITE) as (run, path):
        run()
        first = path.read_text(encoding="utf-8")
        assert "changed 0 ruling files" in run()
        assert path.read_text(encoding="utf-8") == first


def test_a_dry_run_writes_nothing() -> None:
    with folder(HELD, SITE) as (run, path):
        before = path.read_text(encoding="utf-8")
        assert "would change 1 ruling files" in run("--dry-run")
        assert path.read_text(encoding="utf-8") == before


def test_a_card_with_no_rulings_gets_a_file() -> None:
    with folder([], SITE[:1]) as (run, path):
        run()
        document = json.loads(path.read_text(encoding="utf-8"))
    assert document["cardId"] == CARD
    assert [r["answer"] for r in document["rulings"]] == ["It is."]


def test_a_reader_s_mark_stays_through_the_next_import() -> None:
    with folder(HELD, SITE) as (run, path):
        run()
        run("--supersede", f"{CARD}#4={CARD}#5")
        marked = path.read_text(encoding="utf-8")
        assert json.loads(marked)["rulings"][3]["supersededBy"] == 5
        assert f"{CARD}#4" not in run()
        assert path.read_text(encoding="utf-8") == marked
        for bad in (f"{CARD}#4={CARD}#9", f"{CARD}#4={CARD}#4", f"{CARD}#4=other#1"):
            try:
                run("--supersede", bad)
            except SystemExit as stop:
                assert bad in str(stop)
            else:
                raise AssertionError(f"{bad} was taken")
        assert path.read_text(encoding="utf-8") == marked


def test_a_later_answer_supersedes_the_imported_one() -> None:
    with folder(HELD, SITE) as (run, path):
        run()
        records = build_rulings.read_card(CARD)
    newer = [*SITE[:2], site("Is it red?\n\n> Green now.", "2026-09-01"), SITE[3]]
    with folder(records, newer) as (run, path):
        run()
        now = json.loads(path.read_text(encoding="utf-8"))["rulings"]
    assert now[6]["answer"] == "Green now."
    assert (now[5]["supersededBy"], now[1]["supersededBy"]) == (7, 6)


def test_an_answer_that_gained_a_sentence_is_another_answer() -> None:
    longer = site("Is it red?\n\n> Yes.\n> Unless it is blue.")
    with folder(HELD[1:2], [longer]) as (run, path):
        run()
        now = json.loads(path.read_text(encoding="utf-8"))["rulings"]
    assert len(now) == 2 and now[0]["supersededBy"] == 2


def test_a_text_ruling_and_a_closing_note() -> None:
    entry = site("* One.\n* Two.\n\nUpdated (2026.05).")
    record = import_rulings.new_record(entry)
    assert record["text"] == "* One.\n* Two.\n\nUpdated (2026.05)."
    # The note says when a ruling was looked at, so it does not make it new.
    assert build_rulings.words(record) == "onetwo"
    with folder(HELD[:1], [site("Can it move?\n\n> No.\n\nUpdated (2026.05).")]) as (
        run,
        path,
    ):
        assert "follow-up" not in run()
        now = json.loads(path.read_text(encoding="utf-8"))["rulings"]
    assert [r["answer"] for r in now] == ["No."]
    question = import_rulings.new_record(site("Is it?\n\n> Yes.\n\nUpdated (2026.05)."))
    assert question["answer"] == "Yes.\n\nUpdated (2026.05)."


def test_a_text_ruling_gets_its_follow_up_answer() -> None:
    record = {k: v for k, v in HELD[1].items() if k not in ("question", "answer")}
    entry = site("Is it red?\n\n> Yes.\n\nAlways?\n\n> Yes, always.")
    with folder([{**record, "text": "Is it red?\n\nYes."}], [entry]) as (run, path):
        run()
        now = json.loads(path.read_text(encoding="utf-8"))["rulings"]
    assert [r["text"] for r in now] == ["Is it red?\n\nYes.\n\nAlways?\n\nYes, always."]


def test_a_card_the_site_dropped_lists_only_its_current_rulings() -> None:
    with folder([{**HELD[0], "supersededBy": 2}, HELD[1]], SITE) as (run, path):
        path.rename(path.with_name("dropped.json"))
        report = run()
    assert "dropped#2" in report and "dropped#1" not in report


def test_supersede_checks_every_pair_before_it_writes() -> None:
    with folder(HELD, []) as (run, path):
        before = path.read_text(encoding="utf-8")
        for second in (f"{CARD}#2={CARD}#9", f"{CARD}#2={CARD}#1"):
            try:
                run("--supersede", f"{CARD}#1={CARD}#2", second)
            except SystemExit as stop:
                assert second in str(stop)
            else:
                raise AssertionError(f"{second} was taken")
            assert path.read_text(encoding="utf-8") == before


def test_build_rulings_keeps_the_import() -> None:
    def raw(question: str, answer: str) -> dict:
        return {
            "card_id": "test_card",
            "date_update": "2017-01-01",
            "nsg_rules_team_verified": False,
            "question": question,
            "answer": answer,
        }

    catalog = [raw(r["question"], r["answer"]) for r in HELD]
    with folder(HELD, SITE) as (run, path):
        run()
        imported = path.read_text(encoding="utf-8")
        source = path.parent.parent / "catalog"
        source.mkdir()

        def build(rulings: list[dict]) -> str:
            (source / "test_card.json").write_text(json.dumps(rulings))
            out = io.StringIO()
            with (
                mock.patch.object(build_rulings, "ROOT", path.parent.parent),
                mock.patch.object(build_rulings, "known_ids", lambda: {CARD}),
                mock.patch.object(
                    build_rulings, "nsg_id_for_titles", lambda _: {"test_card": CARD}
                ),
                mock.patch.object(build_rulings, "fetch_rulings", lambda: source),
                contextlib.redirect_stdout(out),
            ):
                build_rulings.main()
            return out.getvalue()

        # The catalog the held rulings came from adds nothing.
        assert "0 rulings added, 0 left" in build(catalog)
        assert path.read_text(encoding="utf-8") == imported
        # A new catalog ruling goes at the end; a new answer to a question we
        # hold is left to the import.
        more = [raw("Is it new?", "Yes."), raw("Can it move?", "Yes.")]
        assert "1 rulings added, 1 left" in build(more + catalog)
        was = json.loads(imported)["rulings"]
        now = json.loads(path.read_text(encoding="utf-8"))["rulings"]
        assert now[:-1] == was and now[-1]["question"] == "Is it new?"


def main() -> int:
    # Every test_ function runs, so a new one cannot be left out by hand.
    tests = [
        value for name, value in sorted(globals().items()) if name.startswith("test_")
    ]
    for test in tests:
        test()
    print(f"import_rulings: {len(tests)} tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
