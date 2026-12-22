#!/usr/bin/env python3
"""Bring netrunnerdb.com's newer rulings into data/rulings/rulings/<cardId>.json.

The project repo's `/sync` skill keeps a local copy of the site's rulings page,
and its `nrdb_rulings.py` is the one place that matches a site ruling to ours.
This step runs that script on a scratch copy and applies what it finds. The
copy never enters this repo, and CI needs neither the copy nor that script.

The engine cites a ruling as `card#n`, its place in the card's list, so no
ruling is ever moved, removed or reworded:

- A site ruling whose words we hold updates that ruling's verified mark, date
  and source. Follow-up answers it goes on to give are added after the words
  we hold, and `followUpCut` goes.
- Any other site ruling is added at the end of the card's list.
- A ruling the site now answers in other words stays and gets `supersededBy`,
  the number of the ruling that replaced it. That is automatic when the
  question is the same. Every other ruling the site no longer shows is listed,
  and `--supersede` marks the ones a reader has confirmed.

Running it again on the same copy changes nothing.

Usage: python3 scripts/import_rulings.py --copy DIR --matcher FILE [--dry-run]
       python3 scripts/import_rulings.py --supersede CARD#OLD=CARD#NEW ...

  --copy     the folder with the copy (rulings-page.html, rulings-page.json)
  --matcher  the project repo's .claude/skills/sync/nrdb_rulings.py
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from build_rulings import (
    HEADING,
    asked,
    is_note,
    read_card,
    source_of,
    words,
    write_card,
)
from data_paths import RULES, RULINGS_DIR

PAGE_HTML = "rulings-page.html"
PAGE_JSON = "rulings-page.json"


# --- One site ruling ------------------------------------------------------


def runs(text: str) -> list[tuple[bool, list[str]]]:
    """A site ruling's text as runs of (answered?, lines): the site quotes an
    answer with `>`. The source heading is left out, and a note such as
    "Updated (2026.09)." stays with the answer it follows."""
    found: list[tuple[bool, list[str]]] = []
    for line in HEADING.sub("", text + "\n").splitlines():
        line = line.strip()
        if not line:
            continue
        quoted = line.startswith(">")
        line = line.lstrip("> ") if quoted else line
        if not line:
            continue
        if found and (quoted == found[-1][0] or is_note(line)):
            found[-1][1].append(line)
        else:
            found.append((quoted, [line]))
    return found


def shown(parts: list[tuple[bool, list[str]]]) -> str:
    """Runs as one text: a blank line between paragraphs, none inside a list."""
    out = ""
    for _, lines in parts:
        for i, line in enumerate(lines):
            in_list = i > 0 and line.startswith("* ") and lines[i - 1].startswith("* ")
            out += ("\n" if in_list else "\n\n" if out else "") + line
    return out


def site_source(entry: dict) -> tuple[str, list[str]]:
    field = "question" if any(quoted for quoted, _ in runs(entry["text"])) else None
    return source_of(
        {
            field or "text_ruling": entry["text"] + "\n",
            "nsg_rules_team_verified": entry["verified"],
        }
    )


def new_record(entry: dict) -> dict:
    kind, ids = site_source(entry)
    record = {
        "dateUpdate": entry["date"],
        "rulesTeamVerified": entry["verified"],
        "source": kind,
        "sourceIds": ids,
    }
    parts = runs(entry["text"])
    heading = HEADING.match(entry["text"] + "\n")
    top = heading.group(0) if heading else ""
    if len(parts) > 1 and not parts[0][0]:
        record["question"] = top + "\n".join(parts[0][1])
        record["answer"] = shown(parts[1:])
    else:
        record["text"] = top + shown(parts)
    return record


def held_runs(record: dict, parts: list[tuple[bool, list[str]]]) -> int:
    """How many of a site ruling's runs, from the first, are this record word
    for word; 0 when they are not. A record that stops inside a run is not
    held: an answer that gained a sentence is another answer."""
    ours = words(record)
    theirs = ""
    for n, (_, lines) in enumerate(parts, 1):
        theirs += words({"text": "\n".join(lines)})
        if theirs == ours and (n > 1 or n == len(parts)):
            return n
        if not ours.startswith(theirs):
            return 0
    return 0


def update(record: dict, entry: dict, parts: list, held: int, counts: Counter) -> None:
    """Bring one held record up to the site's marks and follow-up answers."""
    if held < len(parts):
        field = "answer" if "answer" in record else "text"
        record[field] = record[field].rstrip() + "\n\n" + shown(parts[held:])
        record.pop("followUpCut", None)
        counts["rulings given their follow-up answers"] += 1
    if entry["verified"] and not record["rulesTeamVerified"]:
        record["rulesTeamVerified"] = True
        counts["rulings newly marked verified"] += 1
    elif record["rulesTeamVerified"] and not entry["verified"]:
        counts["rulings verified here but not on the site, mark kept"] += 1
    record["dateUpdate"] = entry["date"]
    kind, ids = site_source(entry)
    # The site's heading may name less than ours did (a typo, a dropped name).
    named_less = kind == record["source"] and set(ids) <= set(record["sourceIds"])
    unnamed = record["source"] == "unattributed" and kind != "unattributed"
    if unnamed or (not named_less and HEADING.match(entry["text"] + "\n")):
        record["source"], record["sourceIds"] = kind, ids
        counts["rulings with a new source"] += 1


