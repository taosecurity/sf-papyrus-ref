# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for sf-papyrus-ref. Run: python -I -m unittest discover -s tests (from the repo folder)."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ref_mod = load("sf_papyrus_ref", os.path.join(ROOT, "sf_papyrus_ref.py"))
build_mod = load("build_names", os.path.join(ROOT, "tools", "build_names.py"))

# A made-up list in the shipped format, so the command tests do not depend on the real data.
FIXTURE = {
    "format": 1, "source": "test", "wiki_revision": 1, "built": "2026-01-01",
    "counts": {"scripts": 3},
    "scripts": ["Alpha", "Beta", "Empty"],
    "entries": [
        {"script": "Alpha", "name": "DoThing", "kind": "function", "flags": ["latent"], "wiki": "w1"},
        {"script": "Alpha", "name": "OnThing", "kind": "event", "flags": [], "wiki": "w2"},
        {"script": "Beta", "name": "DoThing", "kind": "function", "flags": ["nondelayed"], "wiki": "w3"},
        {"script": "Beta", "name": "Shout", "kind": "function", "flags": ["debugonly", "betaonly"], "wiki": "w4"},
    ],
}


def run(*argv, data):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ref_mod.main([*argv, "--data", data, "--quiet", "--no-local"])
    return code, out.getvalue(), err.getvalue()


