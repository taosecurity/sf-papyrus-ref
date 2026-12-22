# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for check --library, on made-up scripts. Run: python -I -m unittest discover -s tests"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("sf_papyrus_ref", os.path.join(ROOT, "sf_papyrus_ref.py"))
ref_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref_mod)

LIBRARY = {
    "SfprLib.psc": "Scriptname SfprLib Native Hidden\n"
                   "Function Plain(int a) native global\n"
                   "Function Extra(int a, string b = \"x,)\") native global\n",
    "SfprThing.psc": "Scriptname SfprThing extends ObjectReference\nFunction Spin(float speed)\nEndFunction\n",
}
USER = ("Scriptname SfprUser extends Quest\n"                 # 1
        "Import SfprLib\n"                                    # 2
        "SfprThing Property Thing Auto\n"                     # 3
        "SfprHolder Property Holder Auto\n"                   # 4
        "Function Go()\n"                                     # 5
        "  SfprLib.Plain(1)\n"                                # 6: fine
        "  SfprLib.Plain(1, 2)\n"                             # 7: too many
        "  SfprLib.Extra((1 + 2))\n"                        # 8: fine, one has a default
        "  SfprLib.Extra(a = 1, b = \",\")\n"                 # 9: fine
        "  SfprLib.Extra(1, c = 2)\n"                         # 10: no parameter c
        "  SfprLib.Extra(b = \"y\")\n"                        # 11: a is required
        "  SfprLib.Gone()\n"                                  # 12: missing
        "  Plain()\n"                                         # 13: imported, too few
        "  Thing.Spin(1.0)\n"                                 # 14: fine
        "  Thing.Halt()\n"                                    # 15: cannot say without ObjectReference's script
        "  Thing.GetPositionX()\n"                            # 16: an official function, not the library's
        "  Holder.Thing.Spin()\n"                             # 17: type not known
        "  Holder.Thing.Unheard()\n"                          # 18: type not known, declared nowhere
        "EndFunction\n")