# --- One card -------------------------------------------------------------


def import_card(
    card_id: str, records: list[dict], entries: list[dict], counts: Counter
) -> list[str]:
    """Apply a card's site rulings to its records, in place. Returns the
    `card#n` rulings the site no longer shows that a reader has to judge, each
    with the site ruling nearest to it, if any."""
    before = len(records)
    place: dict[int, int] = {}  # entry index -> record index
    parts = [runs(entry["text"]) for entry in entries]
    current = [i for i, r in enumerate(records) if "supersededBy" not in r]
    # A ruling we hold in full is claimed before one we hold the start of.
    for whole in (True, False):
        for e, entry in enumerate(entries):
            if e in place or not parts[e]:
                continue
            for i in current:
                held = held_runs(records[i], parts[e])
                if i in place.values() or not held:
                    continue
                if whole and held < len(parts[e]):
                    continue
                update(records[i], entry, parts[e], held, counts)
                place[e] = i
                break
    for e, entry in enumerate(entries):
        if e in place:
            continue
        if not parts[e]:
            counts["site rulings with no text, skipped"] += 1
            continue
        record = new_record(entry)
        twin = next(
            (i for i in place.values() if words(records[i]) == words(record)), None
        )
        if twin is not None:
            counts["site rulings listed twice, taken once"] += 1
            place[e] = twin
            continue
        records.append(record)
        place[e] = len(records) - 1
        counts["rulings added"] += 1

    judge: list[str] = []
    for i in current:
        if i in place.values():
            continue
        near: list[int] = []
        for e, entry in enumerate(entries):
            for pair in entry["pairs"]:
                match = pair["pinMatch"]
                if match["pin"] == f"{card_id}#{i + 1}" and "cut" not in match["kind"]:
                    near.append(place[e])
        same = [n for n in near if asked(records[n]) == asked(records[i]) != ""]
        if same:
            records[i]["supersededBy"] = same[0] + 1
            counts[
                "rulings superseded: the site gives this question another answer"
            ] += 1
        else:
            nearest = f" (nearest: #{near[0] + 1})" if near else ""
            judge.append(f"{card_id}#{i + 1}{nearest}")
    if len(records) < before:
        raise AssertionError(f"{card_id}: a ruling was lost")
    return judge


# --- The copy and the matcher ---------------------------------------------


