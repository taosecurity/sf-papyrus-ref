# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for check when a run holds several copies of a script, on made-up scripts and the compiled fixtures SfprOptions and
SfprOptionsAlias. Run: python -I -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import struct
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
spec = importlib.util.spec_from_file_location("sf_papyrus_ref", os.path.join(ROOT, "sf_papyrus_ref.py"))
ref_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref_mod)

REGISTER = "ScriptObject.RegisterForGameplayOptionChangedEvent"
CALL = "  RegisterForGameplayOptionChangedEvent()\n"
CALLER = "Scriptname SfprCaller extends Quest\nSfprOptions Property Work Auto\nFunction Go()\n  Work.Refresh()\nEndFunction\n"
ALIAS = "Scriptname SfprLoad extends ReferenceAlias\nSfprOptions Property Work Auto\nEvent OnPlayerLoadGame()\n" \
        "  Work.Refresh()\nEndEvent\n"
TYPE = "Scriptname SfprType extends {}\n"
GET = 'Game.GetFormFromFile({}, "{}.esm")'


def fixture(name):
    with open(os.path.join(FIXTURES, name), "rb") as f:
        return f.read()


def options(flag="", body="", more=""):
    """A source of SfprOptions that declares what its .pex fixture has."""
    return (f"Scriptname SfprOptions extends Quest\n{more}Event OnQuestInit()\nEndEvent\n"
            f"Event Actor.OnPlayerLoadGame(Actor akSender)\nEndEvent\nFunction Refresh(){flag}\n{body}EndFunction\n")


def plugin(*records):
    """A plugin's bytes, with these (type, FormID) records."""
    def record(sig, form_id, body):
        return struct.pack("<4sIII8x", sig, len(body), 0, form_id) + body
    body = b"".join(record(*r, b"abc") for r in records)
    return record(b"TES4", 0, struct.pack("<4sH", b"HEDR", 12) + bytes(12)) + struct.pack(
        "<4sI4sI8x", b"GRUP", 24 + len(body), b"MISC", 0) + body