def run_real(*argv):
    """With the shipped name list (needed for the fixture checks)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ref_mod.main([*argv, "--quiet"])
    return code, out.getvalue(), err.getvalue()


FIX = os.path.join(ROOT, "tests", "fixtures")

# A made-up Creation Kit source tree: a parent with a Latent function and a DebugOnly one, and a child.
FAKE_SOURCES = {
    "Parent.psc": "Scriptname Parent Native Hidden\nFunction Slow() native\n"
                  "Function Peek() native DebugOnly\nint Function Count(string asText = \"a, b\") native global\n",
    "Child.psc": "Scriptname Child extends Parent Native Hidden\nEvent OnPing(Child akSender)\nEndEvent\n",
    "Fragments/Frag.psc": "Scriptname Frag extends Parent\n",
}


class Check(unittest.TestCase):
    def findings(self, path, *extra):
        code, out, err = run_real("check", path, "--json", "--no-local", *extra)
        return code, json.loads(out)["findings"]

    def test_pex_and_psc_agree(self):
        _, a = self.findings(os.path.join(FIX, "SfprFixture.pex"))
        _, b = self.findings(os.path.join(FIX, "SfprFixture.psc"))
        key = lambda x: (x["line"], x["call"], x["rule"])  # noqa: E731
        self.assertEqual(sorted(map(key, a)), sorted(map(key, b)))
        self.assertEqual(sorted(map(key, b)), [(7, "Debug.Trace", "debugonly"), (8, "Debug.Notification", "debugonly"),
                                               (11, "Utility.Wait", "latent-loop"), (15, "Game.Warning", "betaonly"),
                                               (31, "Debug.MessageBox", "debugonly")])  # 31: a property's Set

    def test_a_test_of_an_arrays_type(self):
        """A .pex stores the type in `akThings is Form[]` as a kind of value that only such a test has."""
        for kind in (".psc", ".pex"):
            _, found = self.findings(os.path.join(FIX, "SfprArrayType" + kind))
            self.assertEqual([(x["line"], x["call"]) for x in found], [(n, "Debug.Trace") for n in (9, 11, 13, 18)])

    def test_severity_and_exit_codes(self):
        code, f = self.findings(os.path.join(FIX, "SfprFixture.psc"))
        self.assertEqual(code, 1)
        self.assertEqual({x["call"]: x["severity"] for x in f}["Game.Warning"], "error")
        code, f = self.findings(os.path.join(FIX, "SfprFixture.psc"), "--creations")
        sev = {x["call"]: x["severity"] for x in f}
        # T4: consoles only ignore these, so they stay warnings under --creations (as in sf-mod-check)
        self.assertEqual((sev["Debug.Trace"], sev["Debug.Notification"], sev["Debug.MessageBox"]),
                         ("warning", "warning", "warning"))
        self.assertEqual(sev["Game.Warning"], "error")

    def test_creations_other_debugonly_call_is_an_error(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "Quitter.psc")
            with open(p, "w", encoding="utf-8") as f:
                f.write("Scriptname Quitter extends Quest\nEvent OnQuestInit()\n\tDebug.Trace(\"x\")\n"
                        "\tDebug.QuitGame()\nEndEvent\n")
            code, f = self.findings(p, "--creations")
            self.assertEqual({x["call"]: x["severity"] for x in f},
                             {"Debug.Trace": "warning", "Debug.QuitGame": "error"})
            self.assertEqual(code, 1)

    def test_creations_logging_calls_are_warnings(self):
        calls = ("OpenUserLog(\"x\")", "TraceUser(\"x\", \"y\")", "TraceStack(\"z\")", "CloseUserLog(\"x\")")
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "Logger.psc")
            with open(p, "w", encoding="utf-8") as f:
                f.write("Scriptname Logger extends Quest\nEvent OnQuestInit()\n"
                        + "".join(f"\tDebug.{c}\n" for c in calls) + "EndEvent\n")
            code, f = self.findings(p, "--creations")
            self.assertEqual({x["call"]: x["severity"] for x in f},
                             {"Debug.OpenUserLog": "warning", "Debug.TraceUser": "warning",
                              "Debug.TraceStack": "warning", "Debug.CloseUserLog": "warning"})
            self.assertEqual(code, 0)

    def test_warnings_alone_exit_0(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "Quiet.psc")
            with open(p, "w", encoding="utf-8") as f:
                f.write("Scriptname Quiet extends Quest\nEvent OnQuestInit()\n\tDebug.Trace(\"x\")\n"
                        "\tDebug.Notification(\"y\")\nEndEvent\n")
            for extra in ((), ("--creations",)):
                code, f = self.findings(p, *extra)
                self.assertEqual({x["severity"] for x in f}, {"warning"})
                self.assertEqual(code, 0)

    def test_own_global_function_is_not_an_official_one(self):
        # SfprOwnUtil declares its own global Error and Notification (also official names) and calls them,
        # bare and as SfprOwnUtil.Error(); none of those is the official function.
        for name in ("SfprOwnUtil.psc", "SfprOwnUtil.pex"):
            code, f = self.findings(os.path.join(FIX, name))
            self.assertEqual(f, [], name)
            self.assertEqual(code, 0, name)

    def test_allow(self):
        _, f = self.findings(os.path.join(FIX, "SfprFixture.pex"), "--allow", "debug.trace,Debug.Notification")
        self.assertEqual({x["call"] for x in f}, {"Utility.Wait", "Game.Warning", "Debug.MessageBox"})

    def test_bad_log_path_is_a_message(self):
        code, _, err = run_real("lookup", "Wait", "--no-local", "--log",
                                os.path.join(FIX, "no-such-folder", "x.log"))
        self.assertEqual(code, 2)
        self.assertIn("could not open the log file", err)

    def test_missing_path(self):
        code, _, _ = run_real("check", os.path.join(FIX, "nope.psc"), "--no-local")
        self.assertEqual(code, 2)

    def test_psc_with_bom_reads_the_same(self):
        with open(os.path.join(FIX, "SfprFixture.psc"), encoding="utf-8") as f:
            text = f.read()
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "SfprFixture.psc")
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                f.write(text)
            _, plain = self.findings(os.path.join(FIX, "SfprFixture.psc"))
            _, bom = self.findings(p)
            key = lambda x: (x["line"], x["call"], x["rule"])  # noqa: E731
            self.assertEqual(sorted(map(key, plain)), sorted(map(key, bom)))

    def test_damaged_pex(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "Bad.pex")
            with open(os.path.join(FIX, "SfprFixture.pex"), "rb") as f:
                data = f.read()
            with open(p, "wb") as f:
                f.write(data[:200])
            code, _, err = run_real("check", p, "--no-local")
            self.assertEqual(code, 2)
            self.assertIn("ends early", err)


class Local(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "src")
        for rel, text in FAKE_SOURCES.items():
            p = os.path.join(self.src, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
        self.cache = os.path.join(self.tmp.name, "cache", "local.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_local_and_resolution(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ref_mod.main(["build-local", "--sources", self.src, "--cache", self.cache, "--quiet"])
        self.assertEqual(code, 0, err.getvalue())
        with open(self.cache, encoding="utf-8") as f:
            doc = json.load(f)
        self.assertEqual(set(doc["scripts"]), {"parent", "child"})  # Fragments left out
        members = {m["name"]: m for m in doc["scripts"]["parent"]["members"]}
        self.assertEqual(members["Count"]["sig"], 'int Function Count(string asText = "a, b") native global')
        self.assertEqual(members["Peek"]["flags"], ["native", "debugonly"])
        # A call on a Child variable to an inherited DebugOnly function resolves through the cache.
        ref = ref_mod.Ref()
        local = ref_mod.Local(self.cache)
        self.assertEqual(local.chain("Child"), ["Child", "Parent"])
        ch = ref_mod.Checker(ref, local)
        psc = "Scriptname Mine extends Quest\nChild Property C Auto\nFunction F()\n  While True\n    C.Peek()\n" \
              "    C.Slow()\n  EndWhile\nEndFunction\n"
        got = {(x["call"], x["rule"], x["confidence"]) for x in ch.check_psc("Mine.psc", psc)}
        # Latent is never a keyword in the sources (only the wiki marks it), so Slow gives no finding.
        self.assertEqual(got, {("Parent.Peek", "debugonly", "exact")})

    def test_diff_leaves_source_names_off_the_wiki_side(self):
        """Names the list took from the sources have no wiki page, so diff must not count them as on the wiki."""
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["build-local", "--sources", self.src, "--cache", self.cache, "--quiet"])
        data = os.path.join(self.tmp.name, "names.json")
        with open(data, "w", encoding="utf-8") as f:
            json.dump({"format": 1, "source": "test", "wiki_revision": 1, "built": "2026-01-01", "counts": {},
                       "scripts": ["Parent"], "entries": [
                           {"script": "Parent", "name": "Slow", "kind": "function", "flags": ["latent"], "wiki": "w"},
                           {"script": "Parent", "name": "Peek", "kind": "function", "flags": ["debugonly"],
                            "wiki": "", "origin": "sources"}]}, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = ref_mod.main(["diff", "--data", data, "--cache", self.cache, "--json", "--quiet"])
        self.assertEqual(code, 0)
        j = json.loads(out.getvalue())
        self.assertIn("Parent.Peek", j["only_in_sources"])
        self.assertEqual(j["flag_counts"]["debugonly"]["wiki"], 0)

    def test_lookup_follows_parents(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["build-local", "--sources", self.src, "--cache", self.cache, "--quiet"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = ref_mod.main(["lookup", "Child.Peek", "--cache", self.cache, "--json", "--quiet"])
        j = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(j["inherited_from"], "Parent")
        self.assertEqual(j["matches"][0]["source_flags"], ["debugonly"])

    def test_import_is_followed_with_a_cache(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["build-local", "--sources", self.src, "--cache", self.cache, "--quiet"])
        ch = ref_mod.Checker(ref_mod.Ref(), ref_mod.Local(self.cache))
        psc = "Scriptname Mine extends Child\nImport Debug\nFunction F()\n  Notification(\"x\")\n  Peek()\nEndFunction\n"
        got = {(x["call"], x["confidence"]) for x in ch.check_psc("Mine.psc", psc)}
        self.assertEqual(got, {("Debug.Notification", "exact"), ("Parent.Peek", "exact")})

    def check_folder(self, files, *options):
        """[(file, line, call, confidence)] that check finds in a folder holding these files."""
        folder = os.path.join(self.tmp.name, "mod")
        os.makedirs(folder, exist_ok=True)
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write(text)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["check", folder, "--json", "--quiet", *options])
        return [(os.path.relpath(x["file"], folder).replace("\\", "/"), x["line"], x["call"], x["confidence"])
                for x in json.loads(out.getvalue())["findings"]]

    def test_a_call_on_the_mods_own_script_is_typed(self):
        """Without this, SfprCrate's calls are matched by name: Delete is missed and Wait is taken for Utility's."""
        found = self.check_folder({
            "SfprCrate.psc": "Scriptname SfprCrate extends ObjectReference\nFunction Wait(Float afTime)\nEndFunction\n",
            "SfprUser.psc": "Scriptname SfprUser extends SfprCrate\nSfprCrate Property Crate Auto\nFunction Go()\n"
                            "  While True\n    Crate.Delete()\n    Wait(1.0)\n  EndWhile\nEndFunction\n"}, "--no-local")
        self.assertEqual(found, [("SfprUser.psc", 5, "ObjectReference.Delete", "exact")])

    def test_two_versions_side_by_side(self):
        """Each version's calls are judged by its own copies. In SfprBase, one version extends Quest and the other Form."""
        util = "Scriptname SfprUtil\nFunction Say() Global{}\nEndFunction\n"
        user = "Scriptname SfprUser extends SfprBase\nFunction Go()\n  SfprUtil.Say()\n  While True\n    Stop()\n" \
               "    (Self as SfprUser).Tell()\n  EndWhile\nEndFunction\nFunction Tell(){}\nEndFunction\n"
        self.assertEqual(self.check_folder({
            "1.0/SfprUtil.psc": util.format(" DebugOnly"), "1.0/SfprUser.psc": user.format(" DebugOnly"),
            "1.0/SfprBase.psc": "Scriptname SfprBase extends Form\nFunction Stop()\nEndFunction\n",
            "1.1/SfprUtil.psc": util.format(""), "1.1/SfprUser.psc": user.format(""),
            "1.1/SfprBase.psc": "Scriptname SfprBase extends Quest\nFunction Stop() BetaOnly\nEndFunction\n"},
            "--no-local"),
            [("1.0/SfprUser.psc", 3, "SfprUtil.Say", "exact"), ("1.0/SfprUser.psc", 6, "SfprUser.Tell", "exact"),
             ("1.1/SfprUser.psc", 5, "SfprBase.Stop", "exact")])

    def test_each_compiled_copy_has_the_flags_of_its_own_source(self):
        """A .pex without a source of its own gets the cached flags."""
        def copy(file, *flags, **more):
            return file, {"name": "Util", "extends": "", "flags": [],
                          "members": [{"name": "Say", "kind": "function", "flags": list(flags)}], **more}
        cached = copy("", "betaonly")[1]
        got = ref_mod.known_copies([copy("1.0/Source/My/Util.psc", "debugonly"), copy("1.1/Source/My/Util.psc"),
                                    *(copy(f"{n}/My/Util.pex", compiled=True) for n in ("1.0", "1.1", "1.2"))], cached, None)
        self.assertEqual([d["members"][0]["flags"] for _, d in got], [["debugonly"], [], ["debugonly"], [], ["betaonly"]])

    def after_build_local(self, cached, checked):
        """What check finds in the checked scripts when build-local read the cached ones before."""
        for name, text in cached.items():
            with open(os.path.join(self.src, name), "w", encoding="utf-8") as f:
                f.write(text)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            ref_mod.main(["build-local", "--sources", self.src, "--cache", self.cache, "--quiet"])
        return self.check_folder(checked, "--cache", self.cache)

    def test_a_copy_of_a_game_script_keeps_the_games_flags(self):
        """Keyword is the name of a game script; what it declares here is made up."""
        found = self.after_build_local(
            {"Keyword.psc": "Scriptname Keyword extends Form Native Hidden\nFunction Peek() native DebugOnly\n"},
            {"Keyword.psc": "Scriptname Keyword extends Form Native Hidden\nFunction Peek() native\n"
                            "Function Mine() DebugOnly\nEndFunction\n",
             "SfprUser.psc": "Scriptname SfprUser extends Keyword\nFunction Go()\n  Peek()\n  Mine()\nEndFunction\n"})
        self.assertEqual(found, [("SfprUser.psc", 3, "Keyword.Peek", "exact"), ("SfprUser.psc", 4, "Keyword.Mine", "exact")])

    def test_an_own_script_counts_as_it_is_now(self):
        """build-local read an older SfprUtil, where Say was DebugOnly and Tell wasn't."""
        util = "Scriptname SfprUtil\nFunction Say() Global{}\nEndFunction\nFunction Tell() Global{}\nEndFunction\n"
        found = self.after_build_local({"SfprUtil.psc": util.format(" DebugOnly", "")}, {
            "SfprUtil.psc": util.format("", " DebugOnly"),
            "SfprUser.psc": "Scriptname SfprUser\nFunction Go()\n  SfprUtil.Say()\n  SfprUtil.Tell()\nEndFunction\n"})
        self.assertEqual(found, [("SfprUser.psc", 4, "SfprUtil.Tell", "exact")])

    def test_damaged_cache_warns(self):
        os.makedirs(os.path.dirname(self.cache), exist_ok=True)
        with open(self.cache, "w", encoding="utf-8") as f:
            f.write("{bad")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = ref_mod.main(["lookup", "Wait", "--cache", self.cache, "--quiet"])
        self.assertEqual(code, 0)
        self.assertIn("run build-local again", err.getvalue())

    def test_unwritable_cache_is_a_message(self):
        blocker = os.path.join(self.tmp.name, "file")
        with open(blocker, "w") as f:
            f.write("x")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = ref_mod.main(["build-local", "--sources", self.src, "--cache", os.path.join(blocker, "c.json"),
                                 "--quiet"])
        self.assertEqual(code, 2)
        self.assertIn("could not write the local cache", err.getvalue())

    def test_lookup_inherited_without_cache(self):
        code, out, _ = run_real("lookup", "Actor.GetValue", "--json", "--no-local")
        j = json.loads(out)
        self.assertEqual(code, 1)
        self.assertIn("ObjectReference", j["on_other_scripts"])
        self.assertIn("inherits", j["note"])

    def test_build_local_bad_path(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ref_mod.main(["build-local", "--sources", os.path.join(self.tmp.name, "none"),
                                 "--cache", self.cache, "--quiet"])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err.getvalue())


