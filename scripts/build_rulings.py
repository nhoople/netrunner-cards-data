#!/usr/bin/env python3
"""Write data/rulings/rulings/<cardId>.json from the pinned Null Signal catalog.

The catalog stores a NetrunnerDB ruling snapshot at v2/rulings/. Every ruling
on a card in the corpus is kept, each marked with where it came from
(`source`, `sourceIds`) and whether the NSG rules team verified it. A ruling
explains the current text. It does not replace the rules file.

Numbering is stable: the engine cites a ruling as `card#n`, its place in the
card's list, so a ruling already in the folder is never moved, removed or
reworded here. `scripts/import_rulings.py` adds netrunnerdb.com's newer
rulings and marks to the same files, and those stay too. A catalog ruling the
folder lacks goes at the end of its card's list. On a card with no file yet,
verified rulings come first, in the catalog's order, then the others.

NetrunnerDB's copy cut some answers short: a record keeps its first question
and answer, then the next question with no answer. Such a record keeps that
question and is marked `followUpCut`; the answer is in the document its
`sourceIds` name in ruling-sources.json.

Usage: python3 scripts/build_rulings.py
"""

from __future__ import annotations

import json
import re
import unicodedata

from card_layout import STORAGE
from data_paths import ROOT, RULES, RULINGS_DIR
from nsg_catalog import fetch_rulings, load_v2_cards, our_id

OUT = RULINGS_DIR

APOSTROPHE = re.compile(
    r"['\u2018\u2019\u201B\u2039\u203A\u275B\u275C\uFF07\u300C\u300D]"
)


