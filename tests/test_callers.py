# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for the callers command, on made-up scripts. Run: python -I -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("sf_papyrus_ref", os.path.join(ROOT, "sf_papyrus_ref.py"))
ref_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref_mod)

SOURCES = {
    "SfprRoles.psc": "Scriptname SfprRoles extends Quest\n\nFunction SetReady(Actor akWho)\nEndFunction\n"
                     "Function Reset()\n  setready(None)\nEndFunction\n",
    "SfprCrew.psc": "Scriptname SfprCrew extends SfprRoles\n",
    "SfprOther.psc": "Scriptname SfprOther extends Quest\nFunction SetReady(Actor akWho)\nEndFunction\n",
    "SfprUser.psc": "Scriptname SfprUser extends Quest\n"          # 1
                    "SfprCrew Property Crew Auto\n"                # 2
                    "SfprOther Property Other Auto\n"              # 3
                    "SfprHolder Property Holder Auto\n"            # 4
                    "Form[] Property Things Auto\n"                # 5
                    "Event OnQuestInit()\n"                        # 6
                    "  Crew.SetReady(None) ; SetReady(None)\n"     # 7
                    "  Other.SetReady(None)\n"                     # 8
                    "  Holder.Crew.SetReady(None)\n"               # 9: the type of Holder.Crew is not known
                    "  Debug.Trace(\"Crew.SetReady(None)\")\n"     # 10
                    "  (Other as SfprCrew).SetReady( \\\n    None)\n"  # 11, 12
                    "  Things.Find(None)\n"                        # 13
                    "EndEvent\n",
    "Fragments/Quests/QF_SfprQuest01_0100ABCD.psc":
        "Scriptname Fragments:Quests:QF_SfprQuest01_0100ABCD extends Quest\n"
        "Function Fragment_Stage_0010_Item_00()\n  SfprQuest02.SetStage(20)\nEndFunction\n"
        "Quest Property SfprQuest02 Auto\n",
    "SfprHolder.psc": "Scriptname SfprHolder extends Quest\nQuest Property SfprQuest01 Auto\n",
    "SfprStarter.psc": "Scriptname SfprStarter extends Quest\nQuest Property SfprQuest01 Auto\n"
                       "Function Go()\n  ; SfprQuest01.Stop()\n  (SfprQuest01 as SfprRoles).SetReady(None)\n"
                       "  If SfprQuest01\n    SfprQuest01.Start()\n  EndIf\nEndFunction\n",
}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ref_mod.main(["callers", *argv, "--quiet"])
    return code, out.getvalue(), err.getvalue()


