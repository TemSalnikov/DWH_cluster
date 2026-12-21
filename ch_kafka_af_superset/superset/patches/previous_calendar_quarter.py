#!/usr/bin/env python3
"""Add "previous calendar quarter" to Apache Superset 4.1.2.

The option is compiled into the image, so this script patches the container
filesystem. Run it before the Superset process starts. A second run changes
nothing.

The interval matches Superset 5.0: the previous finished calendar quarter,
inclusive start and exclusive end. On 20 December 2026 that is
2026-07-01 <= column < 2026-10-01.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path


class PatchError(Exception):
    """The image does not match the expected Superset 4.1.2 layout."""


QUARTER_MARKER = 'startswith("previous calendar quarter")'
QUARTER_LABEL = "previous calendar quarter"
QUARTER_RU = "предыдущий календарный квартал"

# Exact text from apache/superset:4.1.2 superset/utils/date_parser.py.
# QUARTER is already supported there: "Current quarter" uses the same
# DATEADD/DATETRUNC unit.
_MONTH_ANCHOR = (
    '        time_range = "DATETRUNC(DATEADD(DATETIME(\'today\'), -1, MONTH), MONTH) '
    ': DATETRUNC(DATETIME(\'today\'), MONTH)"  '
    "# pylint: disable=line-too-long,useless-suppression\n"
    "    if (\n"
    "        time_range\n"
    '        and time_range.startswith("previous calendar year")\n'
)
_MONTH_WITH_QUARTER = (
    '        time_range = "DATETRUNC(DATEADD(DATETIME(\'today\'), -1, MONTH), MONTH) '
    ': DATETRUNC(DATETIME(\'today\'), MONTH)"  '
    "# pylint: disable=line-too-long,useless-suppression\n"
    "    if (\n"
    "        time_range\n"
    '        and time_range.startswith("previous calendar quarter")\n'
    "        and separator not in time_range\n"
    "    ):\n"
    "        time_range = (\n"
    '            "DATETRUNC(DATEADD(DATETIME(\'today\'), -1, QUARTER), QUARTER) : "\n'
    '            "DATETRUNC(DATETIME(\'today\'), QUARTER)"\n'
    "        )\n"
    "    if (\n"
    "        time_range\n"
    '        and time_range.startswith("previous calendar year")\n'
)

# Minified identifiers (r.MZ, i.t) are build-specific, so they are captured.
# CalendarFrame checks a handwritten Set, not the Set built from the radio
# list. Both have to include the new value, otherwise the radio resets to
# "previous calendar week" as soon as it is selected.
_IDENT = r"[A-Za-z_$][\w$]*\.[A-Za-z_$][\w$]*"
_TCALL = r"\(0,[A-Za-z_$][\w$]*\.[A-Za-z_$][\w$]*\)"
_OPTION_RE = re.compile(
    r"\{value:(?P<week>" + _IDENT + r"),label:(?P<tcall>" + _TCALL
    + r')\("previous calendar week"\)\},'
    r"\{value:(?P<month>" + _IDENT + r"),label:" + _TCALL
    + r'\("previous calendar month"\)\},'
    r"\{value:(?P<year>" + _IDENT + r"),label:" + _TCALL
    + r'\("previous calendar year"\)\}'
)
_OPTION_DONE_RE = re.compile(
    r'\("previous calendar month"\)\},\{value:"' + QUARTER_LABEL + r'",label:'
    + _TCALL + r'\("' + QUARTER_LABEL + r'"\)\},\{value:' + _IDENT
    + r",label:" + _TCALL + r'\("previous calendar year"\)\}'
)
_SET_DONE_RE = re.compile(
    rf'new Set\(\[[^\]]*"previous calendar quarter"[^\]]*\]\)'
)

# The second argument of this helper is the until-bound flag, as for month.
_CASE_RE = re.compile(
    r'case"previous calendar month":return '
    r"(?P<until>[A-Za-z_$][\w$]*)\?"
    r"(?P<dt>[A-Za-z_$][\w$]*)\.setDate\(1\):"
    r"\((?P=dt)\.setDate\(1\),(?P=dt)\.setMonth\((?P=dt)\.getMonth\(\)-1\)\),(?P=dt);"
    r'case"previous calendar year":'
)


def _write(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _js_sources(assets: Path) -> dict[Path, str]:
    sources: dict[Path, str] = {}
    for path in sorted(assets.rglob("*.js")):
        if not path.is_file() or path.name.endswith(".tmp"):
            continue
        text = path.read_text(encoding="utf-8")
        if "previous calendar month" in text or QUARTER_LABEL in text:
            sources[path] = text
    return sources


def _patch_options_and_set(text: str, path: Path) -> str:
    done = list(_OPTION_DONE_RE.finditer(text))
    pending = list(_OPTION_RE.finditer(text))
    if done and not pending:
        if len(done) != 1 or not _SET_DONE_RE.search(text):
            raise PatchError(
                f"{path}: the radio list and the acceptance Set disagree. "
                "Recreate the container from the original image and run the patch again."
            )
        return text
    if not pending:
        if '("previous calendar month")' in text:
            raise PatchError(
                f"{path}: found the calendar labels but not the 4.1.2 radio-list "
                "pattern. The frontend bundle was built differently."
            )
        return text
    if len(pending) != 1:
        raise PatchError(f"{path}: expected one radio list, found {len(pending)}")

    match = pending[0]
    week, month, year = match.group("week"), match.group("month"), match.group("year")
    translate = match.group("tcall")
    radio = (
        f'{{value:{week},label:{translate}("previous calendar week")}},'
        f'{{value:{month},label:{translate}("previous calendar month")}},'
        f'{{value:"{QUARTER_LABEL}",label:{translate}("{QUARTER_LABEL}")}},'
        f'{{value:{year},label:{translate}("previous calendar year")}}'
    )
    text = text[: match.start()] + radio + text[match.end() :]
    original_set = f"new Set([{week},{month},{year}])"
    patched_set = f'new Set([{week},{month},"{QUARTER_LABEL}",{year}])'
    found = text.count(original_set)
    if found != 1:
        raise PatchError(
            f"{path}: radio list was recognized, but `{original_set}` occurs {found} times."
        )
    return text.replace(original_set, patched_set, 1)


def _patch_client_case(text: str, path: Path) -> str:
    if 'case"previous calendar quarter"' in text:
        return text
    if 'case"previous calendar month"' not in text:
        return text
    matches = list(_CASE_RE.finditer(text))
    if len(matches) != 1:
        raise PatchError(
            f"{path}: found the client date switch but not the 4.1.2 month/year "
            f"cases (matches: {len(matches)})."
        )
    match = matches[0]
    until, date = match.group("until"), match.group("dt")
    quarter = (
        f'case"{QUARTER_LABEL}":return {until}?'
        f"({date}.setDate(1),{date}.setMonth(3*Math.floor({date}.getMonth()/3)),{date}):"
        f"({date}.setDate(1),{date}.setMonth(3*Math.floor({date}.getMonth()/3)-3),{date});"
    )
    year_case = 'case"previous calendar year":'
    inserted = match.group(0)[: -len(year_case)] + quarter + year_case
    return text[: match.start()] + inserted + text[match.end() :]


def _transform_javascript(sources: dict[Path, str]) -> dict[Path, str]:
    """Return only the bundles that still need a write."""
    saw_options = False
    saw_case = False
    changed: dict[Path, str] = {}
    for path, original in sources.items():
        text = _patch_options_and_set(original, path)
        if '("previous calendar month")' in original or '("previous calendar quarter")' in text:
            saw_options = True
        text = _patch_client_case(text, path)
        if 'case"previous calendar month"' in original or 'case"previous calendar quarter"' in text:
            saw_case = True
        if text != original:
            changed[path] = text
    if not saw_options:
        raise PatchError("no 4.1.2 calendar radio list in the frontend bundles")
    if not saw_case:
        raise PatchError("no 4.1.2 client date switch in the frontend bundles")
    return changed


def _patch_date_parser(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if QUARTER_MARKER in text:
        return "date_parser.py: already patched"
    if text.count(_MONTH_ANCHOR) != 1:
        raise PatchError(
            f"{path} does not contain the 4.1.2 previous-calendar block. "
            "Refusing to edit it."
        )
    _write(path, text.replace(_MONTH_ANCHOR, _MONTH_WITH_QUARTER, 1))
    cache_dir = path.parent / "__pycache__"
    if cache_dir.is_dir():
        for compiled in cache_dir.glob("date_parser*.pyc"):
            compiled.unlink()
    return "date_parser.py: patched"


def _patch_translation(path: Path) -> str:
    payload = json.loads(path.read_text(encoding="utf-8"))
    try:
        domain = payload["locale_data"]["superset"]
        month = domain["previous calendar month"]
    except (KeyError, TypeError) as exc:
        raise PatchError(f"{path} is not a Superset Russian language pack") from exc
    if not isinstance(month, list) or not month or not isinstance(month[0], str):
        raise PatchError(f"{path}: unexpected translation shape: {month!r}")
    desired = [QUARTER_RU]
    if domain.get(QUARTER_LABEL) == desired:
        return "messages.json: already patched"

    rebuilt: dict[str, object] = {}
    for key, value in domain.items():
        if key == QUARTER_LABEL:
            continue
        rebuilt[key] = value
        if key == "previous calendar month":
            rebuilt[QUARTER_LABEL] = desired
    if QUARTER_LABEL not in rebuilt:
        rebuilt[QUARTER_LABEL] = desired
    payload["locale_data"]["superset"] = rebuilt
    _write(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return "messages.json: patched"


def apply_patch(root: Path) -> list[str]:
    root = root.resolve()
    date_parser = root / "utils" / "date_parser.py"
    assets = root / "static" / "assets"
    messages = root / "translations" / "ru" / "LC_MESSAGES" / "messages.json"
    missing = [str(path) for path in (date_parser, assets, messages) if not path.exists()]
    if missing:
        raise PatchError("Superset files not found: " + ", ".join(missing))

    # Validate every input before the first write.
    parser_text = date_parser.read_text(encoding="utf-8")
    if QUARTER_MARKER not in parser_text and parser_text.count(_MONTH_ANCHOR) != 1:
        raise PatchError(
            f"{date_parser} does not contain the 4.1.2 previous-calendar block. "
            "Refusing to edit it."
        )
    changed_js = _transform_javascript(_js_sources(assets))
    _patch_translation_plan(messages)

    notes = [
        _patch_date_parser(date_parser),
        _write_javascript(changed_js),
        _patch_translation(messages),
    ]
    return notes


def _patch_translation_plan(path: Path) -> None:
    """Raise before any write if the language pack is not editable safely."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    try:
        month = payload["locale_data"]["superset"]["previous calendar month"]
    except (KeyError, TypeError) as exc:
        raise PatchError(f"{path} is not a Superset Russian language pack") from exc
    if not isinstance(month, list) or not month or not isinstance(month[0], str):
        raise PatchError(f"{path}: unexpected translation shape: {month!r}")


def _write_javascript(changed: dict[Path, str]) -> str:
    if not changed:
        return "frontend: already patched"
    for path, text in changed.items():
        _write(path, text)
    return "frontend: patched " + ", ".join(path.name for path in changed)


def main() -> int:
    root = Path(os.environ.get("SUPERSET_ROOT", "/app/superset"))
    try:
        for note in apply_patch(root):
            print(note)
    except PatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: cannot write Superset files: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