class Psc(unittest.TestCase):
    def test_comments_strings_continuations(self):
        psc_mod = ref_mod.pscread
        text = 'Scriptname S\n;/ Debug.Trace("x")\n/;\nFunction F()\n  Debug.Trace("a(b)" + \\\n  x)\n' \
               '  { Game.Warning() }\nEndFunction\n'
        calls = psc_mod.read_calls(text)["calls"]
        self.assertEqual([(c["line"], c["name"], c["target"]) for c in calls], [(5, "Trace", ("var", "Debug"))])

    def test_late_script_level_declaration_is_typed(self):
        text = "Scriptname S\nFunction F()\n  Target.MoveTo(Target)\nEndFunction\nActor Property Target Auto\n"
        calls = ref_mod.pscread.read_calls(text)["calls"]
        self.assertEqual(calls[0]["types"].get("target"), "Actor")

    def test_states_and_structs(self):
        d = ref_mod.pscread.read_declarations(
            "Scriptname S extends Form\nStruct Point\n  float X\nEndStruct\nFunction A()\nEndFunction\n"
            "State Busy\n  Function A()\n  EndFunction\n  Event OnX()\n  EndEvent\nEndState\n")
        self.assertEqual([(m["name"], m["kind"]) for m in d["members"]],
                         [("Point", "struct"), ("A", "function"), ("OnX", "event")])
        self.assertEqual(d["extends"], "Form")


