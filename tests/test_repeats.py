# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for the repeat-registration rule of check, on made-up scripts. Run: python -I -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
spec = importlib.util.spec_from_file_location("sf_papyrus_ref", os.path.join(ROOT, "sf_papyrus_ref.py"))
ref_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref_mod)

CALL = "  RegisterForGameplayOptionChangedEvent()\n"
LOAD = "Event OnPlayerLoadGame()\n"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ref_mod.main(["check", *argv, "--quiet", "--no-local", "--json"])
    return code, json.loads(out.getvalue())


class Repeats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def found(self, files, *options):
        """[(file, line, the way there, confidence)] for made-up scripts: {file name: text after its Scriptname}."""
        for rel, text in files.items():
            path = os.path.join(self.tmp.name, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"Scriptname {os.path.basename(rel)[:-4]} {text}")
        code, j = run(self.tmp.name, *options)
        self.assertEqual((code, j["errors"]), (0, []))
        return [(os.path.relpath(x["file"], self.tmp.name).replace("\\", "/"), x["line"],
                 x["message"].partition(": ")[2].partition(". The save")[0], x["confidence"])
                for x in j["findings"] if x["rule"] == "repeat-registration"]

    def test_source_and_compiled_script_give_the_same_answer(self):
        """SfprOptions registers once in OnQuestInit, which is right, and again in Refresh, which two events reach.
        SfprOptionsAlias has a Start of its own, and calls Quest.Start."""
        ways = [(14, "load of a save", "SfprOptions.Actor.OnPlayerLoadGame > SfprOptions.Refresh"),
                (14, "change of location", "SfprOptionsAlias.OnLocationChange > SfprOptionsAlias.Tell > SfprOptions.Refresh")]
        for kind in (".psc", ".pex"):
            code, j = run(*(os.path.join(FIXTURES, n + kind) for n in ("SfprOptions", "SfprOptionsAlias")))
            self.assertEqual(code, 0)
            self.assertEqual([(x["line"], x["message"]) for x in j["findings"]], [
                (line, f"ScriptObject.RegisterForGameplayOptionChangedEvent is called again at every {when}: {way}. The "
                       "save keeps every registration, so one option change then runs OnGameplayOptionChanged many times. "
                       "Call it in an event that runs once, such as OnQuestInit in a quest script or OnAliasInit in an "
                       "alias script") for line, when, way in ways])
            self.assertEqual({(x["severity"], x["confidence"]) for x in j["findings"]}, {("warning", "exact")})

    def test_an_old_compiled_script_beside_a_right_source_is_found(self):
        with open(os.path.join(FIXTURES, "SfprOptions.pex"), "rb") as f, \
                open(os.path.join(self.tmp.name, "SfprOptions.pex"), "wb") as out:
            out.write(f.read())
        right = {"SfprOptions.psc": f"extends Quest\nEvent OnQuestInit()\n{CALL}EndEvent\n"}
        self.assertEqual([x[0] for x in self.found(right)], ["SfprOptions.pex"])

    def test_the_games_own_scripts_in_the_same_run(self):
        """The call then leads to the function that ScriptObject declares. A script that replaces it is followed."""
        game = {"ScriptObject.psc": "Native Hidden\nFunction RegisterForGameplayOptionChangedEvent() native\n",
                "Form.psc": "extends ScriptObject Native Hidden\n", "Quest.psc": "extends Form Native Hidden\n"}
        once = "extends Quest\nFunction RegisterForGameplayOptionChangedEvent()\n"
        self.assertEqual(self.found({
            **game, "A.psc": f"extends Quest\n{LOAD}{CALL}EndEvent\n", "B.psc": f"{once}EndFunction\n{LOAD}{CALL}EndEvent\n",
            "C.psc": f"{once}  Parent.RegisterForGameplayOptionChangedEvent()\nEndFunction\n{LOAD}{CALL}EndEvent\n"}),
            [("A.psc", 3, "A.OnPlayerLoadGame", "exact"),
             ("C.psc", 3, "C.OnPlayerLoadGame > C.RegisterForGameplayOptionChangedEvent", "exact")])
        shutil.copy(os.path.join(FIXTURES, "SfprOptions.pex"), self.tmp.name)
        self.assertEqual([x[0] for x in self.found({})], ["A.psc", "C.psc", "SfprOptions.pex"])

    def test_once_at_the_start_is_right(self):
        self.assertEqual(self.found({"A.psc": f"extends Quest\nEvent OnQuestInit()\n{CALL}EndEvent\n"
                                              "Event Actor.OnPlayerLoadGame(Actor akSender)\n"
                                              f"  ;{CALL}  UnregisterForGameplayOptionChangedEvent()\nEndEvent\n"}), [])

    def test_only_the_event_itself_counts(self):
        for name in ("HandleOnPlayerLoadGame", "Handle_OnPlayerLoadGame"):
            self.assertEqual(self.found({"A.psc": f"extends Quest\nFunction {name}()\n{CALL}EndFunction\n"}), [])

    def test_a_call_goes_to_the_script_of_its_type(self):
        """Other has a Setup too, and nothing that comes again calls it."""
        self.assertEqual(self.found({
            "Alias.psc": f"extends ReferenceAlias\nMine Property Work Auto\n{LOAD}  Work.Setup()\nEndEvent\n",
            "Mine.psc": "extends Quest\nFunction Setup()\nEndFunction\n",
            "Other.psc": f"extends Quest\nFunction Setup()\n{CALL}EndFunction\n"}), [])

    def test_a_call_on_an_array_is_the_arrays_own(self):
        """Clear empties the array, and Work's own Clear runs only for one of its entries."""
        alias = f"extends ReferenceAlias\nWork[] Property Items Auto\n{LOAD}  {{}}.Clear()\nEndEvent\n"
        work = f"extends Quest\nFunction Clear() DebugOnly\n{CALL}EndFunction\n"
        for on in ("Items", "(Items as Work[])"):
            self.assertEqual(self.found({"Alias.psc": alias.format(on), "Work.psc": work}), [])
            self.assertEqual(run(self.tmp.name)[1]["findings"], [])
        self.assertEqual(self.found({"Alias.psc": alias.format("Items[0]"), "Work.psc": work}),
                         [("Work.psc", 3, "Alias.OnPlayerLoadGame > Work.Clear", "exact")])

    def test_a_call_on_an_unknown_type_is_followed_by_name(self):
        alias = f"extends ReferenceAlias\n{LOAD}  Q().Setup()\nEndEvent\nMine Function Q()\n  Return None\nEndFunction\n"
        mine = f"extends Quest\nFunction Setup()\n{CALL}EndFunction\n"
        self.assertEqual(self.found({"Alias.psc": alias, "Mine.psc": mine}),
                         [("Mine.psc", 3, "Alias.OnPlayerLoadGame > Mine.Setup", "name only")])

    def test_a_way_of_known_types_wins_over_a_shorter_one_by_name(self):
        alias = (f"extends ReferenceAlias\nMine Property Work Auto\n{LOAD}  Q().Setup()\n  Mid()\nEndEvent\n"
                 "Function Mid()\n  Work.Setup()\nEndFunction\nMine Function Q()\n  Return None\nEndFunction\n")
        self.assertEqual(self.found({"Alias.psc": alias, "Mine.psc": f"extends Quest\nFunction Setup()\n{CALL}EndFunction\n"}),
                         [("Mine.psc", 3, "Alias.OnPlayerLoadGame > Alias.Mid > Mine.Setup", "exact")])

    def test_parents_and_children(self):
        """The event is the parent's. One child registers in its own Setup; the other calls its parent's."""
        self.assertEqual(self.found({
            "Base.psc": f"extends Quest\n{LOAD}  Setup()\nEndEvent\nFunction Setup()\nEndFunction\n"
                        f"Function Again()\n{CALL}EndFunction\n",
            "ChildA.psc": f"extends Base\nFunction Setup()\n{CALL}EndFunction\n",
            "ChildB.psc": "extends Base\nFunction Setup()\n  Parent.Setup()\n  Parent.Again()\nEndFunction\n"}),
            [("ChildA.psc", 3, "Base.OnPlayerLoadGame > ChildA.Setup", "exact"),
             ("Base.psc", 8, "Base.OnPlayerLoadGame > ChildB.Setup > Base.Again", "exact")])

    def test_global_functions_and_imports(self):
        tools = f"Hidden\nFunction Begin(Mine akWork) Global\n  akWork.Setup()\nEndFunction\n"
        mine = f"extends Quest\nFunction Setup()\n{CALL}EndFunction\n"
        for call, line in (("Tools.Begin(None)", ""), ("Begin(None)", "Import Tools\n")):
            self.assertEqual(self.found({"Tools.psc": tools, "Mine.psc": mine, "Alias.psc":
                                         f"extends ReferenceAlias\n{line}{LOAD}  {call}\nEndEvent\n"}),
                             [("Mine.psc", 3, "Alias.OnPlayerLoadGame > Tools.Begin > Mine.Setup", "exact")])

    def test_functions_that_call_each_other_end(self):
        self.assertEqual(self.found({"A.psc": f"extends Quest\n{LOAD}  One()\nEndEvent\nFunction One()\n  Two()\nEndFunction\n"
                                              f"Function Two()\n  One()\n{CALL}EndFunction\n"}),
                         [("A.psc", 10, "A.OnPlayerLoadGame > A.One > A.Two", "exact")])

    def test_two_versions_of_a_mod_in_one_folder(self):
        """A call goes to the script in the nearest folder, so the right version stays clean."""
        alias = f"extends ReferenceAlias\nMine Property Work Auto\n{LOAD}  Work.Setup()\nEndEvent\n"
        self.assertEqual(self.found({
            "new/Alias.psc": alias, "new/Mine.psc": "extends Quest\nFunction Setup()\nEndFunction\n",
            "old/Alias.psc": alias, "old/Mine.psc": f"extends Quest\nFunction Setup()\n{CALL}EndFunction\n"}),
            [("old/Mine.psc", 3, "Alias.OnPlayerLoadGame > Mine.Setup", "exact")])

    def test_a_call_on_its_own_type_stays_in_its_file(self):
        self.assertEqual(self.found({
            "new/Mine.psc": "extends Quest\nFunction Setup()\nEndFunction\n",
            "old/Mine.psc": f"extends Quest\n{LOAD}  (Self as Mine).Setup()\nEndEvent\nFunction Setup()\n{CALL}EndFunction\n"}),
            [("old/Mine.psc", 6, "Mine.OnPlayerLoadGame > Mine.Setup", "exact")])

    def test_allow(self):
        self.assertEqual(self.found({"A.psc": f"extends Quest\n{LOAD}{CALL}EndEvent\n"}, "--allow",
                                    "ScriptObject.RegisterForGameplayOptionChangedEvent"), [])


    def test_the_readme_example(self):
        """README.md shows what the tool prints for the fixture that the release zip holds."""
        path = os.path.join("tests", "fixtures", "SfprOptions.psc")
        ran = subprocess.run([sys.executable, "-I", "sf_papyrus_ref.py", "check", path, "--no-local"], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8")
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            shown = f.read().split("> sf-papyrus-ref check tests\\fixtures\\SfprOptions.psc\n")[1].split("```")[0]
        printed = ran.stdout.split("Tip: ")[0].replace(path, "tests\\fixtures\\SfprOptions.psc")
        self.assertEqual(ran.stderr + printed, shown)


if __name__ == "__main__":
    unittest.main()