def text_to_id(title: str) -> str:
    """Same id the catalog uses for v2/rulings/<id>.json."""
    text = APOSTROPHE.sub("", title.lower())
    text = unicodedata.normalize("NFD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    return "_".join(part for part in re.split(r"[^a-z0-9]+", text) if part)


# `source`: what kind of document a ruling came from.
SOURCE_KINDS = (
    "rules_team",
    "release_notes",
    "faq",
    "mwl",
    "unattributed",
)

HEADING = re.compile(r"^####(.*)\n")
# A bracketed tag that is not a link: `[Official FAQ]`, not `[Title](/en/...)`.
TAG = re.compile(r"\[([^\]\[\n]{1,60})\](?!\()")
UFAQ_NUMBER = re.compile(r"UFAQ (\d+)\b")


def source_of(raw: dict) -> tuple[str, list[str]]:
    """The source kind and the ruling-sources.json ids a ruling names.

    NetrunnerDB keeps no source field: a Q&A ruling names its source in a
    `####` heading line, and a text ruling in a `[...]` tag, usually the last.
    A verified ruling with neither is the rules team's own.
    """
    text = raw.get("question") or raw.get("text_ruling") or ""
    found = HEADING.match(text)
    label = ""
    if found:
        label = re.sub(r"\([^)]*\)", "", found.group(1))
    elif "text_ruling" in raw:
        label = " ".join(TAG.findall(text))
    ids: list[str] = []
    kind = ""
    if "Uprising Release Notes" in label:
        kind, ids = "release_notes", ["uprising_release_notes"]
    elif "Downfall Release Notes" in label:
        kind, ids = "release_notes", ["downfall_release_notes"]
    elif "Rules Team" in label:
        kind, ids = "rules_team", ["nsg_rules_team"]
    elif "UFAQ" in label:
        kind = "faq"
        number = UFAQ_NUMBER.search(label)
        if number:
            ids.append(f"ufaq_{number.group(1)}")
        if "Boggs" in label:
            ids.append("michael_boggs")
        if "Damon Stone" in label:
            ids.append("damon_stone")
    elif "Official FAQ" in label:
        kind, ids = "faq", ["official_faq"]
    elif "MWL" in label:
        kind = "mwl"
    elif raw.get("nsg_rules_team_verified") is True:
        kind, ids = "rules_team", ["nsg_rules_team"]
    else:
        kind = "unattributed"
    return kind, ids


def ruling_record(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("ruling is not an object")
    kind, ids = source_of(raw)
    record = {
        "dateUpdate": raw["date_update"],
        "rulesTeamVerified": raw["nsg_rules_team_verified"],
        "source": kind,
        "sourceIds": ids,
    }
    if "text_ruling" in raw:
        record["text"] = raw["text_ruling"]
    else:
        record["question"] = raw["question"]
        record["answer"] = raw["answer"]
    return record


def cut_question(record: dict) -> str | None:
    """The unanswered question a cut record's answer ends with, if any."""
    answer = record.get("answer")
    if not isinstance(answer, str):
        return None
    lines = [line.strip() for line in answer.strip().split("\n") if line.strip()]
    if len(lines) < 2 or not lines[-1].endswith("?"):
        return None
    return lines[-1]


def card_rulings(raw_list: list[dict]) -> list[dict]:
    """Verified rulings first, in catalog order, so their numbers stay put."""
    verified: list[dict] = []
    others: list[dict] = []
    for raw in raw_list:
        record = ruling_record(raw)
        if cut_question(record) is not None:
            record["followUpCut"] = True
        if raw.get("nsg_rules_team_verified") is True:
            verified.append(record)
        else:
            others.append(record)
    return verified + others


NOTE = re.compile(r"^(Updated|Audited by [A-Z]+ Rules) \(\d{4}\.\d{2}\)\.?$")


def is_note(line: str) -> bool:
    """A closing note that says when a ruling was looked at, not what it says."""
    return bool(NOTE.match(line.strip()))


def _words(text: str) -> str:
    text = HEADING.sub("", text)
    text = "\n".join(line for line in text.split("\n") if not is_note(line))
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r'<span class="icon icon-([a-z-]+)">', r"\1", text)
    text = re.sub(r"</?[a-zA-Z][^>]*>", "", text)
    text = unicodedata.normalize("NFKC", text.lower())
    return "".join(char for char in text if char.isalnum())


def words(record: dict) -> str:
    """A ruling's words alone, to tell whether two copies say the same thing:
    no source heading, closing note, link address, icon markup, punctuation or
    spacing."""
    if "text" in record:
        return _words(record["text"])
    return _words(record["question"]) + _words(record["answer"])


def asked(record: dict) -> str:
    """The words of a ruling's (first) question; empty for a text ruling."""
    return _words(record.get("question", ""))


def read_card(card_id: str) -> list[dict]:
    path = OUT / f"{card_id}.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["rulings"]


def write_card(card_id: str, rulings: list[dict]) -> None:
    document = {"cardId": card_id, "rulings": rulings}
    (OUT / f"{card_id}.json").write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def holds(record: dict, catalog: dict) -> bool:
    """Whether a record in the folder is this catalog ruling, perhaps with the
    follow-up answers and marks the import added."""
    if words(record) == words(catalog):
        return True
    return (
        "answer" in record
        and record["question"] == catalog.get("question")
        and record["answer"].startswith(catalog["answer"].rstrip() + "\n\n")
    )


def merge_rulings(records: list[dict], catalog: list[dict]) -> tuple[int, int]:
    """Add the catalog rulings the records lack, at the end. A question the
    records answer in other words is left out: netrunnerdb.com is newer than
    the catalog's snapshot, so scripts/import_rulings.py decides that one.
    Returns how many were added and left out."""
    added = left_out = 0
    for ruling in catalog:
        if any(holds(record, ruling) for record in records):
            continue
        if asked(ruling) and any(asked(r) == asked(ruling) for r in records):
            left_out += 1
            continue
        records.append(ruling)
        added += 1
    return added, left_out


def known_ids() -> set[str]:
    found: set[str] = set()
    for side, types in STORAGE.items():
        for type_ in types:
            directory = RULES / side / type_
            if not directory.is_dir():
                continue
            found.update(path.stem for path in directory.glob("*.json"))
    return found


def nsg_id_for_titles(known: set[str]) -> dict[str, str]:
    """Map a catalog card id to the corpus card id."""
    found: dict[str, str] = {}
    for catalog_id in load_v2_cards():
        card_id = our_id(catalog_id)
        if card_id in known:
            found[catalog_id] = card_id
    return found


def main() -> int:
    known = known_ids()
    by_nsg_id = nsg_id_for_titles(known)
    source = fetch_rulings()
    OUT.mkdir(parents=True, exist_ok=True)
    skipped = added = left_out = 0
    seen: dict[str, str] = {}
    for path in sorted(source.glob("*.json")):
        raw_list = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw_list, list) or not raw_list:
            raise SystemExit(f"{path.name}: expected a non-empty ruling list")
        nsg_ids = {raw.get("card_id") for raw in raw_list}
        if len(nsg_ids) != 1 or not isinstance(next(iter(nsg_ids)), str):
            raise SystemExit(f"{path.name}: rulings do not share one card_id")
        nsg_id = next(iter(nsg_ids))
        card_id = by_nsg_id.get(nsg_id)
        if card_id is None:
            skipped += 1
            continue
        if card_id in seen:
            raise SystemExit(
                f"{path.name}: {card_id} already has rulings from {seen[card_id]}"
            )
        seen[card_id] = path.name
        records = read_card(card_id)
        more, less = merge_rulings(records, card_rulings(raw_list))
        if more:
            write_card(card_id, records)
        added += more
        left_out += less
    print(
        f"{len(seen)} catalog ruling files read into {OUT.relative_to(ROOT)}: "
        f"{added} rulings added, {left_out} left to import_rulings.py; "
        f"skipped {skipped} outside the corpus"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
