"""The PMT shared test sets (sets 1, 2, 4 and 5), one test per case so a failure names the case id.

The cases live in tests/shared (a byte-for-byte copy of the house sets; tests/shared/ADOPTION.json is this tool's own
file). A case this tool leaves as a known limit is listed in ADOPTION.json "known_limits": its test is skipped and
prints that line. Every case runs the real command line as a child process (python -I sf_papyrus_ref.py), so a crash
shows up as a traceback or an exit code. Made-up names only.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHARED = os.path.join(HERE, "shared")
FIXTURES = os.path.join(HERE, "fixtures")
CLI = os.path.join(ROOT, "sf_papyrus_ref.py")
WINDOWS = os.name == "nt"


def _load(*parts):
    with open(os.path.join(SHARED, *parts), encoding="utf-8") as f:
        return json.load(f)


ADOPTION = _load("ADOPTION.json")
OK = ADOPTION["exit_codes"]["ok"]
FINDING = ADOPTION["exit_codes"]["finding"]
REFUSE = ADOPTION["exit_codes"]["refuse"]
KNOWN = ADOPTION["known_limits"]
NOT_APPLICABLE = ADOPTION["not_applicable"]


def _case_insensitive_fs():
    d = tempfile.mkdtemp()
    try:
        open(os.path.join(d, "aB"), "w").close()
        return os.path.exists(os.path.join(d, "AB"))
    finally:
        shutil.rmtree(d, ignore_errors=True)


CASE_INSENSITIVE = _case_insensitive_fs()


def _bad_char(ch):
    return unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") and ch not in "\n\r\t"


class Base(unittest.TestCase):
    def setUp(self):
        self.T = os.path.realpath(tempfile.mkdtemp(prefix="sfpr-shared-"))
        self.addCleanup(shutil.rmtree, self.T, True)
        self.env = dict(os.environ)
        for k in ("LOCALAPPDATA", "APPDATA", "XDG_CACHE_HOME", "HOME", "USERPROFILE"):
            self.env[k] = os.path.join(self.T, "appdata")  # never read or write the real cache
        self.env["PYTHONIOENCODING"] = "utf-8"

    def known(self, case_id):
        if case_id in KNOWN:
            self.skipTest("known limit: " + KNOWN[case_id])
        if case_id in NOT_APPLICABLE:
            self.skipTest("not applicable: " + NOT_APPLICABLE[case_id])

    def run_cli(self, args, limit=60):
        t0 = time.time()
        p = subprocess.run([sys.executable, "-I", CLI] + args, capture_output=True, cwd=self.T, env=self.env,
                           timeout=limit)
        self.elapsed = time.time() - t0
        enc = "utf-8" if not WINDOWS else __import__("locale").getpreferredencoding(False)  # python -I ignores PYTHONIOENCODING
        return p.returncode, p.stdout.decode(enc, "replace"), p.stderr.decode(enc, "replace")

    def never(self, code, out, err, what=""):
        self.assertNotIn("Traceback", out + err, f"{what}: a Python traceback")
        self.assertTrue(0 <= code < 128, f"{what}: exit code {code}")


# ---------------------------------------------------------------- set 1: output paths
CACHE_NOT_APPLICABLE = ("out-same-file", "out-same-file-other-case", "out-same-file-dot-segments",
                        "out-same-file-trailing-dot", "out-symlink-to-input", "out-hardlink-to-input")


class OutPathTests(Base):
    pass


def _make_out_path_test(case, option):
    def test(self):
        self.known(case["id"])
        if option == "--cache" and case["id"] in CACHE_NOT_APPLICABLE:
            self.skipTest("not applicable: build-local replaces its --cache file by design and never reads it, "
                          "so no input can be the cache")
        if case.get("only_if") == "windows" and not WINDOWS:
            self.skipTest("Windows only")
        if case.get("only_if") == "case_insensitive_fs" and not CASE_INSENSITIVE:
            self.skipTest("a case-sensitive file system")
        if case.get("clean_dir"):
            self.skipTest("not applicable: see ADOPTION.json")
        if ":" in case["out"] and not WINDOWS:
            self.skipTest("a colon in a file name is a stream only on Windows")
        T = self.T
        for d in case.get("dirs", []):
            os.makedirs(os.path.join(T, d), exist_ok=True)
        for f in case.get("files", []):
            os.makedirs(os.path.dirname(os.path.join(T, f)), exist_ok=True)
            with open(os.path.join(T, f), "w", encoding="utf-8", newline="") as fh:
                fh.write("input")
        for link in case.get("links", []):
            src, dst = os.path.join(T, link["from"]), os.path.join(T, link["to"])
            try:
                (os.symlink if link["kind"] == "symlink" else os.link)(dst, src)
            except (OSError, NotImplementedError) as e:
                self.skipTest(f"this system can't make a {link['kind']}: {e}")
        out = T + os.sep + case["out"].replace("/", os.sep)  # as written: trailing dots, a colon, other letter case
        inp = os.path.join(T, case["input"]) if case.get("input") else None
        if option == "--log":
            # the input is read as the local cache, so a log that names it would empty it before it is read
            args = ["lookup", "Debug.Notification", "--quiet", "--log", out]
            args += ["--cache", inp] if inp else ["--no-local"]
        else:
            # build-local reads the sources and writes --cache; the case's input is the sources file
            src = os.path.join(T, "src")
            os.makedirs(src)
            shutil.copyfile(os.path.join(FIXTURES, "SfprFixture.psc"), os.path.join(src, "SfprFixture.psc"))
            args = ["build-local", "--quiet", "--sources", src, "--cache", out]
        code, so, se = self.run_cli(args)
        self.never(code, so, se, case["id"])
        if inp:
            with open(inp, encoding="utf-8", newline="") as f:
                if option == "--log":
                    self.assertEqual(f.read(), "input", "the input was changed")
        if case["expect"] == "write":
            self.assertIn(code, OK + FINDING, so + se)
            self.assertTrue(os.path.isfile(out), "the file was not written")
        else:
            self.assertIn(code, REFUSE, f"expected a refusal, got exit {code}: {so}{se}")
            self.assertIn(option, so + se, "the message doesn't name the option")
            for link in case.get("links", []):
                with open(os.path.join(T, link["to"]), encoding="utf-8") as f:
                    self.assertEqual(f.read(), "input", "written through a link")
    return test


for _c in _load("out-paths.json")["cases"]:
    for _opt in ("--log", "--cache"):
        setattr(OutPathTests, "test_%s_%s" % (_opt.strip("-"), _c["id"].replace("-", "_")),
                _make_out_path_test(_c, _opt))


# ---------------------------------------------------------------- set 2: damaged input files
class DamagedInputTests(Base):
    pass


def _make_input_test(entry, option):
    def test(self):
        self.known(entry["file"])
        self.known("%s@%s" % (entry["file"], option))
        dst = os.path.join(self.T, entry["file"])
        shutil.copyfile(os.path.join(SHARED, "damaged-inputs", entry["file"]), dst)
        with open(dst, "rb") as f:
            before = f.read()
        code, so, se = self.run_cli(["lookup", "Debug.Notification", "--quiet", option, dst],
                                    limit=entry.get("time_limit_s", 10) * 3)
        self.never(code, so, se, entry["file"])
        self.assertLess(self.elapsed, 30, "took too long")
        with open(dst, "rb") as f:
            self.assertEqual(f.read(), before, "the input was changed")
        # Documented answers: the shipped list (--data) is refused with a message naming the file (exit 2); the
        # optional local cache (--cache) is skipped with a warning naming it and the command still answers.
        if option == "--data":
            if entry["answer"] == "refuse":
                self.assertIn(code, REFUSE, so + se)
                self.assertIn(entry["file"], se, "the message doesn't name the file")
            else:
                self.assertIn(code, OK + FINDING + REFUSE, so + se)
        else:
            self.assertIn(code, OK + FINDING, f"exit {code}: {so}{se}")
            if entry["answer"] == "refuse":
                self.assertIn(entry["file"], se, "the warning doesn't name the file")
    return test


for _e in _load("damaged-inputs", "manifest.json")["files"]:
    if _e["kind"] != "json":
        continue  # the tool reads no line lists
    for _opt in ("--data", "--cache"):
        setattr(DamagedInputTests, "test_%s_%s" % (_opt.strip("-"), _e["file"].replace("-", "_").replace(".", "_")),
                _make_input_test(_e, _opt))


# ---------------------------------------------------------------- set 4: text that must not reach the terminal raw
class TerminalTextTests(Base):
    pass


def _make_text_test(case):
    def test(self):
        self.known(case["id"])
        rep = case.get("repeat")
        text = rep["text"] * rep["count"] if rep else case["text"]
        rules = case["rules"]
        if "\x00" in text:
            self.skipTest("a command-line argument can't hold a NUL")
        if len(text) > 8000:
            text = text[:8000]  # a command line is limited; the cut text still tests the escaping
        # The text is planted as the name to look up and as a path to check: the tool prints both back.
        shown = ""
        for args in (["lookup", text, "--no-local", "--quiet"], ["check", os.path.join(self.T, text), "--quiet"]):
            code, so, se = self.run_cli(args)
            self.never(code, so, se, case["id"])
            shown += so + se
            if "bounded_time" in rules:
                self.assertLess(self.elapsed, 20, "took too long")
        if "no_raw" in rules or "one_line" in rules:
            bad = sorted({hex(ord(c)) for c in shown if _bad_char(c)})
            self.assertEqual(bad, [], "raw characters in the output: %s" % bad)
        if "one_line" in rules:
            # a name that holds a line break must not start a line of its own in the output
            import re
            pieces = [x for x in re.split("[\n\r\x0b\x0c\x85\u2028\u2029]", text)[1:] if len(x) >= 3]
            lines = shown.splitlines()
            for piece in pieces:
                self.assertFalse(any(line.startswith(piece) for line in lines),
                                 "a line break in the name started a new line: %r" % piece)
        if "unchanged" in rules:
            self.assertNotIn("\\u", shown, "a normal name was escaped")
    return test


for _c in _load("terminal-text.json")["cases"]:
    setattr(TerminalTextTests, "test_" + _c["id"].replace("-", "_"), _make_text_test(_c))


# ---------------------------------------------------------------- set 5: program lookup and path spellings
class PathsAndProgramsTests(Base):
    def test_lookup_cases_not_applicable(self):
        self.skipTest("not applicable: the tool starts no program and searches no PATH")

    def test_spellings_not_applicable(self):
        self.skipTest("not applicable: the tool compares no two folder spellings")

    def test_unc_path_typed_is_used_as_given(self):
        """u-unc-typed: a path the user types on the command line is used as given (here: reported as not found,
        never refused for being a network path)."""
        self.known("u-unc-typed")
        code, so, se = self.run_cli(["check", "\\\\sfpr-nohost.invalid\\share\\x.psc", "--quiet"], limit=60)
        self.never(code, so, se, "u-unc-typed")
        self.assertIn("sfpr-nohost.invalid", so + se)

    def test_unc_path_read_from_a_file_is_refused(self):
        """u-unc-from-file: the MCP client can name a path in a request (a file the tool reads)."""
        self.known("u-unc-from-file")
        req = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
               {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                   "name": "papyrus_check", "arguments": {"paths": ["\\\\sfpr-nohost.invalid\\share\\x.psc"]}}}]
        t0 = time.time()
        p = subprocess.run([sys.executable, "-I", CLI, "mcp", "--quiet", "--no-local"], cwd=self.T, env=self.env,
                           input=("\n".join(json.dumps(r) for r in req) + "\n").encode(), capture_output=True,
                           timeout=60)
        out = p.stdout.decode("utf-8", "replace")
        self.assertNotIn("Traceback", p.stderr.decode("utf-8", "replace"))
        reply = [json.loads(x) for x in out.splitlines() if x.strip()][-1]
        text = json.dumps(reply)
        self.assertTrue("refus" in text.lower() or "network" in text.lower() or "not allowed" in text.lower()
                        or reply["result"].get("isError"), "the MCP check opened or accepted the network path: " + text)
        self.assertLess(time.time() - t0, 30)


if __name__ == "__main__":
    unittest.main()
