# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests that run the real script: build-local's --cache must not replace the --data file or the --log file, and the
MCP server answers a name it can't encode instead of failing."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "sf_papyrus_ref.py")
FIX = os.path.join(ROOT, "tests", "fixtures")


def cli(*args, stdin=b""):
    return subprocess.run([sys.executable, "-I", SCRIPT, *args], input=stdin, capture_output=True, timeout=60)


class CacheGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = os.path.join(self.tmp.name, "src")
        os.makedirs(self.src)
        shutil.copyfile(os.path.join(FIX, "SfprFixture.psc"), os.path.join(self.src, "SfprFixture.psc"))

    def test_cache_may_not_be_the_data_file(self):
        data = os.path.join(self.tmp.name, "names.json")
        shutil.copyfile(os.path.join(ROOT, "data", "official-names.json"), data)
        with open(data, "rb") as f:
            before = f.read()
        p = cli("build-local", "--quiet", "--sources", self.src, "--data", data, "--cache", data)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(b"--cache", p.stderr)
        with open(data, "rb") as f:
            self.assertEqual(f.read(), before, "the name list was replaced")

    def test_cache_may_not_be_the_log_file(self):
        both = os.path.join(self.tmp.name, "same.txt")
        p = cli("build-local", "--quiet", "--sources", self.src, "--log", both, "--cache", both)
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn(b"--cache", p.stderr)


class McpUnencodableName(unittest.TestCase):
    def test_lone_surrogate_name_gets_a_normal_reply(self):
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "papyrus_lookup", "arguments": {"name": "Debug.Foo\ud800"}}}
        line = (json.dumps(msg) + "\n").encode("ascii")  # json.dumps writes the surrogate as the escape \ud800
        p = cli("mcp", "--quiet", "--no-local", stdin=line)
        self.assertEqual(p.returncode, 0, p.stderr)
        reply = json.loads(p.stdout.decode("utf-8").splitlines()[0])
        self.assertNotIn("error", reply, reply)
        self.assertFalse(reply["result"]["structuredContent"]["found"])
        self.assertNotIn(b"Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
