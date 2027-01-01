# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for check --forms, on made-up scripts and plugins. Run: python -I -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import struct
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
spec = importlib.util.spec_from_file_location("sf_papyrus_ref", os.path.join(ROOT, "sf_papyrus_ref.py"))
ref_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref_mod)

LIGHT, MEDIUM = 0x100, 0x400


def record(sig, form_id, body=b"", flags=0):
    return struct.pack("<4sIII8x", sig, len(body), flags, form_id) + body


def sub(sig, body):
    return struct.pack("<4sH", sig, len(body)) + body


def plugin(flags, masters, records, before_masters=b""):
    """A plugin's bytes: its header, then one group that holds the (type, FormID[, flags]) records."""
    head = sub(b"HEDR", bytes(12)) + before_masters
    head += b"".join(sub(b"MAST", m.encode() + b"\0") + sub(b"DATA", bytes(8)) for m in masters)
    body = b"".join(record(s, i, b"abc", *more) for s, i, *more in records)
    return record(b"TES4", 0, head, flags) + struct.pack("<4sI4sI8x", b"GRUP", 24 + len(body), b"MISC", 0) + body


PLUGINS = {
    "SfprBase.esm": plugin(0, [], [(b"QUST", 0x000801), (b"REFR", 0x000802)]),
    # one full master, so its own records start with 01; it changes SfprBase's 0x000801
    "SfprFull.esm": plugin(0, ["SfprBase.esm"], [(b"QUST", 0x00000801), (b"REFR", 0x01000801), (b"QUST", 0x01000802),
                                                 (b"ACHR", 0x01000803)]),
    "SfprMedium.esm": plugin(MEDIUM, ["SfprBase.esm"], [(b"MISC", 0xFD001234)]),
    "SfprLight.esm": plugin(LIGHT, ["SfprBase.esm"], [(b"MISC", 0xFE000800), (b"KYWD", 0x01000801)]),
    # a top byte past the one full master is its own too: some tools count the light master
    "SfprOdd.esm": plugin(LIGHT, ["SfprBase.esm", "SfprLight.esm"], [(b"MISC", 0x02000807)]),
    "SfprLight2.esm": plugin(LIGHT, ["SfprBase.esm", "SfprLight.esm"], [(b"MISC", 0xFE000805), (b"MISC", 0xFE001806)]),
}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ref_mod.main(["check", *argv, "--quiet", "--no-local"])
    return code, out.getvalue(), err.getvalue()


