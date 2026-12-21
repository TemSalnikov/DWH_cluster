"""Fixture tests for the Superset 4.1.2 previous-calendar-quarter patch."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from previous_calendar_quarter import PatchError, apply_patch


# Fragments copied from apache/superset:4.1.2 bundles. Minified names matter:
# the radio list and `y=new Set([r.gT,r.MZ,r.po])` are different objects.
CHUNK = """
const n="previous calendar week",l="previous calendar month",i="previous calendar year";
s=[{value:r.gT,label:(0,i.t)("previous calendar week")},{value:r.MZ,label:(0,i.t)("previous calendar month")},{value:r.po,label:(0,i.t)("previous calendar year")}],u=new Set(s.map((({value:e})=>e))),y=new Set([r.gT,r.MZ,r.po]);
"""

ENTRY = """
case"previous calendar week":return t?r.setDate(r.getDate()-r.getDay()+1):r.setDate(r.getDate()-r.getDay()-6),r;case"previous calendar month":return t?r.setDate(1):(r.setDate(1),r.setMonth(r.getMonth()-1)),r;case"previous calendar year":return t?r.setFullYear(r.getFullYear(),0,1):r.setFullYear(r.getFullYear()-1,0,1),r
"""

PARSER = """
    if (
        time_range
        and time_range.startswith("previous calendar month")
        and separator not in time_range
    ):
        time_range = "DATETRUNC(DATEADD(DATETIME('today'), -1, MONTH), MONTH) : DATETRUNC(DATETIME('today'), MONTH)"  # pylint: disable=line-too-long,useless-suppression
    if (
        time_range
        and time_range.startswith("previous calendar year")
        and separator not in time_range
    ):
        time_range = "DATETRUNC(DATEADD(DATETIME('today'), -1, YEAR), YEAR) : DATETRUNC(DATETIME('today'), YEAR)"
"""

MESSAGES = {
    "domain": "superset",
    "locale_data": {
        "superset": {
            "": {"domain": "superset", "lang": "ru", "plural_forms": "nplurals=1; plural=0;"},
            "previous calendar month": ["предыдущий календарный месяц"],
            "previous calendar year": ["предыдущий календарный год"],
        }
    },
}


class ApplyPatchTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        parser = self.root / "utils" / "date_parser.py"
        parser.parent.mkdir(parents=True)
        parser.write_text(PARSER, encoding="utf-8")
        assets = self.root / "static" / "assets"
        assets.mkdir(parents=True)
        (assets / "calendar.chunk.js").write_text(CHUNK, encoding="utf-8")
        (assets / "dates.entry.js").write_text(ENTRY, encoding="utf-8")
        messages = self.root / "translations" / "ru" / "LC_MESSAGES" / "messages.json"
        messages.parent.mkdir(parents=True)
        messages.write_text(json.dumps(MESSAGES), encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_patch_is_idempotent_and_keeps_the_acceptance_set(self) -> None:
        first = apply_patch(self.root)
        second = apply_patch(self.root)
        self.assertTrue(any(note.endswith("patched") or "patched " in note for note in first))
        self.assertTrue(all("already patched" in note for note in second))

        parser = (self.root / "utils" / "date_parser.py").read_text(encoding="utf-8")
        self.assertEqual(parser.count('startswith("previous calendar quarter")'), 1)
        self.assertIn("DATEADD(DATETIME('today'), -1, QUARTER), QUARTER", parser)
        self.assertIn('startswith("previous calendar month")', parser)
        self.assertIn('startswith("previous calendar year")', parser)

        chunk = (self.root / "static" / "assets" / "calendar.chunk.js").read_text(encoding="utf-8")
        self.assertIn(
            '{value:"previous calendar quarter",label:(0,i.t)("previous calendar quarter")}',
            chunk,
        )
        self.assertIn('y=new Set([r.gT,r.MZ,"previous calendar quarter",r.po])', chunk)
        self.assertNotIn("y=new Set([r.gT,r.MZ,r.po])", chunk)
        self.assertEqual(chunk.count("previous calendar quarter"), 3)

        entry = (self.root / "static" / "assets" / "dates.entry.js").read_text(encoding="utf-8")
        self.assertIn('case"previous calendar quarter":return t?', entry)
        self.assertIn("3*Math.floor(r.getMonth()/3)", entry)
        self.assertIn('case"previous calendar month":', entry)
        self.assertEqual(entry.count('case"previous calendar quarter"'), 1)

        pack = json.loads(
            (self.root / "translations" / "ru" / "LC_MESSAGES" / "messages.json").read_text(
                encoding="utf-8"
            )
        )
        domain = pack["locale_data"]["superset"]
        self.assertEqual(domain["previous calendar quarter"], ["предыдущий календарный квартал"])
        self.assertLess(
            list(domain).index("previous calendar month"),
            list(domain).index("previous calendar quarter"),
        )

    def test_unknown_bundle_does_not_write_the_parser(self) -> None:
        assets = self.root / "static" / "assets"
        (assets / "calendar.chunk.js").write_text("no calendar options here", encoding="utf-8")
        before = (self.root / "utils" / "date_parser.py").read_text(encoding="utf-8")
        with self.assertRaises(PatchError):
            apply_patch(self.root)
        self.assertEqual((self.root / "utils" / "date_parser.py").read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