def write(folder, files):
    os.makedirs(folder, exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
            f.write(text)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ref_mod.main(["check", *argv, "--quiet", "--no-local"])
    return code, out.getvalue(), err.getvalue()


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib = os.path.join(self.tmp.name, "my library")
        self.user = os.path.join(self.tmp.name, "user")
        write(self.lib, LIBRARY)
        write(self.user, {"SfprUser.psc": USER})

    def found(self, *argv):
        code, out, _ = run(self.user, "--library", self.lib, "--json", *argv)
        doc = json.loads(out)
        return code, doc, sorted((x["line"], x["rule"], x["call"]) for x in doc["findings"])

    def test_missing_and_changed_calls(self):
        code, doc, rows = self.found()
        self.assertEqual(code, 1)
        self.assertEqual(rows, [(7, "library-params", "SfprLib.Plain"), (10, "library-params", "SfprLib.Extra"),
                                (11, "library-params", "SfprLib.Extra"), (12, "library-missing", "SfprLib.Gone"),
                                (13, "library-params", "SfprLib.Plain")])
        self.assertEqual([(x["line"], x["call"]) for x in doc["not_typed"]],
                         [(15, "Halt"), (17, "Spin"), (18, "Unheard")])
        self.assertEqual(doc["not_typed"][1]["library_scripts"], ["SfprThing"])
        self.assertEqual(doc["library_scripts"], 2)

    def test_script_without_a_parent(self):
        write(self.user, {"SfprUser.psc": "Scriptname SfprAlone\nImport SfprLib\nFunction Go()\n  Gone()\nEndFunction\n"})
        code, doc, rows = self.found()
        self.assertEqual((code, rows, doc["not_typed"]), (1, [(4, "library-missing", "SfprLib.Gone")], []))

    def test_text_output_and_allow(self):
        code, out, _ = run(self.user, "--library", self.lib, "--allow", "SfprLib.Gone")
        self.assertEqual(code, 1)
        self.assertNotIn("SfprLib.Gone", out)
        self.assertIn("note: Halt() was not checked against the library", out)
        self.assertIn("found 4 errors and 0 warnings", out)
        self.assertIn("against 2 scripts", out)

    def test_without_library_nothing_changes(self):
        code, out, _ = run(self.user, "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["findings"]), (0, []))
        self.assertNotIn("not_typed", doc)

    def test_script_in_a_namespace(self):
        write(self.lib, {"SfprSpace.psc": "Scriptname Sfpr:Space Native Hidden\nFunction Go(int a) native global\n"})
        write(self.user, {"SfprUser.psc": "Scriptname Sfpr:User extends Quest\nFunction Go()\nEndFunction\nFunction Run()\n"
                                          "  Sfpr:Space.Go(1)\n  Sfpr:Space.Go()\n  Sfpr:Space.Gone()\n"
                                          "  Sfpr:User.Go()\nEndFunction\n"})
        code, doc, found = self.found()
        self.assertEqual((code, doc["library_calls"], doc["not_typed"]), (1, 3, []))
        self.assertEqual(found, [(6, "library-params", "Sfpr:Space.Go"), (7, "library-missing", "Sfpr:Space.Gone")])

    def test_script_the_library_lacks_is_noted(self):
        """A whole script can be gone from a version: its calls are listed, also through the mod's own child of it."""
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprLost Property Lost Auto\n"
                                          "SfprChild Property Child Auto\nFunction Go()\n  Lost.Spin(1.0)\n"
                                          "  Child.Spin(1.0)\n  Child.Mine()\n  Game.GetPlayer()\n  Lost.Enable()\n"
                                          "EndFunction\n",
                          "SfprChild.psc": "Scriptname SfprChild extends SfprLost\nFunction Mine()\nEndFunction\n"})
        code, doc, rows = self.found()
        self.assertEqual((code, rows), (0, []))
        self.assertEqual([(x["line"], x["call"]) for x in doc["not_typed"]], [(5, "Spin"), (6, "Spin"), (9, "Enable")])
        self.assertIn("SfprLost was not found", doc["not_typed"][0]["reason"])

    def test_the_mod_s_own_child_of_a_library_script(self):
        write(self.lib, {"SfprRoot.psc": "Scriptname SfprRoot\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprChild Property Child Auto\n"
                                          "Function Go()\n  Child.Spin()\n  Child.Gone()\nEndFunction\n",
                          "SfprChild.psc": "Scriptname SfprChild extends SfprRoot\n"})
        _, doc, rows = self.found()
        self.assertEqual(rows, [(4, "library-params", "SfprRoot.Spin"), (5, "library-missing", "SfprRoot.Gone")])

    def test_a_struct_member_does_not_change_a_property_s_type(self):
        """A struct's members are names inside the struct only, whatever property has the same name."""
        struct = "Struct SfprPair\n  Quest Helper\n  String Note = \"a, b\"\nEndStruct\n"
        prop = "SfprThing Property Helper Auto\n"
        go = "Function Go()\n  Helper.Spin()\n  Helper.Gone()\nEndFunction\n"
        for where, parts in (("after the property", (prop, struct, go)), ("before the property", (struct, go, prop)),
                             ("after the function", (prop, go, struct)), ("first", (struct, prop, go))):
            with self.subTest(where):
                text = "Scriptname SfprUser extends Quest\n" + "".join(parts)
                write(self.lib, {"SfprThing.psc": "Scriptname SfprThing\nFunction Spin(float speed)\nEndFunction\n"})
                write(self.user, {"SfprUser.psc": text})
                line = text[:text.index("Helper.Spin")].count("\n") + 1
                code, doc, rows = self.found()
                self.assertEqual((code, rows), (1, [(line, "library-params", "SfprThing.Spin"),
                                                    (line + 1, "library-missing", "SfprThing.Gone")]))

    def test_a_type_whose_name_starts_with_endstruct_does_not_end_a_struct(self):
        write(self.lib, {"SfprThing.psc": "Scriptname SfprThing\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprThing Property Helper Auto\n"
                                          "Struct SfprPair\n  EndStructure Before\n  Quest Helper\nEndStruct\n"
                                          "Function Go()\n  Helper.Spin()\n  Helper.Gone()\nEndFunction\n"})
        self.assertEqual(self.found()[2], [(8, "library-params", "SfprThing.Spin"),
                                           (9, "library-missing", "SfprThing.Gone")])

    def test_a_struct_without_an_end_is_an_error(self):
        """Such a script doesn't compile, and what comes after the Struct line can't be read as the compiler would."""
        go = "Function Go()\n  SfprLib.Gone()\nEndFunction\n"
        good = "Struct SfprGood\n  Int Size\nEndStruct\n"
        path = os.path.join(self.user, "SfprUser.psc")
        for name, rest in (("a function next", go), ("a property next", "Int Property Size Auto\n" + go),
                           ("a good struct next", good + go), ("nothing next", ""), ("a good one at the end", go + good)):
            for extra in ([], ["--library", self.lib]):
                with self.subTest(name, library=bool(extra)):
                    write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\n" + good +
                                                      "Struct SfprPair\n  Quest Helper\n" + rest})
                    code, out, err = run(self.user, *extra)
                    self.assertEqual(code, 2)
                    self.assertIn(f"Error: {path}:5: Struct SfprPair has no EndStruct", err)
                    self.assertIn("1 file could not be read.", out)
                    self.assertEqual(len(json.loads(run(self.user, "--json", *extra)[1])["errors"]), 1)

    def test_a_library_script_with_a_struct_without_an_end_is_an_error(self):
        write(self.lib, {"SfprThing.psc": "Scriptname SfprThing\nStruct SfprPair\n  Quest Helper\n"
                                          "Function Spin(float speed)\nEndFunction\n"})
        code, doc, rows = self.found()
        self.assertEqual((code, len(doc["errors"])), (2, 1))
        self.assertIn("SfprThing.psc:2: Struct SfprPair has no EndStruct", doc["errors"][0])
        self.assertNotIn("SfprThing.Spin", [r[2] for r in rows])

    def test_a_struct_line_or_a_comment_that_cannot_be_read_is_an_error(self):
        """None of these compiles, and each one changes or hides what comes after it."""
        go = "Function Go()\n  SfprLib.Gone()\nEndFunction\n"
        body = "  Quest Helper\nEndStruct\n" + go
        struct, comment = "this Struct line can't be read", "a block comment (;/) is never closed"
        path = os.path.join(self.user, "SfprUser.psc")
        for name, rest, want in (
                ("no name", "Struct\n" + body, f"2: {struct}"), ("an extra word", "Struct Pair Hidden\n" + body, f"2: {struct}"),
                ("a doc comment glued in", "Struct{x}Pair\n" + body, f"2: {struct}"),
                ("a comment never closed", go + ";/ notes\n" + go, f"5: {comment}"),
                ("a comment never closed, inside a struct", "Struct Pair\n  ;/\nEndStruct\n" + go, f"3: {comment}")):
            with self.subTest(name):
                write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\n" + rest})
                code, out, err = run(self.user)
                self.assertEqual(code, 2)
                self.assertIn(f"Error: {path}:{want}", err)
                self.assertIn("1 file could not be read.", out)
        write(self.lib, {"SfprThing.psc": "Scriptname SfprThing\n;/\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\n" + go})
        code, doc, _ = self.found()
        self.assertEqual((code, len(doc["errors"])), (2, 1))
        self.assertIn(f"SfprThing.psc:2: {comment}", doc["errors"][0])

    def test_a_doc_comment_never_closed_hides_what_follows(self):
        """A limit the README names: nothing is said about it. The compiler refuses such a script."""
        go = "Function Go()\n  SfprLib.Gone()\nEndFunction\n"
        for doc, want in (("{ notes }\n", 1), ("{ notes\n", 0)):
            with self.subTest(doc):
                write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\n" + doc + go})
                code, found, rows = self.found()
                self.assertEqual((code, len(rows), found["errors"]), (want, want, []))

    def test_text_that_only_looks_like_a_bad_struct_or_comment_is_read(self):
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\n"
                                          "Struct Pair {about}\n  Int Size\nEndStruct\n"
                                          "Struct PairTwo;/ x /;\n  Int Size\nEndStruct\n"
                                          "Structure Property Kept Auto\n; ;/ a line comment\n{ ;/ in a doc comment }\n"
                                          "Function Go()\n  Structure s\n  Debug.Trace(\";/ in a string\")\n"
                                          "EndFunction\n"})
        code, out, err = run(self.user)
        self.assertEqual((code, err), (0, ""), out)

    def test_a_struct_is_not_a_function_of_its_name(self):
        """A struct and a function can share a name, in the library's script or in the one being checked."""
        struct, function = "Struct Data\n  Int Size\nEndStruct\n", "Function Data(int a)\nEndFunction\n"
        for name, body in (("both", struct + function), ("function first", function + struct), ("struct only", struct)):
            with self.subTest(library=name):
                write(self.lib, {"SfprRoot.psc": "Scriptname SfprRoot\n" + body})
                write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprRoot Property Root Auto\n"
                                                  "Function Go()\n  Root.Data(1)\n  Root.Data()\nEndFunction\n"})
                self.assertEqual(self.found()[2], [(5, "library-params", "SfprRoot.Data")] if "Function" in body else
                                 [(n, "library-missing", "SfprRoot.Data") for n in (4, 5)])
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends SfprRoot\nSfprUser Property Mate Auto\n"
                                          "Struct Gone\n  Int Size\nEndStruct\nFunction Go()\n  Gone()\n"
                                          "  Self.Gone()\n  Mate.Gone()\n  Holder.Mate.Gone()\nEndFunction\n"})
        _, doc, rows = self.found()
        self.assertEqual(rows, [(n, "library-missing", "SfprRoot.Gone") for n in (7, 8, 9)])
        self.assertEqual([(x["line"], x["call"]) for x in doc["not_typed"]], [(10, "Gone")])

    def test_a_comment_inside_a_line_stands_for_a_space(self):
        """As the compiler reads it: Struct;/x/;SfprPair is Struct SfprPair, also when the comment holds a line break."""
        write(self.lib, {"SfprThing.psc": "Scriptname SfprThing\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname;/x/;SfprUser;/x/;extends;/x/;Quest\n"         # 1
                                          "Import;/x/;SfprLib\n"                                    # 2
                                          "SfprThing;/x/;Property;/x/;Helper;/x/;Auto\n"            # 3
                                          "Struct;/x/;SfprPair\n  Quest;/x/;Helper\n"               # 4, 5
                                          "EndStruct;/x/;\n"                                        # 6
                                          "Struct;/ x\n/;SfprPairTwo\n  Quest Helper\nEndStruct\n"  # 7 to 10
                                          "Function;/x/;Go(Form;/x/;akWhat)\n"                      # 11
                                          "  Helper.Spin()\n"                                       # 12
                                          "  (akWhat as;/x/;SfprThing);/x/;.;/x/;Gone;/x/;()\n"     # 13
                                          "  Plain(1 ;/ a\n  b /; , 2)\n"                           # 14, 15
                                          "  ;/ a\n  b /; Helper.Gone()\n"                          # 16, 17
                                          "EndFunction;/x/;\n"})
        self.assertEqual(self.found()[2], [(12, "library-params", "SfprThing.Spin"),
                                           (13, "library-missing", "SfprThing.Gone"),
                                           (14, "library-params", "SfprLib.Plain"),
                                           (17, "library-missing", "SfprThing.Gone")])

    def test_array_functions_are_not_the_library_s(self):
        write(self.lib, {"SfprRoot.psc": "Scriptname SfprRoot\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprRoot[] Property All Auto\n"
                                          "Function Go(Var akList)\n  (akList as SfprRoot[]).Find(None)\n"
                                          "  All.Find(None)\n  (akList as SfprRoot).Find(None)\nEndFunction\n"})
        _, doc, rows = self.found()
        self.assertEqual((rows, doc["not_typed"]), ([(6, "library-missing", "SfprRoot.Find")], []))

    def test_library_never_removes_a_warning(self):
        write(self.lib, {"SfprActor.psc": "Scriptname SfprActor extends Actor\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprActor Property Who Auto\nFunction Go()\n"
                                          "  While True\n    Who.MoveTo(None)\n  EndWhile\nEndFunction\n"})
        plain = json.loads(run(self.user, "--json")[1])["findings"]
        self.assertEqual([x["rule"] for x in plain], ["latent-loop"])
        self.assertEqual(self.found()[1]["findings"], plain)

    def test_call_inside_an_index(self):
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nObjectReference[] Property Spots Auto\n"
                                          "Function Go()\n  Spots[SfprLib.Gone()].Disable()\nEndFunction\n"})
        self.assertEqual(self.found()[2], [(4, "library-missing", "SfprLib.Gone")])

    def test_call_on_the_result_of_a_call(self):
        """Name(x as Type).Other() is a call on what Name returns, not on Type; (x as Type).Other() is on Type."""
        write(self.lib, {"SfprRoot.psc": "Scriptname SfprRoot\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nFunction Go(Form akWhat)\n"
                                          "  SfprMaker.Owner(akWhat as SfprRoot).Halt()\n"
                                          "  If (akWhat as SfprRoot).Halt()\n  EndIf\nEndFunction\n"})
        self.assertEqual(self.found()[2], [(4, "library-missing", "SfprRoot.Halt")])

    def test_the_letter_case_of_as_does_not_matter(self):
        write(self.lib, {"SfprRoot.psc": "Scriptname SfprRoot\nFunction Spin(float speed)\nEndFunction\n"})
        for word in ("as", "As", "AS"):
            with self.subTest(word):
                write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nFunction Go(Form akWhat)\n"
                                                  f"  (akWhat {word} SfprRoot).Halt()\n"
                                                  f"  SfprMaker.Owner(akWhat {word} SfprRoot).Halt()\nEndFunction\n"})
                _, doc, rows = self.found()
                self.assertEqual(rows, [(3, "library-missing", "SfprRoot.Halt")])
                self.assertEqual([(x["line"], x["call"]) for x in doc["not_typed"]], [(4, "Owner"), (4, "Halt")])

    def test_index_with_brackets_of_its_own(self):
        write(self.lib, {"SfprRoot.psc": "Scriptname SfprRoot\nFunction Spin(float speed)\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nSfprRoot[] Property All Auto\n"
                                          "GlobalVariable[] Property Counts Auto\nFunction Go()\n"
                                          "  All[Counts[0].GetValueInt()].Spin()\n  All[Counts[0].GetValueInt()].Halt()\n"
                                          "EndFunction\n"})
        self.assertEqual(self.found()[2], [(5, "library-params", "SfprRoot.Spin"), (6, "library-missing", "SfprRoot.Halt")])

    def test_scripts_outside_the_library_are_named(self):
        """The mod's folder can hold a newer copy of a script that this version of the library lacks."""
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nFunction Go()\n  SfprExtras.Spawn()\n"
                                          "  Game.GetPlayer()\n  SfprLib.Plain(1)\nEndFunction\n",
                          "SfprExtras.psc": "Scriptname SfprExtras\nFunction Spawn() global\nEndFunction\n"})
        code, doc, rows = self.found()
        self.assertEqual((code, rows, doc["not_in_library"]), (0, [], ["SfprExtras"]))
        self.assertIn("Calls on these names were not held", run(self.user, "--library", self.lib)[1])
        write(self.lib, {"SfprExtras.psc": "Scriptname SfprExtras\nFunction Spawn() global\nEndFunction\n"})
        self.assertEqual(self.found()[1]["not_in_library"], [])
        self.assertNotIn("were not held", run(self.user, "--library", self.lib)[1])

    def test_library_keeps_a_warning_in_a_script_without_a_parent(self):
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser\nFunction Go(SfprUser akOther)\n  While True\n"
                                          "    CallFunction(\"X\", None)\n    akOther.CallFunction(\"X\", None)\n"
                                          "  EndWhile\nEndFunction\n"})
        plain = [(x["line"], x["rule"]) for x in json.loads(run(self.user, "--json")[1])["findings"]]
        self.assertEqual(plain, [(4, "latent-loop"), (5, "latent-loop")])
        self.assertEqual([(x[0], x[1]) for x in self.found()[2]], plain)

    def test_call_on_a_script_nobody_has(self):
        """Reset is also an official function, which says nothing about the script this version lacks."""
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser extends Quest\nQuest Property Mine Auto\nFunction Go()\n"
                                          "  SfprLost.Reset()\n  SfprLost.Zork()\n  Mine.Reset()\nEndFunction\n"})
        code, doc, rows = self.found()
        self.assertEqual((code, rows, doc["not_in_library"]), (0, [], ["SfprLost"]))
        self.assertEqual([(x["line"], x["call"]) for x in doc["not_typed"]], [(5, "Zork")])
        self.assertIn("belong here): SfprLost.", run(self.user, "--library", self.lib)[1])

    def test_compiled_library_keeps_the_flags_of_the_source(self):
        """A .pex file holds no DebugOnly or BetaOnly flag; the cache's copy of the script does."""
        lib, src = os.path.join(self.tmp.name, "pexlib"), os.path.join(self.tmp.name, "src")
        os.makedirs(lib)
        shutil.copy(os.path.join(ROOT, "tests", "fixtures", "SfprOwnUtil.pex"), lib)
        cache = os.path.join(self.tmp.name, "local.json")
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser\nFunction Go() Global\n  SfprOwnUtil.Error(\"a\")\n"
                                          "EndFunction\n"})
        for head, flag, rule in (("DebugOnly", "", "debugonly"), ("", " BetaOnly", "betaonly")):
            write(src, {"SfprOwnUtil.psc": f"Scriptname SfprOwnUtil Hidden {head}\n"
                                           f"Function Error(string a) global{flag}\nEndFunction\n"
                                           "Struct Error\n  Int Code\nEndStruct\n"})
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ref_mod.main(["build-local", "--sources", src, "--cache", cache, "--quiet"]), 0)
                for extra in ([], ["--library", lib]):
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        ref_mod.main(["check", self.user, "--cache", cache, "--json", "--quiet", *extra])
                    self.assertEqual([x["rule"] for x in json.loads(out.getvalue())["findings"]], [rule], extra)

    def test_a_call_on_an_entry_of_a_returned_array_is_noted(self):
        user = os.path.join(self.tmp.name, "arrays")
        write(user, {"SfprArrays.psc": "Scriptname SfprArrays extends Quest\nFunction Go()\n"
                                       "  GetThings()[0].Spin(1.0)\n  GetThings()[0].Halt()\nEndFunction\n"
                                       "SfprThing[] Function GetThings()\nEndFunction\n"})
        doc = json.loads(run(user, "--library", self.lib, "--json")[1])
        self.assertEqual([(x["line"], x["call"]) for x in doc["not_typed"]], [(3, "Spin"), (4, "Halt")])

    def test_a_missing_call_without_an_object_names_every_candidate(self):
        """Any of the imported scripts, or the script's own parent, may be the one that lost the function."""
        write(self.lib, {"SfprMore.psc": "Scriptname SfprMore Native Hidden\nFunction Other() native global\n",
                         "SfprBase.psc": "Scriptname SfprBase\nFunction Mine()\nEndFunction\n"})
        for parent, label in (("", "SfprLib.Gone or SfprMore.Gone"),
                              (" extends SfprBase", "SfprBase.Gone or SfprLib.Gone or SfprMore.Gone")):
            write(self.user, {"SfprUser.psc": f"Scriptname SfprUser{parent}\nImport SfprLib\nImport SfprMore\n"
                                              "Import sfprlib\nFunction Go()\n  Gone()\nEndFunction\n"})
            code, doc, rows = self.found()
            self.assertEqual((code, rows), (1, [(6, "library-missing", label)]))
            self.assertEqual(doc["findings"][0]["message"], f"{label} is not in this version of the library")
            for one in label.split(" or "):
                self.assertEqual(self.found("--allow", one)[::2], (0, []))
            self.assertEqual(self.found("--allow", "SfprThing.Gone")[0], 1)

    def test_the_parameter_that_was_not_given_is_named(self):
        write(self.lib, {"SfprMore.psc": "Scriptname SfprMore Native Hidden\n"
                                         "Function Two(int a, int b, int c = 3) native global\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser\nFunction Go()\n  SfprLib.Extra(b = \"y\")\n"
                                          "  SfprMore.Two()\n  SfprMore.Two(c = 1, b = 2)\n  SfprMore.Two(1, 2, 3, 4)\n"
                                          "  SfprMore.Two(1)\nEndFunction\n"})
        _, doc, _ = self.found()
        self.assertEqual([x["message"].partition(":")[0] for x in doc["findings"]], [
            "SfprLib.Extra is called with 1 argument(s), and none for a; the library's version takes 1 to 2",
            "SfprMore.Two is called with 0 argument(s), and none for a, b; the library's version takes 2 to 3",
            "SfprMore.Two is called with 2 argument(s), and none for a; the library's version takes 2 to 3",
            "SfprMore.Two is called with 4 argument(s); the library's version takes 2 to 3",
            "SfprMore.Two is called with 1 argument(s), and none for b; the library's version takes 2 to 3"])

    def test_a_library_file_that_is_not_used_is_named(self):
        """Two versions in one folder: the check holds calls against one of them, and says which."""
        one, two = os.path.join(self.lib, "v1"), os.path.join(self.lib, "v2")
        write(one, {"SfprTwice.psc": "Scriptname SfprTwice\nFunction Old() global\nEndFunction\n"})
        write(two, {"SfprTwice.psc": "Scriptname sfprtwice\nFunction New() global\nEndFunction\n",
                    "SfprNoName.psc": "Function Lost() global\nEndFunction\n"})
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser\nFunction Go()\n  SfprTwice.New()\nEndFunction\n"})
        used, second = os.path.join(one, "SfprTwice.psc"), os.path.join(two, "SfprTwice.psc")
        nameless = os.path.join(two, "SfprNoName.psc")
        code, doc, rows = self.found()
        self.assertEqual((code, rows), (1, [(3, "library-missing", "SfprTwice.New")]))
        self.assertEqual(doc["library_not_used"], [
            {"file": nameless, "reason": "no script name could be read from it"},
            {"file": second, "reason": f"{used} has the script SfprTwice too, and that copy was used"}])
        _, out, _ = run(self.user, "--library", self.lib)
        self.assertIn(f"{second}: note: this library file was not used: {used} has the script SfprTwice too", out)
        self.assertIn(f"{nameless}: note: this library file was not used: no script name could be read from it", out)

    def test_a_library_with_no_script_name_says_which_file(self):
        write(os.path.join(self.tmp.name, "nameless"), {"SfprNoName.psc": "Function Lost() global\nEndFunction\n"})
        code, _, err = run(self.user, "--library", os.path.join(self.tmp.name, "nameless"))
        self.assertEqual(code, 2)
        self.assertIn("SfprNoName.psc: no script name could be read from it", err)

    def test_no_scripts_in_library(self):
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        for folder in (empty, os.path.join(self.tmp.name, "absent")):
            code, _, err = run(self.user, "--library", folder)
            self.assertEqual(code, 2)
            self.assertIn("Error:", err)

    def test_a_compiled_script_beside_its_source_is_no_second_copy(self):
        lib = os.path.join(self.tmp.name, "both")
        os.makedirs(lib)
        for name in ("SfprOwnUtil.pex", "SfprOwnUtil.psc"):
            shutil.copy(os.path.join(ROOT, "tests", "fixtures", name), lib)
        self.assertEqual(json.loads(run(self.user, "--library", lib, "--json")[1])["library_not_used"], [])

    def test_a_compiled_script_that_differs_from_its_source_is_named(self):
        """The .psc is read, so a .pex that is out of date would go unseen."""
        lib = os.path.join(self.tmp.name, "stale")
        os.makedirs(lib)
        shutil.copy(os.path.join(ROOT, "tests", "fixtures", "SfprShape.pex"), lib)
        with open(os.path.join(ROOT, "tests", "fixtures", "SfprShape.psc"), encoding="utf-8") as f:
            same = f.read()
        write(self.user, {"SfprUser.psc": "Scriptname SfprUser\nFunction Go()\nEndFunction\n"})
        source, compiled = os.path.join(lib, "SfprShape.psc"), os.path.join(lib, "SfprShape.pex")
        # Its full property, remote event, custom event, fragment and state are no difference.
        write(lib, {"SfprShape.psc": same})
        self.assertEqual(json.loads(run(self.user, "--library", lib, "--json")[1])["library_not_used"], [])
        write(lib, {"SfprShape.psc": same.replace("Function Spawn(Int aiCount = 1)",
                                                  "Function Spawn(Int aiCount = 1, Int aiMore = 1)")
                    + "Function Newer()\nEndFunction\n"})
        code, out, _ = run(self.user, "--library", lib, "--json")
        self.assertEqual((code, json.loads(out)["library_not_used"]), (0, [
            {"file": compiled,
             "reason": f"{source} has the script SfprShape too and was used, and the two differ in Newer, Spawn"}]))
        self.assertIn(f"{compiled}: note: this library file was not used:", run(self.user, "--library", lib)[1])

    def test_compiled_library(self):
        lib, user = os.path.join(self.tmp.name, "pexlib"), os.path.join(self.tmp.name, "pexuser")
        os.makedirs(lib)
        shutil.copy(os.path.join(ROOT, "tests", "fixtures", "SfprOwnUtil.pex"), lib)
        write(user, {"SfprPex.psc": "Scriptname SfprPex\nFunction Go() Global\n  SfprOwnUtil.Error(\"a\")\n"
                                    "  SfprOwnUtil.Error(\"a\", 2)\n  SfprOwnUtil.Error()\n  SfprOwnUtil.Gone()\n"
                                    "EndFunction\n"})
        code, out, _ = run(user, "--library", lib, "--json")
        rows = [(x["line"], x["rule"]) for x in json.loads(out)["findings"]]
        # a .pex file keeps no default values, so too few arguments (line 5) can't be told from a .psc call
        self.assertEqual((code, rows), (1, [(4, "library-params"), (6, "library-missing")]))

    def test_compiled_script(self):
        lib = os.path.join(self.tmp.name, "newer")
        write(lib, {"Debug.psc": "Scriptname Debug Native Hidden\n"
                                 "Function Trace(string a, int b = 0) native global\n"})
        path = os.path.join(ROOT, "tests", "fixtures", "SfprFixture.pex")
        code, out, _ = run(path, "--library", lib, "--json")
        doc = json.loads(out)
        rows = {(x["rule"], x["call"]) for x in doc["findings"] if x["rule"].startswith("library")}
        # Notification and MessageBox are gone; Trace was compiled with as many arguments as this version takes
        self.assertEqual(rows, {("library-missing", "Debug.Notification"), ("library-missing", "Debug.MessageBox")})
        write(lib, {"Debug.psc": "Scriptname Debug Native Hidden\nFunction Trace(string a) native global\n"})
        code, out, _ = run(path, "--library", lib, "--json")
        self.assertIn(("library-params", "Debug.Trace"),
                      {(x["rule"], x["call"]) for x in json.loads(out)["findings"]})


if __name__ == "__main__":
    unittest.main()