class Commands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.data = os.path.join(cls.tmp.name, "names.json")
        with open(cls.data, "w", encoding="utf-8") as f:
            json.dump(FIXTURE, f)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_lookup_any_script(self):
        code, out, _ = run("lookup", "dothing", data=self.data)
        self.assertEqual(code, 0)
        self.assertIn("Alpha.DoThing", out)
        self.assertIn("Beta.DoThing", out)
        self.assertIn("2 scripts", out)

    def test_lookup_script_dot_name(self):
        code, out, _ = run("lookup", "beta.DoThing", "--json", data=self.data)
        self.assertEqual(code, 0)
        j = json.loads(out)
        self.assertEqual([m["script"] for m in j["matches"]], ["Beta"])
        self.assertEqual(j["author"], "Richard Bejtlich")

    def test_lookup_not_found_never_guesses(self):
        code, out, _ = run("lookup", "Alpha.DoThin", "--json", data=self.data)
        self.assertEqual(code, 1)
        j = json.loads(out)
        self.assertFalse(j["found"])
        self.assertEqual(j["matches"], [])
        self.assertEqual(j["near"][0], "Alpha.DoThing")
        self.assertIn("made-up name", j["note"])

    def test_script(self):
        code, out, _ = run("script", "alpha", data=self.data)
        self.assertEqual(code, 0)
        self.assertIn("Alpha - Functions (1)", out)
        self.assertIn("Alpha - Events (1)", out)
        code, out, _ = run("script", "Empty", data=self.data)
        self.assertEqual(code, 0)
        code, out, _ = run("script", "Gamma", data=self.data)
        self.assertEqual(code, 1)

    def test_list_flag(self):
        code, out, _ = run("list", "--flag", "betaonly", "--json", data=self.data)
        self.assertEqual(code, 0)
        self.assertEqual([e["name"] for e in json.loads(out)["entries"]], ["Shout"])
        code, out, _ = run("list", "--flag", "invsafe", data=self.data)
        self.assertEqual(code, 1)
        code, _, err = run("list", "--flag", "latent", "--script", "Nope", data=self.data)
        self.assertEqual(code, 2)

    def test_bad_data_file(self):
        code, _, err = run("data", data=os.path.join(self.tmp.name, "missing.json"))
        self.assertEqual(code, 2)
        self.assertIn("missing", err)