class Copies(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, files):
        """Write these {path: text or bytes} in an empty folder."""
        folder = tempfile.mkdtemp(dir=self.tmp.name)
        for rel, content in files.items():
            path = os.path.join(folder, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode())
        return folder

    def check(self, files, *more, paths=("",), cache=None):
        """([(file, line, call, confidence)], the scripts whose copies differ, the whole answer) for these files."""
        folder, out = self.write(files), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["check", *(os.path.join(folder, p) for p in paths), "--json", "--quiet", *more,
                          *(["--cache", cache] if cache else ["--no-local"])])
        doc = json.loads(out.getvalue())
        self.assertEqual(doc["errors"], [])
        return ([(os.path.relpath(x["file"], folder).replace("\\", "/"), x["line"], x["call"], x["confidence"])
                 for x in doc["findings"]], [x["script"] for x in doc["copies_that_differ"]], doc)

    def build_local(self, files):
        cache = os.path.join(self.tmp.name, "local.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["build-local", "--sources", self.write(files), "--cache", cache])
        return cache

    def calls(self, files, **more):
        """The same without the option rule's warnings, which have tests of their own."""
        return self.check(files, "--allow", REGISTER, **more)[:2]

    def test_a_usual_mod_keeps_its_findings(self):
        """The .psc gives the .pex beside it its flags, in every usual layout."""
        files = {"SfprOptions": options(" DebugOnly", CALL), "SfprOptionsAlias": fixture("SfprOptionsAlias.psc")}
        for scripts, sources in (("", ""), ("Scripts/", "Scripts/Source/"), ("Scripts/", "Scripts/Source/User/"),
                                 ("Scripts/My/", "Scripts/Source/User/My/"), ("Scripts/My/", "source/Scripts/My/")):
            with self.subTest(sources):
                found, differ, _ = self.check({**{f"{sources}{n}.psc": text for n, text in files.items()},
                                               **{f"{scripts}{n}.pex": fixture(n + ".pex") for n in files}})
                alias, pex = "SfprOptionsAlias", f"{scripts}SfprOptions.pex"
                self.assertEqual(sorted(found), sorted([
                    (f"{scripts}{alias}.pex", 13, "sfproptions.Refresh", "exact"),  # as the .pex spells it
                    (f"{sources}{alias}.psc", 13, "SfprOptions.Refresh", "exact"),
                    (f"{sources}SfprOptions.psc", 7, REGISTER, "exact"),  # from the alias script
                    (pex, 14, REGISTER, "exact"), (pex, 14, REGISTER, "exact")]))  # and from its own event
                self.assertEqual(differ, [])

    def test_copies_that_differ_in_a_flag(self):
        """One copy of Refresh is DebugOnly and the other isn't, so nothing is said of the call."""
        flagged, clean, pex = options(" DebugOnly"), options(), fixture("SfprOptions.pex")
        for name, files in {
                "Base and User": {"Scripts/Source/Base/SfprOptions.psc": flagged, "Scripts/Source/User/SfprOptions.psc": clean,
                                  "Scripts/SfprOptions.pex": pex, "Scripts/SfprCaller.psc": CALLER},
                "Base alone": {"Scripts/Source/Base/SfprOptions.psc": flagged, "Scripts/SfprOptions.pex": pex,
                               "Scripts/SfprCaller.psc": CALLER},
                "a backup below the sources": {"Scripts/SfprOptions.pex": pex, "Scripts/Source/User/SfprCaller.psc": CALLER,
                                               "Scripts/Source/User/Old/SfprOptions.psc": flagged},
                "two versions and a third caller": {"1.0/SfprOptions.psc": flagged, "1.1/SfprOptions.psc": clean,
                                                    "Patch/SfprCaller.psc": CALLER},
                "the first version as source": {"1.0/SfprOptions.psc": flagged, "1.1/SfprOptions.pex": pex,
                                                "1.1/SfprOptionsAlias.pex": fixture("SfprOptionsAlias.pex")},
                "the first version compiled": {"1.0/SfprOptions.pex": pex, "1.1/SfprOptions.psc": flagged,
                                               "1.0/SfprCaller.psc": CALLER}}.items():
            with self.subTest(name):
                self.assertEqual(self.calls(files), ([], ["SfprOptions"]))

    def test_copies_that_say_the_same(self):
        flagged = options(" DebugOnly")
        for more in ({"old/SfprOptions.psc": flagged.replace("()", "( )").upper()},
                     {"new/Source/SfprOptions.psc": flagged, "new/SfprOptions.pex": fixture("SfprOptions.pex")}):
            self.assertEqual(self.calls({"new/SfprOptions.psc": flagged, "new/SfprCaller.psc": CALLER, **more}),
                             ([("new/SfprCaller.psc", 4, "SfprOptions.Refresh", "exact")], []))

    def test_every_fixture_agrees_with_its_source(self):
        """SfprFixture has a full property, whose Set is no function in the .pex; SfprOwnUtil names no parent."""
        files = {n: fixture(n) for n in os.listdir(FIXTURES)}
        self.assertEqual(self.check(files)[1], [])

    def test_a_source_that_declares_something_else_than_its_pex(self):
        """Another function or another parent: the .pex was compiled from another source."""
        flagged = options(" DebugOnly")
        for psc in (flagged + "Function More()\nEndFunction\n", flagged.replace("extends Quest", "extends Form")):
            self.assertEqual(self.calls({"SfprOptions.psc": psc, "SfprOptions.pex": fixture("SfprOptions.pex"),
                                         "SfprCaller.psc": CALLER}), ([], ["SfprOptions"]))

    def test_a_compiled_script_without_its_source(self):
        """A .pex holds no flags: it gets those that build-local read."""
        cache = self.build_local({"SfprOptions.psc": options(" DebugOnly")})
        self.assertEqual(self.calls({"SfprOptions.pex": fixture("SfprOptions.pex"), "SfprCaller.psc": CALLER}, cache=cache),
                         ([("SfprCaller.psc", 4, "SfprOptions.Refresh", "exact")], []))

    def test_a_file_named_in_two_ways_is_one_file(self):
        files = {"1.0/SfprOptions.psc": options(" DebugOnly"), "1.1/SfprOptions.psc": options(), "1.1/SfprCaller.psc": CALLER}
        odd = os.path.normcase(os.path.join("1.0", "..", "1.1", "SfprCaller.psc"))  # small letters on Windows
        self.assertEqual(self.calls(files, paths=(odd, "1.0", "1.1")), ([], ["SfprOptions"]))
        found, differ, doc = self.check(files, paths=("1.0", os.path.join("1.1", "..", "1.0"), odd, "1.1/SfprCaller.psc"))
        self.assertEqual((len(found), differ, doc["files"]), (1, [], 2))

    def test_a_call_on_its_own_script_means_its_own_file(self):
        """SfprChild extends one of the two, and which one isn't known."""
        own = "Scriptname SfprOwn extends Quest\nSfprChild Property Child Auto\nFunction Go()\n  (Self as SfprOwn).Tell()\n" \
              "  Child.Tell()\nEndFunction\nFunction Tell(){}\nEndFunction\n"
        files = {"1.0/SfprOwn.psc": own.format(" DebugOnly"), "1.1/SfprOwn.psc": own.format(""),
                 "1.1/SfprChild.psc": "Scriptname SfprChild extends SfprOwn\n"}
        self.assertEqual(self.calls(files), ([("1.0/SfprOwn.psc", 4, "SfprOwn.Tell", "exact")], ["SfprOwn"]))

    def test_a_compiled_call_on_its_own_type(self):
        """The same in a .pex, and with --library, which has the parent of SfprOwn and no Tell."""
        new = fixture("SfprOwn.psc").decode()
        files = {"1.0/SfprOwn.psc": new.replace("Tell()\nEnd", "Tell() DebugOnly\nEnd"), "1.1/SfprOwn.psc": new,
                 "1.0/SfprOwn.pex": fixture("SfprOwn.pex"), "1.1/SfprOwn.pex": fixture("SfprOwn.pex")}
        want = [("1.0/SfprOwn.pex", 5, "SfprOwn.Tell", "exact"), ("1.0/SfprOwn.psc", 5, "SfprOwn.Tell", "exact")]
        for more in (), ("--library", self.write({"SfprOptions.psc": "Scriptname SfprOptions\n"})):
            self.assertEqual(self.check(files, *more)[:2], (want, ["SfprOwn"]))

    def test_a_game_script_keeps_the_games_flags(self):
        user = "Scriptname SfprUser\nFunction Go()\n  Debug.Notification(\"\")\nEndFunction\n"
        self.assertEqual(self.calls({"a/Debug.psc": "Scriptname Debug\n", "b/Debug.psc": "Scriptname Debug extends Form\n",
                                     "SfprUser.psc": user}),
                         ([("SfprUser.psc", 3, "Debug.Notification", "exact")], ["Debug"]))
        cache = self.build_local({"Keyword.psc": "Scriptname Keyword extends Form\nFunction Peek() native DebugOnly\n"})
        self.assertEqual(self.calls({"a/Keyword.psc": "Scriptname Keyword extends Form\n",
                                     "b/Keyword.psc": "Scriptname Keyword extends ScriptObject\n",
                                     "SfprUser.psc": "Scriptname SfprUser extends Keyword\nFunction Go()\n  Peek()\n"
                                                     "EndFunction\n"}, cache=cache),
                         ([("SfprUser.psc", 3, "Keyword.Peek", "exact")], ["Keyword"]))

    def test_option_changes(self):
        """Refresh registers in one copy only, so a call from another script isn't followed there."""
        dirty, clean = options("", CALL), options()
        pex, alias = fixture("SfprOptions.pex"), fixture("SfprOptionsAlias.pex")
        own = [REGISTER]  # the .pex calls its own Refresh at every load
        for name, files, want in (
                ("two versions and a third caller",
                 {"1.0/SfprOptions.psc": dirty, "1.1/SfprOptions.psc": clean, "Patch/SfprLoad.psc": ALIAS}, []),
                ("one version's own caller",
                 {"1.0/SfprOptions.psc": dirty, "1.1/SfprOptions.psc": clean, "1.1/SfprLoad.psc": ALIAS}, []),
                ("the first version as source",
                 {"1.0/SfprOptions.psc": clean, "1.1/SfprOptions.pex": pex, "1.0/SfprOptionsAlias.pex": alias}, own),
                ("the first version compiled",
                 {"1.0/SfprOptions.pex": pex, "1.1/SfprOptions.psc": clean, "1.1/SfprOptionsAlias.pex": alias}, own)):
            with self.subTest(name):
                found, differ, _ = self.check(files)
                self.assertEqual(([x[2] for x in found], differ), (want, ["SfprOptions"]))

    def test_option_changes_in_copies_that_differ_elsewhere(self):
        """Only what leads to the registration counts. Copies that say the same give one warning."""
        more = "Function Other()\n  {}()\nEndFunction\n"
        one, two = options("", CALL, more.format("Stop")), options("", CALL, more.format("Start"))
        self.assertEqual(self.check({"1.0/SfprOptions.psc": one, "1.1/SfprOptions.psc": two, "1.0/SfprLoad.psc": ALIAS,
                                     "1.1/SfprLoad.psc": ALIAS})[:2], ([("1.0/SfprOptions.psc", 10, REGISTER, "exact")], []))
        self.assertEqual(self.check({"1.0/SfprOptions.psc": one, "1.1/SfprOptions.psc": options("", "", more.format("Stop")),
                                     "Patch/SfprLoad.psc": ALIAS.replace("Refresh", "Other")})[:2], ([], []))

    def test_option_changes_in_two_places_that_say_the_same(self):
        """Each kind's calls go to the file of their own kind, also when the other stands in another place."""
        files = {f"{k}/{n}.{k}": fixture(f"{n}.{k}") for k in ("pex", "psc") for n in ("SfprOptions", "SfprOptionsAlias")}
        files["psc/SfprOptions.psc"] = files["psc/SfprOptions.psc"].replace(b"Event OnQuest", b"Import Debug\nEvent OnQuest")
        found, differ, _ = self.check(files)
        self.assertEqual((sorted({x[:2] for x in found}), len(found), differ),
                         ([("pex/SfprOptions.pex", 14), ("psc/SfprOptions.psc", 15)], 4, []))

    def test_option_changes_in_copies_with_other_flags(self):
        """The way is the same in both."""
        found, differ, _ = self.check({"1.0/SfprOptions.psc": options("", CALL), "SfprLoad.psc": ALIAS,
                                       "1.1/SfprOptions.psc": options(" DebugOnly", CALL)})
        self.assertEqual((found, differ), ([("1.0/SfprOptions.psc", 7, REGISTER, "exact")], ["SfprOptions"]))

    def test_option_changes_by_way_of_another_script(self):
        """In the two copies, Refresh calls Again on another object, or is another parent's."""
        again = "Scriptname {} extends Quest\nFunction Again()\n{}EndFunction\n"
        others = {"SfprA.psc": again.format("SfprA", CALL), "SfprB.psc": again.format("SfprB", ""), "SfprLoad.psc": ALIAS}
        for one in (options("", "  Work.Again()\n", "SfprA Property Work Auto\n"), "Scriptname SfprOptions extends SfprA\n"):
            files = {**others, "1.0/SfprOptions.psc": one, "1.1/SfprOptions.psc": one.replace("SfprA", "SfprB")}
            if "Refresh" not in one:
                files["SfprLoad.psc"] = ALIAS.replace("Refresh", "Again")
            self.assertEqual(self.check(files)[:2], ([], ["SfprOptions"]))

    def test_option_changes_stop_at_copies_that_differ(self):
        """Both copies replace the parent's Refresh, which registers, so the call can't reach that one."""
        parent = f"Scriptname SfprParent extends Quest\nFunction Refresh()\n{CALL}EndFunction\n"
        one, two = (options("", body).replace("extends Quest", "extends SfprParent") for body in (CALL, ""))
        self.assertEqual(self.check({"SfprParent.psc": parent, "1.0/SfprOptions.psc": one, "1.1/SfprOptions.psc": two,
                                     "SfprLoad.psc": ALIAS})[:2], ([], ["SfprOptions"]))

    def test_files_without_a_name(self):
        """They go by their file's name."""
        bare = "Function Refresh()\n{}EndFunction\nFunction Go(SfprOptions akWork)\n  akWork.Refresh()\nEndFunction\n"
        files = {"1.0/SfprOptions.psc": bare.format(CALL), "1.1/SfprOptions.psc": bare.format(""), "SfprLoad.psc": ALIAS}
        self.assertEqual(self.check(files)[:2], ([], []))
        self.assertEqual(self.check({**files, "1.2/SfprOptions.psc": options(" DebugOnly"),
                                     "1.3/SfprOptions.psc": options()})[:2], ([], ["SfprOptions"]))

    def test_library(self):
        """SfprType extends the library's script in one version, and has the function itself in the other."""
        library = self.write({"SfprLib.psc": "Scriptname SfprLib\nFunction Spin()\nEndFunction\n"})
        own = "  (Self as SfprType).Gone()\nEndFunction\n"
        old = TYPE.format("SfprLib") + "Function Go()\n" + own
        new = TYPE.format("SfprLib") + "Function Gone()\n" + own
        user = "Scriptname SfprUser\nSfprType Property Thing Auto\nFunction Go()\n  Thing.Gone()\nEndFunction\n"
        found, differ, doc = self.check({"1.0/SfprType.psc": old, "1.1/SfprType.psc": new, "1.1/SfprUser.psc": user,
                                         "Patch/SfprUser.psc": user}, "--library", library)
        self.assertEqual((found, differ), ([("1.0/SfprType.psc", 3, "SfprLib.Gone", "exact")], ["SfprType"]))
        self.assertEqual({x["reason"] for x in doc["not_typed"]}, {"the script SfprType has copies in this run that differ"})

    def test_library_has_the_script_too(self):
        """Then the library's copy counts, also for calls on its own type."""
        library = self.write({"SfprType.psc": TYPE.format("Quest") + "Function Gone(Int aiNow)\nEndFunction\n"})
        call = "Function Go()\n  (Self as SfprType).Gone()\nEndFunction\nFunction Gone()\nEndFunction\n"
        found = self.check({"1.0/SfprType.psc": TYPE.format("Quest") + call, "1.1/SfprType.psc": TYPE.format("Form") + call},
                           "--library", library)[0]
        self.assertEqual(found, [(f"1.{n}/SfprType.psc", 3, "SfprType.Gone", "exact") for n in (0, 1)])

    def forms(self, files):
        data = self.write({"SfprA.esm": plugin((b"QUST", 0x801)), "SfprB.esm": plugin((b"QUST", 0x802))})
        return self.check(files, "--forms", "--data", data)

    def test_forms_cast(self):
        """A Quest record is right for one version of SfprType only."""
        user = f"Scriptname SfprUser extends Quest\nFunction Go()\n  {GET.format('0x801', 'SfprA')} as SfprType\n" \
               "  CastAs(\"SfprType\")\nEndFunction\n"
        found, differ, doc = self.forms({"1.0/SfprType.psc": TYPE.format("ObjectReference"), "1.1/SfprUser.psc": user,
                                         "1.1/SfprType.psc": TYPE.format("Quest"), "Patch/SfprUser.psc": user})
        self.assertEqual((found, differ), ([], ["SfprType"]))
        self.assertEqual({x["reason"] for x in doc["forms_not_checked"]}, {
            "its ID holds record type QUST, and which record types SfprType can be is not known, because SfprType has copies "
            "in this run that differ"})
        self.assertEqual([x["found"] for x in doc["cast_as"]], [True, True])

    def test_forms_calls(self):
        """In each version, Fetch looks in another plugin, has another default, casts to another type, tests something first
        or returns what it kept, so a call of it isn't followed."""
        base = "Scriptname SfprFetch extends Quest\nForm Function Fetch(Int aiID = {})\n  Return " + GET.format(
            "aiID", "{}") + "\nEndFunction\n"
        child = "Scriptname SfprChild extends SfprFetch\nFunction Go()\n  Fetch({})\nEndFunction\n"
        old = base.format("0x801", "SfprA")
        for new, arg in ((base.format("0x801", "SfprB"), "0x802"), (base.format("0x802", "SfprA"), ""),
                         (old.replace("\nEnd", " as ObjectReference\nEnd"), "0x801"),
                         (old.replace("  Return", "  If aiID\n  EndIf\n  Return"), "0x802"),
                         (old.replace("  Return", "  Form kept =").replace("\nEnd", "\n  Return kept\nEnd"),
                          "0x801) as ObjectReference  ;")):
            files = {"1.0/SfprFetch.psc": old, "1.1/SfprFetch.psc": new, "1.1/SfprChild.psc": child.format(arg)}
            self.assertEqual(self.forms(files)[:2], ([], ["SfprFetch"]))
        files = {"1.0/SfprFetch.psc": old, "1.1/SfprFetch.psc": old, "1.1/SfprChild.psc": child.format("0x802")}
        self.assertEqual(self.forms(files)[:2],
                         ([("1.1/SfprChild.psc", 3, 'Game.GetFormFromFile(0x000802, "SfprA.esm")', "exact")], []))

    def test_the_note(self):
        """One note for all such scripts, with five names and a count."""
        folder = self.write({f"{v}/Sfpr{n}.psc": f"Scriptname Sfpr{n} extends {v}\n" for v in ("Form", "Quest") for n in range(6)})
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["check", folder, "--quiet", "--no-local"])
        self.assertEqual(out.getvalue().splitlines()[0],
                         "note: the run holds copies that differ of 6 scripts: Sfpr0, Sfpr1, Sfpr2, Sfpr3, Sfpr4 and 1 more. "
                         "Calls on them were matched by name only or left out. Check one version of your mod at a time, with "
                         "each .pex compiled from its .psc.")


if __name__ == "__main__":
    unittest.main()
