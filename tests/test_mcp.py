# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Tests for the MCP server mode: runs the real script as a child process and talks JSON-RPC to it."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "sf_papyrus_ref.py")
FIX = os.path.join(ROOT, "tests", "fixtures")
spec = importlib.util.spec_from_file_location("test_forms", os.path.join(ROOT, "tests", "test_forms.py"))
forms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(forms)


def session(*messages):
    lines = "".join(json.dumps(m) + "\n" for m in messages) + "not json\n"
    p = subprocess.run([sys.executable, "-I", SCRIPT, "mcp", "--quiet", "--no-local"], input=lines.encode("utf-8"),
                       capture_output=True, timeout=60)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace")
    return [json.loads(x) for x in p.stdout.decode("utf-8").splitlines() if x.strip()]


class Mcp(unittest.TestCase):
    def test_session(self):
        out = session(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "papyrus_lookup", "arguments": {"name": "Debug.Notification"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
             "params": {"name": "papyrus_lookup", "arguments": {"name": "Debug.MakeItSo"}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
             "params": {"name": "papyrus_check",
                        "arguments": {"paths": [os.path.join(FIX, "SfprFixture.pex")], "allow": ["Debug.Trace"]}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 7, "method": "resources/list"},
            {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": ["x"]},
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
             "params": {"name": "papyrus_check",
                        "arguments": {"paths": [os.path.join(FIX, "SfprFixture.pex")], "allow": "Debug.Trace"}}},
        )
        by_id = {m.get("id"): m for m in out}
        self.assertEqual(by_id[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "sf-papyrus-ref")
        self.assertEqual({t["name"] for t in by_id[2]["result"]["tools"]},
                         {"papyrus_lookup", "papyrus_script", "papyrus_list_flag", "papyrus_check",
                          "papyrus_callers"})
        hit = by_id[3]["result"]["structuredContent"]
        self.assertTrue(hit["found"])
        self.assertEqual(hit["matches"][0]["flags"], ["debugonly"])
        miss = by_id[4]["result"]
        self.assertFalse(miss["isError"])
        self.assertFalse(miss["structuredContent"]["found"])
        want = {"Debug.Notification", "Utility.Wait", "Game.Warning", "Debug.MessageBox"}
        calls = {f["call"] for f in by_id[5]["result"]["structuredContent"]["findings"]}
        self.assertEqual(calls, want)
        self.assertTrue(by_id[6]["result"]["isError"])
        self.assertEqual(by_id[7]["error"]["code"], -32601)
        self.assertEqual(by_id[8]["error"]["code"], -32602)  # params that are not an object: the server goes on
        calls = {f["call"] for f in by_id[9]["result"]["structuredContent"]["findings"]}
        self.assertEqual(calls, want)  # allow given as one string, not split into letters
        self.assertEqual(by_id[None]["error"]["code"], -32700)  # the "not json" line
        self.assertEqual(len(out), 10)  # the notification got no reply

    def test_a_path_that_cannot_be_one(self):
        """A path with a null byte is an error of its own, and the other path is still checked."""
        out = session({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "papyrus_check", "arguments": {
            "paths": ["a\0b.psc", os.path.join(FIX, "SfprOptions.psc")]}}})
        got = out[0]["result"]["structuredContent"]
        self.assertEqual((got["errors"], got["exit_code"]), (["a\0b.psc: not found"], 2))
        self.assertEqual([x["rule"] for x in got["findings"]], ["repeat-registration"])

    def test_callers_and_check_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, lib, data = (os.path.join(tmp, x) for x in ("sources", "library", "data"))
            user = os.path.join(tmp, "SfprUser.psc")
            files = {
                os.path.join(src, "SfprRoles.psc"): "Scriptname SfprRoles extends Quest\nFunction SetReady()\n"
                                                    "EndFunction\nFunction Go()\n  SetReady() ; private words\n"
                                                    "  SetReady()\n  SetReady()\nEndFunction\n",
                os.path.join(lib, "SfprLib.psc"): "Scriptname SfprLib Native Hidden\n"
                                                  "Function Plain() native global\n",
                user: "Scriptname SfprUser extends Quest\nFunction Go()\n  SfprLib.Gone()\n"
                      "  Game.GetFormFromFile(0x999, \"SfprBase.esm\")\nEndFunction\n",
            }
            for path, content in files.items():
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
            os.makedirs(data)
            with open(os.path.join(data, "SfprBase.esm"), "wb") as f:
                f.write(forms.PLUGINS["SfprBase.esm"])

            def call(n, tool, **arguments):
                return {"jsonrpc": "2.0", "id": n, "method": "tools/call",
                        "params": {"name": tool, "arguments": arguments}}

            out = session(
                call(1, "papyrus_callers", name="SfprRoles.SetReady", sources=src),
                call(2, "papyrus_callers", name="SetReady", sources=src, limit=2),
                call(3, "papyrus_callers", sources=src),
                call(4, "papyrus_callers", name="SetReady", sources=src, limit=0),
                call(5, "papyrus_check", paths=[user]),
                call(6, "papyrus_check", paths=[user], library=lib, forms_data=data),
                call(7, "papyrus_check", paths=[user], library=os.path.join(tmp, "absent")),
                call(8, "papyrus_check", paths=[user], forms_data=os.path.join(tmp, "absent")),
            )
        got = {m.get("id"): m["result"] for m in out if m.get("id") is not None}
        doc = {n: r["structuredContent"] for n, r in got.items()}
        self.assertEqual((doc[1]["count"], doc[1]["left_out"], len(doc[1]["results"])), (3, 0, 3))
        self.assertEqual((doc[2]["count"], doc[2]["left_out"], [x["line"] for x in doc[2]["results"]]), (3, 1, [5, 6]))
        self.assertNotIn("private words", json.dumps(doc[1]))
        self.assertTrue(got[3]["isError"])
        self.assertTrue(got[4]["isError"])
        self.assertEqual(doc[5]["findings"], [])
        self.assertNotIn("library_calls", doc[5])
        self.assertNotIn("forms_looked_up", doc[5])
        self.assertEqual(doc[6]["library_calls"], 1)
        self.assertEqual(len(doc[6]["forms_looked_up"]), 1)
        self.assertEqual({x["line"] for x in doc[6]["findings"]}, {3, 4})
        self.assertTrue(got[7]["isError"])
        self.assertTrue(got[8]["isError"])


if __name__ == "__main__":
    unittest.main()