class ShippedData(unittest.TestCase):
    """The shipped list must hold names, flags and links only."""

    def setUp(self):
        with open(os.path.join(ROOT, "data", "official-names.json"), encoding="utf-8") as f:
            self.doc = json.load(f)

    def test_shape(self):
        build_mod.check_shape(self.doc)  # raises SystemExit on anything extra
        for e in self.doc["entries"]:
            self.assertIn(e["kind"], ("function", "event", "struct"))
            self.assertTrue(set(e["flags"]) <= set(build_mod.FLAG_ORDER))

    def test_quest_and_alias_names_are_listed(self):
        """T7: the wiki has no pages for these, so a lookup without build-local used to say 'not found'."""
        have = {(e["script"], e["name"]) for e in self.doc["entries"]}
        for want in (("Quest", "SetStage"), ("Quest", "GetStageDone"), ("Quest", "GetStage"),
                     ("ReferenceAlias", "OnLoad"), ("ReferenceAlias", "GetRef"), ("RefCollectionAlias", "OnLoad")):
            self.assertIn(want, have)
        for name in ("Quest.SetStage", "Quest.GetStageDone", "ReferenceAlias.OnLoad"):
            code, out, _ = run_real("lookup", name, "--no-local")
            self.assertEqual(code, 0, name)
            self.assertIn("no page", out)
        flags = {(e["script"], e["name"]): e["flags"] for e in self.doc["entries"]}
        self.assertEqual(flags[("Alias", "StartObjectProfiling")], ["debugonly"])

    def test_counts_agree(self):
        c = self.doc["counts"]
        es = self.doc["entries"]
        self.assertEqual(c["functions"] + c["events"] + c["structs"], len(es))
        for f in build_mod.FLAG_ORDER:
            self.assertEqual(c[f], sum(f in e["flags"] for e in es))