def matched_titles(copy: Path, matcher: Path) -> dict:
    """The site's rulings by title, each pair matched to our rulings, from the
    project repo's matcher. It reads our data the way it reads the engine's
    `vendor/`: a scratch folder of that shape points it at this checkout.
    Superseded rulings are blank there, so a pair matches the current one."""
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "copy"
        cards = Path(tmp) / "engine" / "vendor" / "cards-data"
        rulings = cards / "rulings" / "rulings"
        scratch.mkdir()
        rulings.mkdir(parents=True)
        (cards / "PIN.json").write_text('{"tag": "this checkout"}', encoding="utf-8")
        (cards / "rules").symlink_to(RULES, target_is_directory=True)
        for path in RULINGS_DIR.glob("*.json"):
            document = json.loads(path.read_text(encoding="utf-8"))
            document["rulings"] = [
                {} if "supersededBy" in ruling else ruling
                for ruling in document["rulings"]
            ]
            (rulings / path.name).write_text(json.dumps(document), encoding="utf-8")
        command = [sys.executable, "-I", str(matcher.resolve())]
        command += ["--from-html", str((copy / PAGE_HTML).resolve())]
        command += ["--copy", str(scratch), "--engine", str(cards.parents[1])]
        command += ["--flags", str(Path(tmp) / "flags.json")]
        run = subprocess.run(command, capture_output=True, text=True)
        if run.returncode:
            raise SystemExit(f"import_rulings: the matcher failed:\n{run.stderr}")
        return json.loads((scratch / PAGE_JSON).read_text(encoding="utf-8"))["titles"]


def import_all(copy: Path, matcher: Path, dry_run: bool) -> int:
    fetched = json.loads((copy / PAGE_JSON).read_text(encoding="utf-8"))["fetched"]
    titles = matched_titles(copy, matcher)
    counts: Counter = Counter()
    judge: list[str] = []
    unknown: list[str] = []
    changed = 0
    for title in titles.values():
        card_id = title["cardId"]
        if card_id is None:
            unknown.append(title["title"])
            continue
        records = read_card(card_id)
        was = json.dumps(records)
        judge += import_card(card_id, records, title["rulings"], counts)
        if records and json.dumps(records) != was:
            changed += 1
            if not dry_run:
                write_card(card_id, records)
    on_site = {title["cardId"] for title in titles.values()}
    for path in sorted(RULINGS_DIR.glob("*.json")):
        if path.stem not in on_site:
            judge += [
                f"{path.stem}#{n}"
                for n, record in enumerate(read_card(path.stem), 1)
                if "supersededBy" not in record
            ]
    verb = "would change" if dry_run else "changed"
    print(f"Site rulings fetched {fetched[:10]}: {verb} {changed} ruling files")
    for what, count in sorted(counts.items()):
        print(f"  {count} {what}")
    if unknown:
        print(f"  {len(unknown)} titles outside the corpus: {', '.join(unknown)}")
    if judge:
        print(
            f"  {len(judge)} rulings the site no longer shows, not marked superseded:"
        )
        for line in judge:
            print(f"    {line}")
    return 0


def supersede(pairs: list[str]) -> int:
    """Mark rulings a reader has confirmed the site replaced. Every pair is
    checked before any is written."""
    cards: dict[str, list[dict]] = {}
    for pair in pairs:
        found = re.fullmatch(r"([a-z0-9-]+)#(\d+)=\1#(\d+)", pair)
        if not found:
            raise SystemExit(f"import_rulings: {pair}: write CARD#OLD=CARD#NEW")
        card_id, old, new = found[1], int(found[2]), int(found[3])
        records = cards.setdefault(card_id, read_card(card_id))
        if not (1 <= old <= len(records) and 1 <= new <= len(records)) or old == new:
            raise SystemExit(f"import_rulings: {pair}: no such two rulings")
        if "supersededBy" in records[new - 1]:
            raise SystemExit(f"import_rulings: {pair}: #{new} is itself superseded")
        records[old - 1]["supersededBy"] = new
    for card_id, records in cards.items():
        write_card(card_id, records)
    print(f"Marked {len(pairs)} rulings superseded")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--copy", type=Path)
    parser.add_argument("--matcher", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--supersede", nargs="+", metavar="CARD#OLD=CARD#NEW")
    args = parser.parse_args(argv)
    if args.supersede:
        return supersede(args.supersede)
    if not args.copy or not args.matcher:
        parser.error("give --copy and --matcher, or --supersede")
    return import_all(args.copy, args.matcher, args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