class Callers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.src = os.path.join(cls.tmp.name, "my sources")
        cls.zip = os.path.join(cls.tmp.name, "sources.zip")
        with zipfile.ZipFile(cls.zip, "w") as z:
            for rel, text in SOURCES.items():
                p = os.path.join(cls.src, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
                z.writestr(rel, text)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def rows(self, *argv, sources=None):
        code, out, err = run(*argv, "--sources", sources or self.src, "--no-local", "--json")
        self.assertEqual(err, "")
        return code, json.loads(out)

    def where(self, *argv, **kw):
        _, j = self.rows(*argv, **kw)
        return [(r["script"], r["line"], r["function"], r["calls"], r["confidence"]) for r in j["results"]]

    ROLES = [("SfprRoles", 6, "Reset", "SfprRoles.SetReady", "exact"),
             ("SfprStarter", 5, "Go", "SfprRoles.SetReady", "exact"),
             ("SfprUser", 7, "OnQuestInit", "SfprRoles.SetReady", "exact"),
             ("SfprUser", 9, "OnQuestInit", "SetReady", "name only"),
             ("SfprUser", 11, "OnQuestInit", "SfprRoles.SetReady", "exact")]

    def test_name_finds_every_script_and_no_comment_or_string(self):
        got = self.where("setready")
        self.assertEqual(sorted(got), sorted(self.ROLES + [("SfprUser", 8, "OnQuestInit", "SfprOther.SetReady", "exact")]))

    def test_script_name_leaves_out_another_script_s_function(self):
        self.assertEqual(sorted(self.where("SfprRoles.SetReady")), self.ROLES)

    def test_inherited_function_is_searched_on_its_parent_and_says_so(self):
        _, j = self.rows("SfprCrew.SetReady")
        self.assertEqual(j["count"], len(self.ROLES))
        self.assertIn("SfprCrew inherits SetReady from SfprRoles", j["note"])
        self.assertIn("SfprCrew", [r["on_type"] for r in j["results"]])

    def test_zip_gives_the_same_as_the_folder(self):
        self.assertEqual(self.where("SetReady"), self.where("SetReady", sources=self.zip))

    def test_array_function_is_not_the_element_s(self):
        self.assertEqual(self.where("Find"), [("SfprUser", 13, "OnQuestInit", "Array.Find", "exact")])

    def test_parent_from_the_cache_for_a_mod_folder(self):
        """A mod's own folder lacks its parent scripts; build-local's cache fills them in."""
        cache = os.path.join(self.tmp.name, "local.json")
        mod = os.path.join(self.tmp.name, "mod")
        os.makedirs(mod)
        with open(os.path.join(mod, "SfprMod.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprMod extends SfprCrew\nFunction Go()\n  SetReady(None)\nEndFunction\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ref_mod.main(["build-local", "--sources", self.src, "--cache", cache, "--quiet"]), 0)
        code, out, _ = run("SfprRoles.SetReady", "--sources", mod, "--cache", cache)
        self.assertEqual(code, 0)
        self.assertIn("SfprMod.psc:3: Go calls SfprRoles.SetReady on SfprMod\n", out)

    def test_script_in_a_namespace(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "Space.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname Sfpr:Space\nFunction Go() global\n  Sfpr:Space.Go()\nEndFunction\n")
            self.assertEqual(self.where("Sfpr:Space.Go", sources=folder),
                             [("Sfpr:Space", 3, "Go", "Sfpr:Space.Go", "exact")])

    def test_a_struct_member_does_not_change_a_property_s_type(self):
        struct = "Struct SfprPair\n  SfprOther Helper\nEndStruct\n"
        prop = "SfprRoles Property Helper Auto\n"
        go = "Function Go()\n  Helper.SetReady(None)\nEndFunction\n"
        for where, parts in (("after the property", (prop, struct, go)), ("before the property", (struct, go, prop))):
            with self.subTest(where), tempfile.TemporaryDirectory() as folder:
                for name, text in (("SfprRoles.psc", SOURCES["SfprRoles.psc"]), ("SfprOther.psc", SOURCES["SfprOther.psc"]),
                                   ("SfprPairs.psc", "Scriptname SfprPairs extends Quest\n" + "".join(parts))):
                    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                        f.write(text)
                self.assertEqual([r[3] for r in self.where("SetReady", sources=folder) if r[0] == "SfprPairs"],
                                 ["SfprRoles.SetReady"])

    def test_a_struct_without_an_end_is_said(self):
        """callers can miss calls then, so it ends with 2; build-local and html warn and go on."""
        with tempfile.TemporaryDirectory() as folder:
            src = os.path.join(folder, "src")
            os.makedirs(src)
            for name, text in (("SfprGood", "Function Go()\n  Spin()\nEndFunction\n"),
                               ("SfprBad", "Struct SfprPair\n  Int Size\nFunction Go()\n  Spin()\nEndFunction\n")):
                with open(os.path.join(src, name + ".psc"), "w", encoding="utf-8") as f:
                    f.write(f"Scriptname {name}\n{text}")
            want = "SfprBad.psc:2: Struct SfprPair has no EndStruct"
            code, out, err = run("Spin", "--sources", src, "--no-local")
            self.assertEqual(code, 2)
            self.assertIn("SfprGood.psc:3: Go calls Spin", out)
            self.assertIn("Error: " + want, err)
            code, out, _ = run("Spin", "--sources", src, "--no-local", "--json")
            self.assertEqual((code, len(json.loads(out)["errors"])), (2, 1))
            for argv in (("build-local", "--cache", os.path.join(folder, "local.json")),
                         ("html", "--out", os.path.join(folder, "site"))):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                    self.assertEqual(ref_mod.main([*argv, "--sources", src, "--quiet"]), 0)
                self.assertEqual(err.getvalue().count(want), 1, argv)

    def test_quest_says_that_a_script_can_t_be_read(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (("SfprGood", "Quest Property SfprQuest01 Auto\n"),
                               ("SfprOpen", "Struct SfprPair\n  Int Size\n"),
                               ("SfprLine", "Struct\n  Int Size\nEndStruct\n"), ("SfprNote", ";/ notes\n")):
                with open(os.path.join(folder, name + ".psc"), "w", encoding="utf-8") as f:
                    f.write(f"Scriptname {name}\n{text}")
            code, out, err = run("--quest", "SfprQuest01", "--sources", folder, "--no-local")
            self.assertEqual(code, 2)
            self.assertIn("SfprGood.psc:2: declares SfprQuest01", out)
            for want in ("SfprOpen.psc:2: Struct SfprPair has no EndStruct", "SfprLine.psc:2: this Struct line",
                         "SfprNote.psc:2: a block comment"):
                self.assertIn("Error: " + want, err)
            code, out, _ = run("--quest", "SfprQuest01", "--sources", folder, "--no-local", "--json")
            self.assertEqual((code, len(json.loads(out)["errors"])), (2, 3))
            # The use may be in the part that can't be read, so such a script isn't said never to use the quest.
            with open(os.path.join(folder, "SfprGood.psc"), "a", encoding="utf-8") as f:
                f.write("Struct SfprPair\nFunction Go()\n  SfprQuest01.Stop()\nEndFunction\n")
            self.assertNotIn("never uses it", run("--quest", "SfprQuest01", "--sources", folder, "--no-local")[1])

    def test_a_struct_member_is_not_a_use_of_a_quest(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "SfprPairs.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprPairs\nStruct SfprPair\n  Int SfprQuest01\n  Int Size\nEndStruct\n"
                        "Quest Property Other Auto\n")
            code, j = self.rows("--quest", "SfprQuest01", sources=folder)
            self.assertEqual((code, j["results"]), (1, []))
            with open(os.path.join(folder, "SfprPairs.psc"), "a", encoding="utf-8") as f:
                f.write("Quest Property SfprQuest01 Auto\n")
            self.assertEqual([(r["line"], r["use"]) for r in self.rows("--quest", "SfprQuest01", sources=folder)[1]["results"]],
                             [(7, "declaration only")])

    def test_a_use_of_a_struct_member_is_listed(self):  # README, callers: any Something.MyQuest01 is a use
        self.assertEqual(ref_mod.pscread.read_uses(
            "Scriptname SfprUser\nStruct SfprPair\n  Int MQ1\nEndStruct\nFunction Go(SfprPair akPair)\n"
            "  akPair.MQ1 = 3\nEndFunction\n", "MQ1"), [(6, "Go", "")])

    def test_a_struct_is_not_a_function_of_its_name(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (("SfprBase", "Function Data(int a)\nEndFunction\n"),
                               ("SfprChild extends SfprBase", "Struct data\n  Int Size\nEndStruct\nFunction Go()\n"
                                                              "  Data(1)\nEndFunction\n")):
                with open(os.path.join(folder, name.split()[0] + ".psc"), "w", encoding="utf-8") as f:
                    f.write(f"Scriptname {name}\n{text}")
            for query in ("Data", "SfprBase.Data", "SfprChild.Data"):
                self.assertEqual(self.where(query, sources=folder), [("SfprChild", 6, "Go", "SfprBase.Data", "exact")])

    def test_quest_uses(self):
        _, j = self.rows("--quest", "sfprquest01")
        self.assertEqual([(r["script"].rpartition(":")[2], r["line"], r["function"], r["use"], r["calls"])
                          for r in j["results"]],
                         [("SfprHolder", 2, "", "declaration only", ""),
                          ("SfprStarter", 5, "Go", "call", "SetReady"),
                          ("SfprStarter", 6, "Go", "mention", ""),
                          ("SfprStarter", 7, "Go", "call", "Start"),
                          ("QF_SfprQuest01_0100ABCD", 1, "", "fragment script", "")])

    def test_text_output_counts_and_no_source_line_unless_asked(self):
        code, out, _ = run("SetReady", "--sources", self.src, "--no-local")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertIn("SfprUser.psc:9: OnQuestInit calls SetReady [name only]", lines)
        self.assertEqual(len(lines) - 1, 6)
        self.assertIn("found 6 calls to SetReady in 3 scripts, 1 matched by name only.", lines[-1])
        self.assertNotIn("Crew.SetReady(None)", out)
        _, out, _ = run("SetReady", "--sources", self.src, "--no-local", "--show-source")
        self.assertIn("    Crew.SetReady(None) ; SetReady(None)\n", out)
        self.assertIn("    (Other as SfprCrew).SetReady( \\ None)\n", out)

    def test_show_source_does_not_join_a_line_after_a_comment(self):
        """Only a backslash in the code joins the next line, as the reader of the calls sees it."""
        src = os.path.join(self.tmp.name, "comments")
        os.makedirs(src)
        with open(os.path.join(src, "SfprNote.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprNote extends Quest\nFunction SetReady(int a)\nEndFunction\nFunction Go()\n"
                    "  SetReady(1) ; see C:\\Mods\\\n  Stop()\n"
                    "  SetReady( \\\n    2) ; see C:\\Mods\\\n  Stop()\nEndFunction\n")
        _, j = self.rows("SetReady", "--show-source", sources=src)
        self.assertEqual([(r["line"], r["source"]) for r in j["results"]],
                         [(5, "SetReady(1) ; see C:\\Mods\\"), (7, "SetReady( \\ 2) ; see C:\\Mods\\")])

    def test_show_source_stops_at_a_block_comment_after_a_call(self):
        """The rest of the comment isn't part of the call. A comment inside the call's line doesn't cut it short."""
        src = os.path.join(self.tmp.name, "blocks")
        os.makedirs(src)
        with open(os.path.join(src, "SfprBlock.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprBlock extends Quest\nFunction SetReady(int a)\nEndFunction\nFunction Go()\n"
                    "  SetReady(1) ;/ a block comment \\\n  that goes on \\\n  to here /;\n"
                    "  SetReady(2) ;/ and one\n  without them /;\n"
                    "  SetReady( ;/ why\n  so /; 3)\nEndFunction\n")
        _, j = self.rows("SetReady", "--show-source", sources=src)
        self.assertEqual([r["source"] for r in j["results"]],
                         ["SetReady(1) ;/ a block comment \\", "SetReady(2) ;/ and one", "SetReady( ;/ why so /; 3)"])

    def test_quest_call_through_two_casts(self):
        src = os.path.join(self.tmp.name, "casts")
        os.makedirs(src)
        with open(os.path.join(src, "SfprCasts.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprCasts extends Quest\nQuest Property SfprQuest01 Auto\nFunction Go()\n"
                    "  ((SfprQuest01 as Quest) as SfprRoles).SetReady(None)\n"
                    "  (((SfprQuest01 as Form) As Quest) as SfprRoles).Reset()\n"
                    "  (Pick(SfprQuest01 as Form) as Quest).Start()\n"
                    "  Pick((SfprQuest01 as Quest) as Form).GetFormID()\nEndFunction\n"
                    "Form Function Pick(Form akWhat)\n  Return akWhat\nEndFunction\n")
        _, j = self.rows("--quest", "SfprQuest01", sources=src)
        self.assertEqual([(r["line"], r["use"], r["calls"]) for r in j["results"]],
                         [(4, "call", "SetReady"), (5, "call", "Reset"), (6, "mention", ""), (7, "mention", "")])

    def test_nothing_found_exits_1(self):
        code, out, _ = run("SfprRoles.SetRedy", "--sources", self.src, "--no-local")
        self.assertEqual(code, 1)
        self.assertIn("have no function SetRedy. Did you mean: SetReady?", out)
        code, out, _ = run("NoSuchScript.SetReady", "--sources", self.src, "--no-local")
        self.assertEqual(code, 1)
        self.assertIn("no script named NoSuchScript", out)
        code, out, _ = run("--quest", "SfprQuest99", "--sources", self.src, "--no-local")
        self.assertEqual(code, 1)
        self.assertIn("found 0 uses of SfprQuest99.", out)

    def test_parents_that_are_not_known_are_named(self):
        """Without build-local, Actor's parents can't be followed: don't say the function doesn't exist."""
        code, out, _ = run("Actor.MoveTo", "--sources", self.src, "--no-local")
        self.assertEqual(code, 1)
        self.assertNotIn("and its parents have no function", out)
        self.assertIn("Actor has no function MoveTo of its own, and the parents of Actor are not known.", out)
        self.assertIn("ObjectReference", out)
        self.assertIn("build-local", out)

    def test_a_parent_that_was_not_found_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "SfprMine.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprMine extends SfprAbsent\nFunction Go()\n  Spin()\nEndFunction\n")
            code, out, _ = run("SfprMine.Spin", "--sources", folder, "--no-local")
            self.assertEqual(code, 1)
            self.assertNotIn("and its parents have no function", out)
            self.assertIn("SfprMine has no function Spin of its own, and its parent SfprAbsent was not found", out)
            self.assertEqual([(r[1], r[4]) for r in self.where("Spin", sources=folder)], [(3, "name only")])

    def test_call_on_the_result_of_a_call(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "SfprMine.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprMine extends Quest\nQuest Property SfprQuest01 Auto\nFunction Go()\n"
                        "  Owner(SfprQuest01 as Quest).Start()\n  Return (SfprQuest01 as Quest).Stop()\nEndFunction\n")
            self.assertEqual([r[4] for name in ("Start", "Stop") for r in self.where(name, sources=folder)],
                             ["name only", "exact"])
            _, j = self.rows("--quest", "SfprQuest01", sources=folder)
            self.assertEqual([(r["line"], r["use"], r["calls"]) for r in j["results"]],
                             [(4, "mention", ""), (5, "call", "Stop")])

    def test_call_inside_an_index(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "SfprSpots.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprSpots extends Quest\nObjectReference[] Property Spots Auto\nFunction Go()\n"
                        "  Spots[Utility.RandomInt(0, 3)].Disable()\nEndFunction\n")
            self.assertEqual(self.where("Utility.RandomInt", sources=folder),
                             [("SfprSpots", 4, "Go", "Utility.RandomInt", "exact")])
            self.assertEqual([r[1] for r in self.where("Disable", sources=folder)], [4])

    def test_a_function_that_replaces_its_parent_s_says_so(self):
        """Run on a SfprChild object calls SfprChild.Foo, although its call is listed under SfprBase.Foo."""
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "SfprBase.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprBase\nFunction Foo()\nEndFunction\nFunction Run()\n  Foo()\nEndFunction\n")
            with open(os.path.join(folder, "SfprChild.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprChild extends SfprBase\nFunction Foo()\nEndFunction\n")
            code, out, _ = run("SfprChild.Foo", "--sources", folder, "--no-local")
            self.assertEqual(code, 1)
            self.assertIn("SfprChild.Foo replaces SfprBase.Foo", out)
            self.assertIn("Search for SfprBase.Foo", out)
            self.assertNotIn("replaces", run("SfprBase.Foo", "--sources", folder, "--no-local")[1])

    def test_calls_on_an_entry_of_an_array_that_has_no_name(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "SfprSpots.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname SfprSpots extends Quest\nObjectReference[] Property Spots Auto\n"
                        "Int[] Property Order Auto\nFunction Go(Form[] things)\n"
                        "  GetSpots()[0].Disable()\n"                               # 5
                        "  (things as ObjectReference[])[0].Disable()\n"            # 6
                        "  Spots[Order[Order[0]]].Disable()\n"                      # 7
                        "  Spots[Pick()].Disable()\n"                               # 8: once, with its type
                        "  GetSpots()[Pick()].Disable()\n"                          # 9
                        "EndFunction\nObjectReference[] Function GetSpots()\nEndFunction\n"
                        "Int Function Pick()\nEndFunction\n")
            self.assertEqual([(r[1], r[4]) for r in self.where("Disable", sources=folder)],
                             [(5, "name only"), (6, "name only"), (7, "name only"), (8, "exact"), (9, "name only")])
            self.assertEqual([r[1] for r in self.where("Pick", sources=folder)], [8, 9])

    def test_a_script_without_a_parent_has_script_object_s_functions(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (("SfprAlone", "Function Go()\n  StartTimer(1)\n  Self.StartTimer(2)\nEndFunction\n"),
                               ("SfprOwn", "Function StartTimer(float a, int b = 0)\nEndFunction\n")):
                with open(os.path.join(folder, name + ".psc"), "w", encoding="utf-8") as f:
                    f.write(f"Scriptname {name}\n{text}")
            want = [("SfprAlone", 3, "Go", "ScriptObject.StartTimer", "exact"),
                    ("SfprAlone", 4, "Go", "ScriptObject.StartTimer", "exact")]
            for query in ("SfprAlone.StartTimer", "ScriptObject.StartTimer"):
                self.assertEqual(self.where(query, sources=folder), want)
            out = run("SfprAlone.StartTimer", "--sources", folder, "--no-local")[1]
            self.assertIn("SfprAlone inherits StartTimer from ScriptObject", out)
            self.assertIn("calls ScriptObject.StartTimer on SfprAlone", out)
            self.assertNotIn("replaces", out)
            out = run("SfprOwn.StartTimer", "--sources", folder, "--no-local")[1]
            self.assertIn("SfprOwn.StartTimer replaces ScriptObject.StartTimer", out)

    def test_bad_arguments_exit_2(self):
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        bad = os.path.join(self.tmp.name, "bad.zip")
        with open(bad, "w") as f:
            f.write("not a zip")
        for argv, want in (((), "one thing to search for"), (("SetReady", "--quest", "Q"), "one thing to search for"),
                           (("SetReady()",), "without parentheses"), (("--quest", "A.B"), "not a quest EditorID"),
                           (("--quest", ""), "not a quest EditorID"),
                           (("SetReady", "--sources", empty), "no .psc scripts"),
                           (("SetReady", "--sources", bad), "could not read the sources"),
                           (("SetReady", "--sources", empty + "x"), "does not exist")):
            code, _, err = run(*argv, "--no-local")
            self.assertEqual(code, 2, argv)
            self.assertIn(want, err)

    def test_a_zip_that_cannot_be_read_is_an_error_for_every_command(self):
        """A password, damaged data and an unknown way of packing each give another kind of Python error."""
        good, z = io.BytesIO(), os.path.join(self.tmp.name, "locked.zip")
        with zipfile.ZipFile(good, "w", zipfile.ZIP_DEFLATED) as f:
            f.writestr("SfprRoles.psc", SOURCES["SfprRoles.psc"] * 20)
        good = good.getvalue()
        entry = good.index(b"PK\x01\x02")  # the entry in the list at the end; the file's own header is at 0
        data = 30 + len("SfprRoles.psc")
        def changed(*edits):
            raw = bytearray(good)
            for at, value in edits:
                raw[at] = value
            return bytes(raw)
        whole = os.path.join(self.src, "SfprRoles.psc")
        for why, raw in (("encrypted", changed((6, 1), (entry + 8, 1))),
                         ("decompressing", changed(*((data + i, 0xFF) for i in range(9)))),
                         ("compression method", changed((8, 99), (entry + 10, 99)))):
            with open(z, "wb") as f:
                f.write(raw)
            for argv in (("callers", "SetReady", "--sources", z), ("callers", "--quest", "SfprQuest01", "--sources", z),
                         ("build-local", "--sources", z, "--cache", os.path.join(self.tmp.name, "locked.json")),
                         ("html", "--sources", z, "--out", os.path.join(self.tmp.name, "site")),
                         ("compare", whole, "--sources", z), ("compare", z, "--sources", self.src)):
                with self.subTest(why=why, command=argv[0], sources=argv[-1] == z):
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = ref_mod.main([*argv, "--quiet"])
                    self.assertEqual(code, 2)
                    self.assertIn("Error: ", err.getvalue())
                    self.assertIn("locked.zip", err.getvalue())
                    self.assertIn(why, err.getvalue())

    def test_names_from_a_file_cannot_fake_a_line(self):
        z = os.path.join(self.tmp.name, "odd.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("a\n\x1b[31mb.psc", SOURCES["SfprRoles.psc"])
        _, out, _ = run("SetReady", "--sources", z, "--no-local")
        self.assertEqual(len(out.splitlines()), 2)
        self.assertNotIn("\x1b", out)

    def test_an_event_whose_sender_has_a_namespace_is_read(self):
        """Event MyMod:Sender.OnReady(...) listens to another script's event. What is inside it was skipped."""
        src = os.path.join(self.tmp.name, "remote")
        os.makedirs(src)
        with open(os.path.join(src, "SfprListener.psc"), "w", encoding="utf-8") as f:
            f.write("Scriptname SfprListener extends Quest\n"
                    "Event SfprMod:Parts:Sender.OnReady(SfprMod:Parts:Sender akSender, Var[] akArgs)\n"
                    "  SetStage(10)\n  While IsRunning()\n    Utility.Wait(1.0)\n  EndWhile\nEndEvent\n"
                    "Event SfprMod:Sender.OnReady(SfprMod:Sender akSender, Var[] akArgs)\n"
                    "  SetStage(20)\nEndEvent\n")
        rows = [(r["line"], r["function"]) for r in self.rows("SetStage", sources=src)[1]["results"]]
        self.assertEqual(rows, [(3, "SfprMod:Parts:Sender.OnReady"), (9, "SfprMod:Sender.OnReady")])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ref_mod.main(["check", src, "--no-local", "--json", "--quiet"])
        self.assertEqual([(x["line"], x["call"]) for x in json.loads(out.getvalue())["findings"]], [(5, "Utility.Wait")])


if __name__ == "__main__":
    unittest.main()