class ReleaseZip(unittest.TestCase):
    def test_zip_has_no_folder_around_the_files(self):
        """T9: Extract All makes the one folder named after the zip, so the zip itself must not add another."""
        import subprocess
        import zipfile
        # The release zip has no .git, so this test only runs in a git checkout of this repo (not an unzipped release).
        try:
            top = subprocess.run(["git", "-C", ROOT, "rev-parse", "--show-toplevel"], capture_output=True,
                                 text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            top = ""
        if not top or os.path.normcase(os.path.abspath(top)) != os.path.normcase(ROOT):
            self.skipTest("not a git checkout of sf-papyrus-ref (an unzipped release has no .git)")
        rel = load("build_release", os.path.join(ROOT, "build_release.py"))
        notes = os.path.join(ROOT, "build", "release-notes.md")
        saved = None
        if os.path.exists(notes):
            with open(notes, "rb") as f:
                saved = f.read()
        with tempfile.TemporaryDirectory() as t:
            old = sys.argv
            sys.argv = ["build_release.py", "--allow-dirty", "--dist", t]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(rel.main(), 0)
            finally:
                sys.argv = old
                # The build always writes build/release-notes.md; put back a real release's notes.
                if saved is not None:
                    with open(notes, "wb") as f:
                        f.write(saved)
                elif os.path.exists(notes):
                    os.remove(notes)
            zips = [n for n in os.listdir(t) if n.endswith(".zip")]
            self.assertEqual(len(zips), 1)
            with zipfile.ZipFile(os.path.join(t, zips[0])) as z:
                names = z.namelist()
            self.assertIn("sf_papyrus_ref.py", names)
            self.assertIn("data/official-names.json", names)
            self.assertFalse([n for n in names if n.startswith("sf-papyrus-ref-")])


class Builder(unittest.TestCase):
    def test_source_names_are_added_once(self):
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, "Quest.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname Quest extends Form Native Hidden\nbool Function SetStage(int aiStage)\nEndFunction\n"
                        "Function SetCurrentStageID(int a) native\nEvent OnReset()\nEndEvent\n")
            scripts = ["Quest"]
            entries = [{"script": "Quest", "name": "SetCurrentStageID", "kind": "function", "flags": ["latent"],
                        "wiki": build_mod.WIKI_BASE + "x"}]
            build_mod.add_source_names(scripts, entries, t)
            got = {(e["name"], e["kind"], e.get("origin")) for e in entries}
            self.assertEqual(got, {("SetCurrentStageID", "function", None), ("SetStage", "function", "sources"),
                                   ("OnReset", "event", "sources")})
            build_mod.check_shape({"entries": entries})

    def test_source_names_keep_debugonly_and_betaonly(self):
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, "Alias.psc"), "w", encoding="utf-8") as f:
                f.write("Scriptname Alias extends ScriptObject Native Hidden\n"
                        "Function StartObjectProfiling() native debugOnly ; betaOnly in a comment\n"
                        "Function Odd() native BetaOnly\nFunction Plain() native\n")
            scripts, entries = [], []
            build_mod.add_source_names(scripts, entries, t)
            got = {e["name"]: e["flags"] for e in entries}
            self.assertEqual(got, {"StartObjectProfiling": ["debugonly"], "Odd": ["betaonly"], "Plain": []})
            build_mod.check_shape({"entries": entries})

    def page(self, name, cats, body):
        return {"page": name, "title": name.replace("_", " "), "cats": set(cats), "body": body, "rev": 5,
                "kind": build_mod.kind_of("", name, set(cats), len(build_mod.plain(body).split()))}

    def test_build_sorts_kinds_and_flags(self):
        words = "<p>" + "word " * 10 + "</p>"
        rows = [
            self.page("Alpha_Script", ["Papyrus", "Script Objects"], words),
            self.page("DoThing_-_Alpha", ["Papyrus", "Latent Functions"], words),
            self.page("OnThing_-_Alpha", ["Papyrus"], "<pre>Event OnThing()</pre>" + words),
            self.page("Point_struct_-_Alpha", ["Papyrus"], words),
            self.page("Intro_(Papyrus)", ["Papyrus", "Papyrus Tutorials"], words),
        ]
        scripts, entries = build_mod.build(rows)
        self.assertEqual(scripts, ["Alpha"])
        got = {(e["name"], e["kind"], tuple(e["flags"])) for e in entries}
        self.assertEqual(got, {("DoThing", "function", ("latent",)), ("OnThing", "event", ()),
                               ("Point", "struct", ())})
        doc = build_mod.document(scripts, entries, 5)
        build_mod.check_shape(doc)

    def test_diff(self):
        old = {"entries": [{"script": "A", "name": "X", "kind": "function", "flags": []}]}
        new = {"entries": [{"script": "A", "name": "X", "kind": "function", "flags": ["latent"]},
                           {"script": "A", "name": "Y", "kind": "event", "flags": []}]}
        lines = build_mod.diff(old, new)
        self.assertIn("+ A.Y (event)", lines)
        self.assertTrue(any(line.startswith("~ A.X") for line in lines))


if __name__ == "__main__":
    unittest.main()