class Forms(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "game data")
        os.makedirs(self.data)
        for name, content in PLUGINS.items():
            self.put(name, content)

    def put(self, name, content):
        with open(os.path.join(self.data, name), "wb") as f:
            f.write(content)

    def script(self, *calls):
        path = os.path.join(self.tmp.name, "SfprUser.psc")
        with open(path, "w", encoding="utf-8") as f:
            f.write("Scriptname SfprUser extends Quest\nFunction Go()\n" + "\n".join(calls) + "\nEndFunction\n")
        return path

    def look(self, path):
        code, out, err = run(path, "--forms", "--data", self.data, "--json")
        doc = json.loads(out)
        return code, doc, [(x["rule"], x["call"]) for x in doc["findings"]], err

    def missing(self, *calls):
        """The IDs reported as missing for calls written as (ID text, plugin)."""
        path = self.script(*(f'  Game.GetFormFromFile({i}, "{p}")' for i, p in calls))
        _, doc, rows, _ = self.look(path)
        self.assertEqual(len(doc["forms_looked_up"]), len(calls))
        self.assertTrue(all(r == "form-missing" for r, _ in rows))
        return [x["line"] - 3 for x in doc["findings"]]

    def test_source_and_compiled_agree(self):
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                code, doc, rows, _ = self.look(os.path.join(FIXTURES, "SfprForms" + ext))
                self.assertEqual(code, 1)
                self.assertEqual(rows, [("form-not-placed", 'Game.GetFormFromFile(0xA000802, "SfprFull.esm")'),
                                        ("form-missing", 'Game.GetFormFromFile(0x0008FF, "SfprFull.esm")')])
                self.assertEqual([x["line"] for x in doc["findings"]], [10, 11])
                self.assertEqual([(x["line"], x["record_type"]) for x in doc["forms_looked_up"]],
                                 [(9, "REFR"), (10, "QUST"), (11, ""), (15, "QUST")])
                self.assertEqual([(x["line"], x["reason"]) for x in doc["forms_not_checked"]],
                                 [(12, "its ID is not a constant in this script"),
                                  (13, "its ID is not a constant in this script"),
                                  (14, "SfprAbsent.esm is not in the --data folder")])

    def test_an_id_passed_through_a_function_of_the_script(self):
        """The calls of a function that passes its own unchanged parameter on are looked up, one level deep."""
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                code, doc, _, _ = self.look(os.path.join(FIXTURES, "SfprFetch" + ext))
                self.assertEqual(code, 1)
                call = 'Game.GetFormFromFile(0x000802, "SfprFull.esm")'
                self.assertEqual(sorted((x["line"], x["rule"]) for x in doc["findings"]),
                                 [(28, "form-missing"), (29, "form-not-placed"), (32, "form-missing"), (35, "form-missing")])
                message = next(x["message"] for x in doc["findings"] if x["line"] == 29)
                self.assertEqual(message.replace("objectreference", "ObjectReference"),  # as the .pex spells it
                                 f"{call} as ObjectReference gives None: that ID holds record type QUST, not a reference "
                                  "placed in the world (called through Fetch)")
                self.assertEqual(sorted((x["line"], x["plugin"], x["through"]) for x in doc["forms_looked_up"]),
                                 [(27, "SfprFull.esm", "Fetch"), (28, "SfprFull.esm", "Fetch"),
                                  (29, "SfprFull.esm", "Fetch"), (31, "SfprBase.esm", "FetchIn"),
                                  (32, "SfprBase.esm", "FetchIn"), (35, "SfprFull.esm", "Pick")])
                only = "so only the calls of {0} in this script and in the checked scripts that extend it were looked up"
                self.assertEqual(sorted((x["line"], x["reason"]) for x in doc["forms_not_checked"]),
                                 [(11, "its ID is a parameter of Fetch, " + only.format("Fetch")),
                                  (14, "its ID and plugin name are parameters of FetchIn, " + only.format("FetchIn")),
                                  (18, "its ID is not a constant in this script"),
                                  (21, "its ID is not a constant in this script (called through FetchIn)"),
                                  (24, "its ID is a parameter of Pick, " + only.format("Pick")),
                                  (30, "its ID is not a constant in this script (called through Fetch)")])

    def test_a_function_that_may_not_look_its_id_up(self):
        """No error through a function that tests anything before its lookup, or that makes several."""
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                _, doc, _, _ = self.look(os.path.join(FIXTURES, "SfprBranch" + ext))
                self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"] if x["rule"] != "debugonly"],
                                 [(46, "form-missing")])
                self.assertEqual(sorted((x["line"], x["plugin"]) for x in doc["forms_looked_up"]),
                                 [(39, "SfprFull.esm"), (40, "SfprFull.esm"), (41, "SfprFull.esm"), (43, "SfprFull.esm"),
                                  (46, "SfprFull.esm")])
                notes = {(x["line"], x["plugin"]): x["reason"] for x in doc["forms_not_checked"] if "through" in x}
                self.assertEqual(sorted(notes), [(38, "SfprFull.esm"), (40, "SfprBase.esm"), (41, "SfprBase.esm"),
                                                 (42, "SfprFull.esm"), (44, "SfprFull.esm"), (45, "SfprFull.esm")])
                self.assertEqual(notes[40, "SfprBase.esm"],
                                 "Which may not make or need this lookup for these arguments; if it does, "
                                 'Game.GetFormFromFile(0x000803, "SfprBase.esm") returns None: SfprBase.esm has no record '
                                 "with that ID")

    def test_script_names_given_to_castas(self):
        """A name that no known script has is listed with its line, and is no error; a name only the game knows is noted."""
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                path = os.path.join(FIXTURES, "SfprCast" + ext)
                code, doc, rows, _ = self.look(path)
                self.assertEqual((code, rows), (0, []))
                self.assertEqual([(x["line"], x["script"], x["found"]) for x in doc["cast_as"]],
                                 [(7, None, None), (10, "SfprCast", True), (11, "ObjectReference", True),
                                  (12, "SfprSpace:Tipo", False), (13, "SfprOther", False), (14, None, None),
                                  (15, "SfprOther", False)])
                code, out, _ = run(path, "--forms", "--data", self.data)
                self.assertEqual(code, 0)
                self.assertEqual(out.count("note: this CastAs call was not checked: its script name is not a constant"), 2)
                self.assertIn("It looked for the scripts that 5 CastAs calls name; 2 calls could not be checked.", out)
                self.assertIn("No script of these names was found", out)
                self.assertIn(": SfprOther, SfprSpace:Tipo.\n", out)

    def test_a_castas_name_from_the_library_is_known(self):
        lib = os.path.join(self.tmp.name, "lib")
        os.makedirs(lib)
        with open(os.path.join(lib, "SfprOther.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprOther extends Quest\n")
        path = self.script('  CastAs("sfprother")')
        self.assertEqual([x["found"] for x in self.look(path)[1]["cast_as"]], [False])
        self.assertIn("It looked for the scripts that 1 CastAs call names; 0 calls could not be checked.",
                      run(path, "--forms", "--data", self.data)[1])
        _, out, _ = run(path, "--forms", "--data", self.data, "--library", lib, "--json")
        self.assertEqual([x["found"] for x in json.loads(out)["cast_as"]], [True])

    def test_without_castas_nothing_is_said(self):
        path = self.script('  Game.GetFormFromFile(0x801, "SfprBase.esm")')
        self.assertEqual(self.look(path)[1]["cast_as"], [])
        self.assertNotIn("CastAs", run(path, "--forms", "--data", self.data)[1])

    def test_a_function_that_is_not_followed(self):
        """A function written twice (in a state too) or that changes its parameter keeps the note it had."""
        fetch = 'Form Function Fetch(Int aiID)\n{}  Return Game.GetFormFromFile(aiID, "SfprFull.esm")\nEndFunction\n'
        path = os.path.join(self.tmp.name, "SfprUser.psc")
        for change in ("  aiID = 5\n", "  AIID += 1\n", "  aiID=5\n"):
            with open(path, "w", encoding="utf-8") as f:
                f.write("Scriptname SfprUser extends Quest\nFunction Go()\n  Fetch(0x999)\nEndFunction\n" + fetch.format(change))
            _, doc, rows, _ = self.look(path)
            self.assertEqual((rows, [x["line"] for x in doc["forms_not_checked"]]), ([], [7]), change)
        with open(path, "w", encoding="utf-8") as f:
            f.write("Scriptname SfprUser extends Quest\nFunction Go()\n  Fetch(0x999)\nEndFunction\n" + fetch.format("")
                    + "State Busy\n" + fetch.format("") + "EndState\n")
        _, doc, rows, _ = self.look(path)
        self.assertEqual((rows, [x["line"] for x in doc["forms_not_checked"]]), ([], [6, 10]))

    def test_a_parameter_left_out_takes_its_default(self):
        path = os.path.join(self.tmp.name, "SfprDefault.psc")
        with open(path, "w", encoding="utf-8") as f:
            f.write('Scriptname SfprDefault extends Quest\n'
                    'Form Function Fetch(Int aiID = 0x8FF, String asPlugin = "SfprFull.esm", Int aiMore = 1)\n'
                    '  Return Game.GetFormFromFile(aiID, asPlugin)\nEndFunction\n'
                    'Function Go()\n'
                    '  Fetch(0x999)\n'                             # 6: the plugin name's default
                    '  Fetch()\n'                                  # 7: both defaults
                    '  Fetch(0x8FE, "SfprBase.esm")\n'             # 8: what is given wins
                    '  Fetch(aiMore = 2)\n'                        # 9: named: not worked out
                    'EndFunction\n')
        code, doc, rows, _ = self.look(path)
        self.assertEqual([(x["line"], x["call"]) for x in doc["findings"]], [
            (6, 'Game.GetFormFromFile(0x000999, "SfprFull.esm")'),
            (7, 'Game.GetFormFromFile(0x0008FF, "SfprFull.esm")'),
            (8, 'Game.GetFormFromFile(0x0008FE, "SfprBase.esm")')])
        self.assertIn(9, [x["line"] for x in doc["forms_not_checked"]])

    def test_calls_from_scripts_that_extend_the_wrappers_script(self):
        names = ("SfprBaseFetch", "SfprMidFetch", "SfprChildFetch")
        files = {ext: [os.path.join(FIXTURES, n + ext) for n in names] for ext in (".psc", ".pex")}
        child = [(8, "0x000999"), (9, "0x0008FF"), (10, "0x0008FD")]

        def looked(*paths):
            _, out, _ = run(*paths, "--forms", "--data", self.data, "--json")
            doc = json.loads(out)
            return sorted((x["line"], x["call"].split("(")[1].split(",")[0]) for x in doc["findings"] if "(" in x["call"]), doc

        for ext, given in files.items():
            with self.subTest(ext):
                rows, doc = looked(*given)
                self.assertEqual(rows, child)
                self.assertEqual({x["file"] for x in doc["findings"]}, {given[2]})
                self.assertTrue(all(x["message"].endswith("(called through Fetch)") for x in doc["findings"]))
        with self.subTest("a .pex keeps no defaults, so a call that leaves the ID out is not checked"):
            rows, doc = looked(*files[".pex"][:2], files[".psc"][2])
            self.assertEqual(rows, child[:2])
            self.assertIn(10, [x["line"] for x in doc["forms_not_checked"]])
        with self.subTest("both kinds: a corrected source does not hide the .pex, which has the old calls"):
            mended = os.path.join(self.tmp.name, "SfprChildFetch.psc")
            with open(mended, "w", encoding="utf-8") as f:
                f.write("Scriptname SfprChildFetch extends SfprMidFetch\nFunction Go()\n  Fetch(0x802)\nEndFunction\n")
            for given in ((*files[".pex"], *files[".psc"][:2], mended), (*files[".psc"][:2], mended, *files[".pex"])):
                rows, doc = looked(*given)
                self.assertEqual(rows, child)
                self.assertEqual({x["file"] for x in doc["findings"]}, {files[".pex"][2]})
                self.assertIn((mended, 3), [(x["file"], x["line"]) for x in doc["forms_looked_up"]])
                # Each wrapper's own line says the same in both files.
                self.assertEqual(len({x["reason"] for x in doc["forms_not_checked"] if x["line"] == 4}), 1)
        with self.subTest("the README's limit: of two copies of a parent, the first one read counts"):
            old = os.path.join(self.tmp.name, "SfprBaseFetch.psc")
            with open(old, "w", encoding="utf-8") as f:
                f.write("Scriptname SfprBaseFetch extends Quest\n")
            self.assertEqual(looked(old, *files[".psc"])[0], [])
            self.assertEqual(looked(*files[".psc"], old)[0], child)
        with self.subTest("a .pex of an older source beside it: each kind goes to its own"):
            folder = os.path.join(self.tmp.name, "both")
            shutil.copytree(FIXTURES, folder, ignore=lambda _, found: [x for x in found if x[:-4] not in names])
            with open(os.path.join(folder, "SfprBaseFetch.psc"), "a", encoding="utf-8") as f:
                f.write("Function More()\nEndFunction\n")
            self.assertEqual(looked(folder)[0], sorted(child * 2))
        with self.subTest("the .psc files in one place and the .pex files in another"):
            names += "SfprReturn", "SfprReturnChild"
            together = sorted(looked(*(os.path.join(FIXTURES, n + ext) for ext in files for n in names))[0])
            self.assertIn((5, "0x000801"), together)
            for ext in files:
                shutil.copytree(FIXTURES, os.path.join(self.tmp.name, "apart", ext[1:]),
                                ignore=lambda _, found: [x for x in found if x[:-4] not in names or x[-4:] != ext])
            rows, doc = looked(os.path.join(self.tmp.name, "apart"))
            self.assertEqual((rows, doc["copies_that_differ"]), (together, []))
        with self.subTest("a lookup in an If, which a .pex casts to Bool"):
            kid = os.path.join(self.tmp.name, "SfprKid.psc")
            with open(kid, "w", encoding="utf-8") as f:
                f.write("Scriptname SfprKid extends SfprBranch\nFunction Run()\n  After(0x0008FC)\nEndFunction\n")
            pex = os.path.join(self.tmp.name, "SfprBranch.pex")
            shutil.copy(os.path.join(FIXTURES, "SfprBranch.pex"), pex)
            _, doc = looked(os.path.join(FIXTURES, "SfprBranch.psc"), pex, kid)
            self.assertEqual([x["line"] for x in doc["findings"] if x["file"] == kid], [3])
        with self.subTest("a parent that is not checked"):
            self.assertEqual(looked(files[".psc"][0], files[".psc"][2])[0], [])

    def test_a_comparison_does_not_change_a_parameter(self):
        path = os.path.join(self.tmp.name, "SfprUser.psc")
        with open(path, "w", encoding="utf-8") as f:
            f.write("Scriptname SfprUser extends Quest\nFunction Go(Int aiID)\n  Other.Fetch(0x998)\n  Fetch(aiID)\n"
                    "  Fetch(0x999)\nEndFunction\nForm Function Fetch(Int aiID, Bool abLog = False)\n  Bool b = aiID == 5\n"
                    '  Form found = Game.GetFormFromFile(aiID, "SfprFull.esm")\n  If aiID == 0 || abLog\n  EndIf\n'
                    "  Return found\nEndFunction\n")
        _, doc, rows, _ = self.look(path)
        self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]], [(5, "form-missing")])
        self.assertEqual(sorted(x["line"] for x in doc["forms_not_checked"]), [4, 9])

    def test_text_in_a_struct_does_not_shift_the_plugin_name(self):
        path = os.path.join(self.tmp.name, "SfprUser.psc")
        with open(path, "w", encoding="utf-8") as f:
            f.write('Scriptname SfprUser extends Quest\nStruct SfprPair\n  String Note = "SfprFull.esm"\nEndStruct\n'
                    'Function Go()\n  Game.GetFormFromFile(0x000999, "SfprBase.esm")\nEndFunction\n')
        self.assertEqual(self.look(path)[2], [("form-missing", 'Game.GetFormFromFile(0x000999, "SfprBase.esm")')])

    def test_allow_silences_the_lookups(self):
        path = self.script('  Game.GetFormFromFile(0x000999, "SfprBase.esm")')
        self.assertEqual(self.look(path)[0], 1)
        code, out, _ = run(path, "--forms", "--data", self.data, "--allow", "Game.GetFormFromFile", "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["findings"], len(doc["forms_looked_up"])), (0, [], 1))

    def test_ids_by_plugin_kind(self):
        self.assertEqual(self.missing(("0x000801", "sfprbase.ESM"), ("0x000803", "SfprBase.esm")), [1])
        self.assertEqual(self.missing(("0x1234", "SfprMedium.esm"), ("0xFD071234", "SfprMedium.esm"),
                                      ("0x1235", "SfprMedium.esm"), ("0x011234", "SfprMedium.esm")), [2, 3])
        self.assertEqual(self.missing(("0x800", "SfprLight.esm"), ("2049", "SfprLight.esm"),
                                      ("0xFE123800", "SfprLight.esm"), ("0x802", "SfprLight.esm"),
                                      ("0x1800", "SfprLight.esm")), [3, 4])
        self.assertEqual(self.missing(("0x807", "SfprOdd.esm"), ("0x808", "SfprOdd.esm")), [1])
        # SfprLight2's own records are FE001; FE000 is its light master, so 0x805 is not its own
        self.assertEqual(self.missing(("0x806", "SfprLight2.esm"), ("0x805", "SfprLight2.esm")), [1])

    def test_a_changed_record_belongs_to_the_master(self):
        self.put("SfprPatch.esm", plugin(0, ["SfprBase.esm"], [(b"QUST", 0x00000801)]))
        code, out, _ = run(self.script('  Game.GetFormFromFile(0x801, "SfprPatch.esm")'), "--forms", "--data", self.data)
        self.assertEqual(code, 1)
        self.assertIn("SfprPatch.esm only changes that QUST record, which belongs to SfprBase.esm. Name SfprBase.esm "
                      "instead", out)

    def test_a_deleted_record_is_an_error(self):
        self.put("SfprCut.esm", plugin(0, [], [(b"REFR", 0x801, 0x20), (b"REFR", 0x802, 0x400), (b"QUST", 0x803, 0x420)]))
        path = self.script('  Game.GetFormFromFile(0x801, "SfprCut.esm") as ObjectReference',
                           '  Game.GetFormFromFile(0x802, "SfprCut.esm") as ObjectReference',
                           '  Game.GetFormFromFile(0x803, "SfprCut.esm") as SfprUnknown')
        code, doc, rows, _ = self.look(path)
        self.assertEqual((code, [(x["line"], x["rule"]) for x in doc["findings"]]),
                         (1, [(3, "form-deleted"), (5, "form-deleted")]))
        self.assertEqual(doc["findings"][0]["message"], 'Game.GetFormFromFile(0x000801, "SfprCut.esm") names a deleted '
                         "record: SfprCut.esm marks that REFR record as deleted")
        self.assertEqual((len(doc["forms_looked_up"]), doc["forms_not_checked"]), (3, []))

    def test_placed_references(self):
        path = self.script('  Actor a = Game.GetFormFromFile(0x803, "SfprFull.esm") as ObjectReference as Actor',
                           '  Bool b = (Game.GetFormFromFile(0x802, "SfprFull.esm") as Quest).IsRunning()',
                           '  Game.GetFormFromFile(0x802, "SfprFull.esm") as ObjectReference')
        _, doc, rows, _ = self.look(path)
        self.assertEqual([x["line"] for x in doc["findings"]], [5])
        self.assertEqual(rows[0][0], "form-not-placed")

    def test_every_row_of_the_cast_table(self):
        """Each type in the table takes every record type of its row, and no other."""
        table = ref_mod.pluginread.SCRIPT_RECORDS
        self.assertGreater(len(table), 50)
        every = sorted({sig for sigs in table.values() for sig in sigs} | {"TXST"})
        self.put("SfprAll.esm", plugin(0, [], [(sig.encode(), 0x800 + i) for i, sig in enumerate(every)]))
        rows = [(script, sig) for script in table for sig in every]
        path = self.script(*(f'  Game.GetFormFromFile({0x800 + every.index(sig)}, "SfprAll.esm") as {script}'
                             for script, sig in rows))
        _, doc, _, _ = self.look(path)
        self.assertEqual((len(doc["forms_looked_up"]), doc["forms_not_checked"]), (len(rows), []))
        wrong = {rows[x["line"] - 3] for x in doc["findings"]}
        self.assertEqual(wrong, {(script, sig) for script, sig in rows if sig not in table[script]})

    def test_a_type_takes_the_records_of_the_types_that_extend_it(self):
        table = ref_mod.pluginread.SCRIPT_RECORDS
        for parent, child in (("activator", "furniture"), ("static", "movablestatic"), ("miscobject", "key"),
                              ("keyword", "locationreftype"), ("objectreference", "actor"),
                              ("objectreference", "spaceshipreference")):
            self.assertLessEqual(set(table[child]), set(table[parent]), parent)

    def test_a_cast_to_a_type_the_record_cannot_be(self):
        with open(os.path.join(self.tmp.name, "SfprMain.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprMain extends Quest\n")
        self.script('  Game.GetFormFromFile(0x802, "SfprFull.esm") as SfprMain',
                    '  Game.GetFormFromFile(0x801, "SfprFull.esm") as SfprMain',
                    '  Game.GetFormFromFile(0x802, "SfprFull.esm") As miscobject',
                    '  Game.GetFormFromFile(0x801, "SfprFull.esm") as Actor',
                    '  Game.GetFormFromFile(0x803, "SfprFull.esm") as Actor',
                    '  Game.GetFormFromFile(0x801, "SfprFull.esm") as Form')
        _, doc, _, _ = self.look(self.tmp.name)
        self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]],
                         [(n, "form-wrong-type") for n in (4, 5, 6)])
        self.assertEqual([x["message"].split(" as ")[1] for x in doc["findings"]],
                         ["SfprMain gives None: that ID holds record type REFR, not QUST",
                          "miscobject gives None: that ID holds record type QUST, not COBJ, KEYM or MISC",
                          "Actor gives None: that ID holds record type REFR, not ACHR"])
        self.assertEqual((len(doc["forms_looked_up"]), doc["forms_not_checked"]), (6, []))

    def test_a_cast_to_a_type_not_in_the_table_is_counted(self):
        path = self.script('  Game.GetFormFromFile(0x802, "SfprFull.esm") as WordOfPower',
                           '  Game.GetFormFromFile(0x999, "SfprFull.esm") as WordOfPower')
        _, doc, rows, _ = self.look(path)
        self.assertEqual(rows, [("form-missing", 'Game.GetFormFromFile(0x000999, "SfprFull.esm")')])
        self.assertEqual([(x["line"], x["reason"]) for x in doc["forms_not_checked"]],
                         [(3, "its ID holds record type QUST, and which record types WordOfPower can be is not known")])
        self.assertIn("1 call could not be checked", run(path, "--forms", "--data", self.data)[1])

    def test_a_cast_after_brackets_around_the_call(self):
        """(Game.GetFormFromFile(...)) as Type is the same cast; Name(Game.GetFormFromFile(...)) as Type casts what
        Name returns, and a sum in the brackets is no single call."""
        call = 'Game.GetFormFromFile(0x802, "SfprFull.esm")'
        path = self.script(f"  x = ({call}) as ObjectReference", f"  x = (( {call} ) ) As ObjectReference",
                           f"  If ({call}) as ObjectReference", "  EndIf",
                           f"  x = Owner({call}) as ObjectReference", f"  x = (Owner({call})) as ObjectReference",
                           f"  x = (1 + {call}) as ObjectReference", f"  x = ({call} == None) as ObjectReference",
                           f"  x = ({call})")
        _, doc, rows, _ = self.look(path)
        self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]], [(n, "form-not-placed") for n in (3, 4, 5)])
        self.assertEqual(len(doc["forms_looked_up"]), 8)

    def test_each_cast_in_a_row_is_judged(self):
        """The first cast that the record can't be gives the error. Nothing past a cast to Bool is judged."""
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                _, doc, _, _ = self.look(os.path.join(FIXTURES, "SfprChain" + ext))
                self.assertEqual([(x["line"], x["rule"], x["message"].split(") as ")[1].split()[0].lower())
                                  for x in doc["findings"]],
                                 [(5, "form-wrong-type", "quest"), (8, "form-not-placed", "objectreference"),
                                  (9, "form-wrong-type", "quest"), (11, "form-wrong-type", "quest"),
                                  (12, "form-wrong-type", "quest")])
                self.assertEqual((len(doc["forms_looked_up"]), doc["forms_not_checked"]), (8, []))

    def test_a_later_cast_of_the_variable_that_keeps_the_form(self):
        # An optimized .pex writes the lookup and its cast straight into the script's variable.
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                code, doc, _, _ = self.look(os.path.join(FIXTURES, "SfprStore" + ext))
                self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]], [(25, "form-wrong-type")])
                self.assertEqual(sorted(x["line"] for x in doc["forms_looked_up"]), [18, 20, 22, 24, 25])
                self.assertEqual(code, 1)

    def test_a_cast_of_what_a_wrapper_returns(self):
        """It is judged after the wrapper's own cast, when the wrapper's one Return is the lookup."""
        for ext in (".psc", ".pex"):
            with self.subTest(ext):
                given = [os.path.join(FIXTURES, n + ext) for n in ("SfprReturn", "SfprReturnChild")]
                _, out, _ = run(*given, "--forms", "--data", self.data, "--json")
                doc = json.loads(out)
                self.assertEqual(sorted((os.path.basename(x["file"]).split(".")[0], x["line"], x["rule"],
                                         x["message"].split(") as ")[1].split()[0].lower()) for x in doc["findings"]),
                                 [("SfprReturn", 29, "form-wrong-type", "quest"),
                                  ("SfprReturn", 31, "form-wrong-type", "quest"),
                                  ("SfprReturn", 32, "form-wrong-type", "quest"),
                                  ("SfprReturn", 33, "form-not-placed", "objectreference"),
                                  ("SfprReturnChild", 5, "form-wrong-type", "quest")])

    def test_a_cast_that_is_not_known_among_others(self):
        """A later cast the record can't be still gives None; otherwise the call is listed as not checked."""
        path = self.script(*(f'  x = (Game.GetFormFromFile({i}, "SfprFull.esm") as WordOfPower) as Quest'
                             for i in ("0x801", "0x802")))
        _, doc, rows, _ = self.look(path)
        self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]], [(3, "form-wrong-type")])
        self.assertEqual([(x["line"], x["reason"]) for x in doc["forms_not_checked"]],
                         [(4, "its ID holds record type QUST, and which record types WordOfPower can be is not known")])

    def test_casts_to_scripts_that_extend_objectreference(self):
        with open(os.path.join(self.tmp.name, "SfprRef.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprRef extends ObjectReference\n")
        self.script('  Game.GetFormFromFile(0x802, "SfprFull.esm") as Actor',
                    '  Game.GetFormFromFile(0x802, "SfprFull.esm") as SfprRef',
                    '  Game.GetFormFromFile(0x802, "SfprFull.esm") as SfprUnknown',
                    '  Game.GetFormFromFile(0x801, "SfprFull.esm") as SfprUnknown',
                    '  Game.GetFormFromFile(0x802, "SfprFull.esm") as Quest')
        _, doc, rows, _ = self.look(self.tmp.name)
        self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]],
                         [(3, "form-not-placed"), (4, "form-not-placed")])
        self.assertEqual([(x["line"], x["reason"]) for x in doc["forms_not_checked"]],
                         [(line, f"its ID holds record type {sig}, and which record types SfprUnknown can be is not "
                                 "known, because SfprUnknown was not found") for line, sig in ((5, "QUST"), (6, "REFR"))])
        self.assertEqual([x["line"] for x in doc["forms_looked_up"]], [3, 4, 7])

    def test_casts_to_built_in_types_are_no_scripts(self):
        """If GetFormFromFile(...), the usual test for a mod, compiles to a cast to Bool."""
        _, doc, rows, _ = self.look(self.script(*(f'  x = Game.GetFormFromFile(0x802, "SfprFull.esm") as {t}'
                                                  for t in ("Bool", "string", "Var"))))
        self.assertEqual((rows, doc["forms_not_checked"], len(doc["forms_looked_up"])), ([], [], 3))

    def test_the_log_never_replaces_the_name_list(self):
        names = os.path.join(self.tmp.name, "names.txt")
        with open(ref_mod.DEFAULT_DATA, "rb") as f, open(names, "wb") as g:
            g.write(f.read())
        size = os.path.getsize(names)
        with mock.patch.object(ref_mod, "DEFAULT_DATA", names):
            code, _, err = run(self.script("  Go()"), "--forms", "--data", self.data, "--log", names)
        self.assertEqual((code, os.path.getsize(names)), (2, size))
        self.assertIn("is the same file as", err)

    def test_ids_the_game_itself_holds(self):
        """The player (0x14) and other IDs below 0x800 are in no plugin."""
        self.put("Starfield.esm", plugin(0, [], [(b"MISC", 0x07), (b"MISC", 0x801)]))
        code, doc, rows, _ = self.look(self.script('  Game.GetFormFromFile(0x14, "Starfield.esm") as Actor',
                                                   '  Game.GetFormFromFile(0x7, "Starfield.esm")',
                                                   '  Game.GetFormFromFile(0x802, "Starfield.esm")',
                                                   '  Game.GetFormFromFile(0x14, "SfprBase.esm")'))
        self.assertEqual([(x["line"], x["rule"]) for x in doc["findings"]], [(5, "form-missing"), (6, "form-missing")])
        self.assertEqual([x["line"] for x in doc["forms_not_checked"]], [3])
        self.assertIn("below 0x800", doc["forms_not_checked"][0]["reason"])

    def test_a_folder_that_cannot_be_listed(self):
        with mock.patch.object(ref_mod.pluginread.os, "listdir", side_effect=PermissionError(13, "Permission denied")):
            code, out, err = run(self.script("  Go()"), "--forms", "--data", self.data)
        self.assertEqual((code, out), (2, ""))
        self.assertIn(f"Error: {self.data} could not be read (Permission denied)", err)

    def test_strings_on_a_line_stay_with_their_call(self):
        path = self.script('  Log("a, b" + "", Game.GetFormFromFile(0x801, "SfprFull.esm"), "SfprBase.esm") ; "x"',
                           '  Log("" + Game.GetFormFromFile(0x803, "SfprFull.esm") + Game.GetFormFromFile(0x802, "SfprBase.esm"))')
        _, doc, rows, _ = self.look(path)
        self.assertEqual(rows, [])
        self.assertEqual([(x["form_id"], x["plugin"]) for x in doc["forms_looked_up"]],
                         [(0x801, "SfprFull.esm"), (0x803, "SfprFull.esm"), (0x802, "SfprBase.esm")])

    def test_a_long_header_entry(self):
        long_entry = sub(b"XXXX", struct.pack("<I", 70000)) + struct.pack("<4sH", b"ONAM", 0) + bytes(70000)
        self.put("SfprLong.esm", plugin(0, ["SfprBase.esm"], [(b"MISC", 0x01000800)], long_entry))
        self.assertEqual(self.missing(("0x800", "SfprLong.esm"), ("0x801", "SfprLong.esm")), [1])

    def test_a_missing_master_is_named(self):
        self.put("SfprLost.esm", plugin(LIGHT, ["SfprGone.esm"], [(b"MISC", 0xFE000800)]))
        code, doc, rows, _ = self.look(self.script('  Game.GetFormFromFile(0x800, "SfprLost.esm")'))
        self.assertEqual((code, rows), (0, []))
        self.assertEqual(doc["forms_not_checked"][0]["reason"],
                         "SfprGone.esm, which SfprLost.esm needs, is not in the --data folder")

    def test_damaged_plugins_are_errors(self):
        for content, why in ((PLUGINS["SfprBase.esm"][:-2], "damaged or cut off"),
                             (PLUGINS["SfprBase.esm"][:-20], "damaged or cut off"),
                             (PLUGINS["SfprBase.esm"][:30], "inside its header"), (b"not a plugin", "TES4")):
            with self.subTest(why):
                self.put("SfprBad.esm", content)
                code, out, err = run(self.script('  Game.GetFormFromFile(0x999, "SfprBad.esm")'), "--forms",
                                     "--data", self.data)
                self.assertEqual(code, 2)
                self.assertIn("SfprBad.esm: ", err)
                self.assertIn(why, err)
                self.assertIn("this GetFormFromFile call was not checked: SfprBad.esm could not be read", out)

    def test_result_line_counts_the_rows(self):
        code, out, _ = run(os.path.join(FIXTURES, "SfprForms.psc"), "--forms", "--data", self.data)
        self.assertEqual(code, 1)
        self.assertEqual((out.count(": error: "), out.count(": note: ")), (2, 3))
        self.assertIn("found 2 errors and 0 warnings.", out)
        self.assertIn("It looked up 4 GetFormFromFile calls in 1 plugin; 3 calls could not be checked.", out)

    def test_the_folder_is_required(self):
        path = os.path.join(FIXTURES, "SfprForms.psc")
        for given in ([], ["--data", os.path.join(self.data, "typo")]):
            code, _, err = run(path, "--forms", *given)
            self.assertEqual(code, 2)
            self.assertIn("--forms needs --data <folder>", err)
            self.assertIn((given or ["official-names.json"])[-1] + " is not a folder", err)
        code, _, err = run(path, "--forms", "--data", FIXTURES)
        self.assertEqual(code, 2)
        self.assertIn("no plugin (.esm, .esp or .esl)", err)

    def test_the_folder_without_forms_names_the_option(self):
        code, _, err = run(os.path.join(FIXTURES, "SfprForms.psc"), "--data", self.data)
        self.assertEqual(code, 2)
        self.assertIn(f"{self.data} is a folder", err)
        self.assertIn("add --forms", err)
        self.assertNotIn("Reinstall", err)

    def test_nothing_changes_without_the_option(self):
        code, out, _ = run(os.path.join(FIXTURES, "SfprForms.psc"), "--json")
        self.assertEqual(code, 0)
        self.assertFalse([k for k in json.loads(out) if k.startswith(("forms", "data_folder"))])


if __name__ == "__main__":
    unittest.main()
