# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Offline Papyrus reference for Starfield: look up a function or event by name and see its official flags.

  python -I sf_papyrus_ref.py lookup <Name | Script.Name>     where a name lives, its flags, its official page
  python -I sf_papyrus_ref.py script <Script>                 every function and event on one script
  python -I sf_papyrus_ref.py list --flag <flag> [--script X] every entry with a flag
  python -I sf_papyrus_ref.py data                            which wiki revision the shipped list comes from
  python -I sf_papyrus_ref.py build-local [--sources <path>]  read YOUR Creation Kit's script sources into a
                                                               local cache: signatures and parent scripts
  python -I sf_papyrus_ref.py diff                            the official list against your sources
  python -I sf_papyrus_ref.py html [--out <folder>]           a browsable website of YOUR Creation Kit's scripts
                                                               (keep it on your PC or home network)
  python -I sf_papyrus_ref.py compare <files or folders>      .psc files against your Creation Kit's sources:
                                                               identical, changed or not from the CK
  python -I sf_papyrus_ref.py check <files or folders>        BetaOnly, DebugOnly and Latent-in-a-loop calls in
                                                               .psc or .pex scripts, and option changes
                                                               registered at every load
  python -I sf_papyrus_ref.py callers <Name | Script.Name>    what calls a function in YOUR Creation Kit's sources
  python -I sf_papyrus_ref.py callers --quest <EditorID>      the scripts there that use a quest, and what they do

Flags: latent, nondelayed, debugonly, betaonly, invsafe (Latent, Non-delayed, DebugOnly, BetaOnly, Inventory-safe).

Options (after the command): --json (machine-readable output), --quiet (no byline), --verbose (log to stderr),
--log <file> (log to a file), --data <file> (another official-names.json), --cache <file> (the local cache;
default %LOCALAPPDATA%\\sf-papyrus-ref\\local.json, or ~/.cache/sf-papyrus-ref/local.json), --no-local.
check also takes --allow Script.Name (never report it), --creations (DebugOnly is an error, except the Debug logging and on-screen calls such as Debug.Trace, Debug.TraceUser, Debug.Notification and Debug.MessageBox) and --strict.
check --library <folder> also holds your calls against one version of another author's script library (its .psc or
.pex files): a missing function or other parameters is an error. It compares argument counts and names, not types.
check --forms --data <folder> also looks up each constant ID given to Game.GetFormFromFile in the plugin it names, in
the game's Data folder: an ID that isn't there, is deleted, or can't be the type it is cast to is an error. It also
lists the script names given to CastAs that no known script has (no error).
callers also takes --sources <folder or zip> and --show-source (print each source line too).

The shipped list holds names, flags and links to the official Creation Kit wiki only. It never guesses: a name
that is not in the list is reported as not found, with near matches. Signatures come only from your own sources.
Exit codes: lookup and script 0 found, 1 not found; list and callers 0 matched, 1 none; check 0 no errors (warnings are printed), 1 errors found;
compare 0 all identical, 1 some changed or not from the CK;
2 bad arguments, an unreadable data file or script, or no sources found.
It only reads files. It writes only the local cache (build-local), the site folder (html) and the --log file.
"""
import argparse
import collections
import datetime
import difflib
import importlib.util
import itertools
import json
import logging
import os
import re
import sys
import unicodedata
import zipfile

VERSION = "0.5.0"
AUTHOR = "Richard Bejtlich"
LICENSE = "MIT"
URL = "https://github.com/taosecurity/sf-papyrus-ref"
BYLINE = f"sf-papyrus-ref {VERSION} by {AUTHOR} - {LICENSE} - {URL}"
FLAGS = {"latent": "Latent", "nondelayed": "Non-delayed", "debugonly": "DebugOnly", "betaonly": "BetaOnly",
         "invsafe": "Inventory-safe"}
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA = os.path.join(HERE, "data", "official-names.json")
NOT_FOUND_HINT = ("Not in the official list. It may be a script extender (SFSE) function, a function from "
                  "another mod's script, or a made-up name. The Papyrus compiler is the final judge.")

log = logging.getLogger("sf-papyrus-ref")


def _load(name):
    """A module from this script's folder (python -I leaves that folder off the import path)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pexread = _load("pexread")
pscread = _load("pscread")
pluginread = _load("pluginread")
htmlsite = _load("htmlsite")


def safe_text(text):
    """text with every control, line-separator and invisible format character (an escape code, a bidi mark, a
    zero-width space, U+2028) written as a visible \\uXXXX escape. Line breaks and tabs stay, so the layout is kept.
    The escapes are valid inside a JSON string too. Names from a script, a path or the command line reach the
    terminal only through this."""
    if text.isascii() and text.isprintable():
        return text
    out = []
    for ch in text:
        if ch not in "\n\r\t" and unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
            n = ord(ch)
            if n > 0xFFFF:
                n -= 0x10000
                out.append("\\u%04x\\u%04x" % (0xD800 + (n >> 10), 0xDC00 + (n & 0x3FF)))
            else:
                out.append("\\u%04x" % n)
        else:
            out.append(ch)
    return "".join(out)


def one_line(text):
    """safe_text, with line breaks escaped too: a name that holds a line break can't fake a line of output."""
    return safe_text(str(text)).replace("\n", "\\u000a").replace("\r", "\\u000d")


class SafeStream:
    """Wraps stdout or stderr: everything written goes through safe_text."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        return self._stream.write(safe_text(text).replace("\r", "\\u000d"))

    def __getattr__(self, name):
        return getattr(self._stream, name)


class DataError(Exception):
    pass


# ------------------------------------------------------------------ the local cache (the user's own sources)

def default_cache():
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    base = base or os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "sf-papyrus-ref", "local.json")


def steam_libraries():
    """Steam library folders that may hold Starfield (the default one plus those in libraryfolders.vdf)."""
    roots = []
    if os.name == "nt":
        for env in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(env):
                roots.append(os.path.join(os.environ[env], "Steam"))
    else:
        home = os.path.expanduser("~")
        roots += [os.path.join(home, ".steam", "steam"), os.path.join(home, ".local", "share", "Steam")]
    libs = []
    for root in roots:
        libs.append(root)
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, encoding="utf-8", errors="replace") as f:
                libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
    seen, out = set(), []
    for lib in libs:
        key = os.path.normcase(os.path.abspath(lib))
        if key not in seen:
            seen.add(key)
            out.append(lib)
    return out


def find_sources():
    """Where the Creation Kit's script sources are, or None. Tries Tools\\ContentResources.zip, then an
    extracted Data\\Scripts\\Source that holds the base game's Debug.psc."""
    tried = []
    for lib in steam_libraries():
        game = os.path.join(lib, "steamapps", "common", "Starfield")
        for cand in (os.path.join(game, "Tools", "ContentResources.zip"),
                     os.path.join(game, "Data", "Scripts", "Source")):
            tried.append(cand)
            if cand.endswith(".zip") and os.path.isfile(cand):
                return cand, tried
            if os.path.isfile(os.path.join(cand, "Debug.psc")):
                return cand, tried
    return None, tried


def iter_sources(path, include_fragments=False):
    """(relative name, text) for every .psc in a folder or a zip. Fragments are left out unless asked for. A zip that
    can't be read, whatever the reason, raises BadZipFile or OSError."""
    def keep(rel):
        parts = [p.lower() for p in rel.replace("\\", "/").split("/")]
        return rel.lower().endswith(".psc") and (include_fragments or "fragments" not in parts)
    if os.path.isfile(path) and path.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path) as z:
                for n in sorted(z.namelist()):
                    if keep(n):
                        yield n, z.read(n).decode("utf-8-sig", "replace")
        except (OSError, zipfile.BadZipFile):
            raise
        except Exception as e:  # a password, damaged data and an unknown way of packing each raise another type
            raise zipfile.BadZipFile(str(e)) from e
        return
    for dirpath, dirs, files in os.walk(path):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, path)
            if keep(rel):
                with open(full, encoding="utf-8-sig", errors="replace") as fh:
                    yield rel, fh.read()


def read_scripts(sources, broken):
    """{lowercase script name: its declarations and file} for (relative name, text) pairs. broken gets a line for each
    script that could be read in part only."""
    scripts = {}
    for rel, text in sources:
        why = pscread.unreadable(text)
        if why:
            broken.append(f"{rel}:{why}")
        d = pscread.read_declarations(text)
        if not d["name"]:
            log.debug("Skipped %s: no Scriptname line", rel)
            continue
        key = d["name"].lower()
        if key in scripts:
            log.debug("Skipped %s: %s was already read from %s", rel, d["name"], scripts[key]["file"])
            continue
        d["file"] = rel.replace("\\", "/")
        scripts[key] = d
    return scripts


def build_cache(path, include_fragments=False):
    broken = []
    scripts = read_scripts(iter_sources(path, include_fragments), broken)
    for x in broken:
        log.warning("%s", x)
    return {"format": 1, "kind": "sf-papyrus-ref local cache",
            "note": "Read from your own Creation Kit script sources. Keep it on this machine; do not share it.",
            "sources": os.path.abspath(path), "built": datetime.datetime.now().isoformat(timespec="seconds"),
            "tool_version": VERSION, "scripts": scripts}


class Local:
    """The per-user cache built by build-local, or an empty stand-in when there is none."""

    def __init__(self, path, use=True):
        self.path, self.scripts, self.doc = path, {}, None
        if not use or not path or not os.path.isfile(path):
            log.debug("No local cache in use (%s)", path)
            return
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            if not isinstance(doc, dict) or not isinstance(doc.get("scripts", {}), dict):
                raise ValueError("it is not a local cache from build-local")
            self.doc = doc
            self.scripts = doc.get("scripts", {})
            log.debug("Read local cache %s: %d scripts from %s", path, len(self.scripts), self.doc.get("sources"))
        except (OSError, ValueError, RecursionError) as e:  # a file nested too deep raises RecursionError
            log.warning("Local cache %s could not be read (%s); run build-local again.", path, e)

    def member(self, script, name):
        s = self.scripts.get(script.lower())
        if s:
            for m in s["members"]:
                if m["name"].lower() == name.lower():
                    return m
        return None

    def function(self, script, name):
        """The script's function or event of that name. A struct can have the same name, and can't be called."""
        s = self.scripts.get(script.lower())
        return next((m for m in s["members"] if m["name"].lower() == name.lower() and m["kind"] != "struct"),
                    None) if s else None

    def chain(self, script):
        """The script and its parents, as far as the cache knows them."""
        out, seen = [], set()
        s = script
        while s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
            d = self.scripts.get(s.lower())
            s = d["extends"] if d else ""
        return out


class Ref:
    """The shipped name list, indexed for lookups."""

    def __init__(self, path=DEFAULT_DATA):
        self.path = path
        if os.path.isdir(path):
            raise DataError(f"{path} is a folder, but --data takes a name list file here. To look up GetFormFromFile IDs "
                            "in a folder of plugins, use check and add --forms.")
        try:
            with open(path, encoding="utf-8") as f:
                self.doc = json.load(f)
        except FileNotFoundError:
            raise DataError(f"{path} is missing. Reinstall sf-papyrus-ref, or pass --data <official-names.json>.")
        except (OSError, ValueError, RecursionError) as e:
            raise DataError(f"{path} could not be read ({e}). Reinstall sf-papyrus-ref, or pass --data <file>.")
        if not isinstance(self.doc, dict) or self.doc.get("format") != 1 or not isinstance(self.doc.get("entries"), list):
            raise DataError(f"{path} is not an sf-papyrus-ref name list (format 1).")
        self.entries = self.doc["entries"]
        self.scripts = {s.lower(): s for s in self.doc.get("scripts", [])}
        self.by_name = {}
        for e in self.entries:
            self.by_name.setdefault(e["name"].lower(), []).append(e)
        log.debug("Read %d entries on %d scripts from %s (wiki revision %s)", len(self.entries), len(self.scripts),
                  path, self.doc.get("wiki_revision"))

    def script_name(self, name):
        return self.scripts.get(name.lower())

    def lookup(self, query):
        """Entries for 'Name' (any script) or 'Script.Name'. Case does not matter, as in Papyrus."""
        q = query.strip()
        if "." in q:
            script, _, name = q.rpartition(".")
            hits = [e for e in self.by_name.get(name.lower(), []) if e["script"].lower() == script.lower()]
            log.debug("lookup %s: %d match(es) on script %s", q, len(hits), script)
            return hits
        hits = self.by_name.get(q.lower(), [])
        log.debug("lookup %s: %d match(es)", q, len(hits))
        return hits

    def near(self, query, n=5):
        q = query.strip()
        if "." in q:
            script, _, name = q.rpartition(".")
            s = self.script_name(script)
            if s:
                pool = [e["name"] for e in self.entries if e["script"] == s]
                return [f"{s}.{m}" for m in difflib.get_close_matches(name, pool, n=n, cutoff=0.6)]
            q = name
        low = {e["name"].lower(): e["name"] for e in self.entries}
        return [low[m] for m in difflib.get_close_matches(q.lower(), list(low), n=n, cutoff=0.6)]

    def of_script(self, script):
        s = self.script_name(script)
        return s, [e for e in self.entries if e["script"] == s] if s else []

    def with_flag(self, flag, script=None):
        s = self.script_name(script) if script else None
        return [e for e in self.entries if flag in e["flags"] and (not script or e["script"] == s)]


def flag_text(e):
    return ", ".join(FLAGS[f] for f in e["flags"]) or "none"


def meta(ref):
    return {"tool": "sf-papyrus-ref", "version": VERSION, "author": AUTHOR, "license": LICENSE, "url": URL,
            "wiki_revision": ref.doc.get("wiki_revision"), "data_built": ref.doc.get("built")}


def out_json(obj):
    sys.stdout.write(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def local_only(local, query):
    """Members found only in the user's own sources (scripts or names the official list does not have)."""
    q = query.strip()
    script, _, name = q.rpartition(".") if "." in q else ("", "", q)
    out = []
    for key, s in local.scripts.items():
        if script and key != script.lower():
            continue
        for m in s["members"]:
            if m["name"].lower() == name.lower():
                out.append({"script": s["name"], "name": m["name"], "kind": m["kind"], "signature": m["sig"],
                            "source_flags": sorted(effective_source_flags(s, m) & {"debugonly", "betaonly"}),
                            "file": s.get("file", "")})
    return out


def inherited(ref, local, query):
    """For Script.Name not on Script itself: (entries on the nearest parent that has it, that parent's name)."""
    if "." not in query:
        return [], ""
    script, _, name = query.strip().rpartition(".")
    for parent in local.chain(script)[1:]:
        hits = ref.lookup(f"{parent}.{name}")
        if hits:
            return hits, parent
        m = local.member(parent, name)
        if m:
            s = local.scripts[parent.lower()]
            return [{"script": s["name"], "name": m["name"], "kind": m["kind"], "flags": [], "wiki": "",
                     "source_flags": sorted(effective_source_flags(s, m) & {"debugonly", "betaonly"})}], parent
    return [], ""


def cmd_lookup(ref, a):
    local = a.local
    hits = [dict(e) for e in ref.lookup(a.name)]
    via = ""
    if not hits:
        found, via = inherited(ref, local, a.name)
        hits = [dict(e, inherited_by=a.name.strip().rpartition(".")[0]) for e in found]
    elsewhere = []
    if not hits and "." in a.name:
        elsewhere = sorted({e["script"] for e in ref.lookup(a.name.strip().rpartition(".")[2])})
    for e in hits:
        m = local.member(e["script"], e["name"])
        if m:
            e["signature"] = m["sig"]
    official = {(e["script"].lower(), e["name"].lower()) for e in hits}
    extra = [x for x in local_only(local, a.name) if (x["script"].lower(), x["name"].lower()) not in official]
    found = bool(hits or extra)
    near = [] if found else ref.near(a.name)
    note = ""
    if not found:
        note = NOT_FOUND_HINT
        if elsewhere:
            note = (f"Not declared on {a.name.strip().rpartition('.')[0]} in the official list, but these scripts "
                    f"have it: {', '.join(elsewhere)}. If the script extends one of them, it inherits it."
                    + ("" if local.doc else " Run build-local so lookups follow parent scripts."))
    if a.json:
        out_json({**meta(ref), "query": a.name, "found": found, "inherited_from": via or None, "matches": hits,
                  "local_only": extra, "on_other_scripts": elsewhere, "near": near,
                  "local_cache": local.path if local.doc else None, "note": note})
        return 0 if found else 1
    if not found:
        print(f"{one_line(a.name)}: {one_line(note)}")
        if near and not elsewhere:
            print("Did you mean: " + ", ".join(near))
        return 1
    if via:
        print(f"{one_line(a.name)} is inherited from {via}:")
    for e in hits:
        print(f"{e['script']}.{e['name']}  ({e['kind']})")
        if e.get("signature"):
            print(f"  Signature (your sources): {e['signature']}")
        if e.get("wiki"):
            print(f"  Flags: {flag_text(e)}")
            print(f"  Official page: {e['wiki']}")
        elif e.get("origin") == "sources":
            print(f"  Flags: {flag_text(e)}")
            print("  The official wiki has no page for this name; it is defined in the Creation Kit's script sources.")
        else:
            print("  Not on the official list; found in your sources"
                  + (f" (marked {', '.join(FLAGS[f] for f in e['source_flags'])})" if e.get("source_flags") else ""))
    for x in extra:
        print(f"{x['script']}.{x['name']}  ({x['kind']}, in your sources only: {x['file']})")
        print(f"  Signature (your sources): {x['signature']}")
    if hits and not local.doc:
        print("Run 'sf-papyrus-ref build-local' once to see signatures from your own Creation Kit sources.")
    if len(hits) > 1:
        print(f"{len(hits)} scripts have a {hits[0]['kind'] if len({h['kind'] for h in hits}) == 1 else 'member'} "
              f"named {hits[0]['name']}; use Script.Name to pick one.")
    return 0


def cmd_script(ref, a):
    s, items = ref.of_script(a.script)
    ls = a.local.scripts.get(a.script.lower())
    if not s and ls:
        if a.json:
            out_json({**meta(ref), "script": ls["name"], "found": True, "official": False, "extends": ls["extends"],
                      "file": ls.get("file"), "entries": ls["members"]})
            return 0
        print(f"{ls['name']} (in your sources only: {ls.get('file')})"
              + (f", extends {ls['extends']}" if ls["extends"] else ""))
        for m in ls["members"]:
            print(f"  {m['sig']}")
        return 0
    if s and ls:
        items = [dict(e, signature=(a.local.member(s, e["name"]) or {}).get("sig", "")) for e in items]
    if a.json:
        out_json({**meta(ref), "script": s or a.script, "found": bool(s), "entries": items,
                  "near": [] if s else difflib.get_close_matches(a.script, list(ref.scripts.values()), n=5)})
        return 0 if s else 1
    if not s:
        near = difflib.get_close_matches(a.script, list(ref.scripts.values()), n=5)
        print(f"{one_line(a.script)}: no script by that name in the official list."
              + (" Did you mean: " + ", ".join(near) if near else ""))
        return 1
    if not items:
        print(f"{s}: the official wiki has a page for this script but lists no functions or events on it.")
        return 0
    for kind, head in (("function", "Functions"), ("event", "Events"), ("struct", "Structs")):
        group = [e for e in items if e["kind"] == kind]
        if group:
            print(f"{s} - {head} ({len(group)})")
            for e in group:
                print(f"  {e.get('signature') or e['name']}" + (f"  [{flag_text(e)}]" if e["flags"] else ""))
    if ls and ls["extends"]:
        print(f"{s} extends {ls['extends']} (from your sources).")
    return 0


def cmd_list(ref, a):
    if a.script and not ref.script_name(a.script):
        print(f"{one_line(a.script)}: no script by that name in the official list.", file=sys.stderr)
        return 2
    items = ref.with_flag(a.flag, a.script)
    if a.json:
        out_json({**meta(ref), "flag": a.flag, "script": a.script, "count": len(items), "entries": items})
    else:
        for e in items:
            print(f"{e['script']}.{e['name']}  ({e['kind']})")
        print(f"{len(items)} entries flagged {FLAGS[a.flag]}" + (f" on {ref.script_name(a.script)}" if a.script else "")
              + ".")
    return 0 if items else 1


def cmd_data(ref, a):
    d = ref.doc
    if a.json:
        out_json({**meta(ref), "file": ref.path, "counts": d.get("counts"), "source": d.get("source")})
        return 0
    c = d.get("counts", {})
    print(f"Data file: {ref.path}")
    print(f"The list comes from official wiki revision {d.get('wiki_revision')} and was built on {d.get('built')}.")
    print(f"It holds {c.get('scripts')} scripts, {c.get('functions')} functions, {c.get('events')} events and "
          f"{c.get('structs', 0)} structs.")
    print("Flags: " + ", ".join(f"{FLAGS[f]} {c.get(f)}" for f in FLAGS))
    print(d.get("source", ""))
    return 0


def cmd_build_local(ref, a):
    path = a.sources
    if not path:
        path, tried = find_sources()
        if not path:
            print("Error: no Creation Kit script sources found. Looked in:\n  " + "\n  ".join(tried)
                  + "\nInstall the Creation Kit from Steam, or pass --sources <folder or ContentResources.zip>.",
                  file=sys.stderr)
            return 2
    if not os.path.exists(path):
        print(f"Error: {path} does not exist. Pass --sources <folder or ContentResources.zip>.", file=sys.stderr)
        return 2
    log.info("Reading script sources from %s", path)
    try:
        doc = build_cache(path, a.include_fragments)
    except (OSError, zipfile.BadZipFile) as e:
        print(f"Error: could not read {path} ({e}).", file=sys.stderr)
        return 2
    if not doc["scripts"]:
        print(f"Error: no .psc scripts in {path}. Pass the folder that holds Debug.psc, or ContentResources.zip.",
              file=sys.stderr)
        return 2
    why = out_problem(a.cache, run_inputs(a) + [path, a.log])  # the data file, the sources and the open log are not ours to replace
    if why:
        print(f"Error: --cache {a.cache} {why}. Pass --cache <a .json file in a folder you can write to>.",
              file=sys.stderr)
        return 2
    tmp = a.cache + ".tmp"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(a.cache)), exist_ok=True)
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(doc, f, ensure_ascii=False)
        os.replace(tmp, a.cache)
    except OSError as e:
        print(f"Error: could not write the local cache {a.cache} ({e.strerror or e}). "
              "Pass --cache <a file in a folder you can write to>.", file=sys.stderr)
        return 2
    n_members = sum(len(s["members"]) for s in doc["scripts"].values())
    official = sum(1 for s in ref.scripts if s in doc["scripts"])
    if a.json:
        out_json({**meta(ref), "cache": a.cache, "sources": doc["sources"], "scripts": len(doc["scripts"]),
                  "members": n_members, "official_scripts_found": official})
    else:
        print(f"It read {len(doc['scripts'])} scripts ({n_members} functions, events and structs) from {path}.")
        print(f"{official} of the {len(ref.scripts)} scripts on the official list are among them.")
        print(f"It saved the local cache to {a.cache}. The cache stays on this machine, so never share it.")
    return 0


def effective_source_flags(s, m):
    return set(m["flags"]) | ({"debugonly", "betaonly"} & set(s["flags"]))


def cmd_diff(ref, a):
    local = a.local
    if not local.doc:
        print(f"Error: no local cache at {local.path}. Run 'sf-papyrus-ref build-local' first.", file=sys.stderr)
        return 2
    missing_scripts = sorted(name for low, name in ref.scripts.items() if low not in local.scripts)
    only_wiki, only_src, flag_diffs = [], [], []
    for low, sname in sorted(ref.scripts.items()):
        s = local.scripts.get(low)
        if not s:
            continue
        wiki = {e["name"].lower(): e for e in ref.entries if e["script"] == sname and e.get("origin") != "sources"}
        src = {m["name"].lower(): m for m in s["members"]}
        only_wiki += [f"{sname}.{wiki[k]['name']}" for k in sorted(wiki.keys() - src.keys())]
        only_src += [f"{sname}.{src[k]['name']}" for k in sorted(src.keys() - wiki.keys())]
        for k in sorted(wiki.keys() & src.keys()):
            wf = set(wiki[k]["flags"]) & {"debugonly", "betaonly"}
            sf = effective_source_flags(s, src[k]) & {"debugonly", "betaonly"}
            if wf != sf:
                flag_diffs.append({"name": f"{sname}.{wiki[k]['name']}", "wiki": sorted(wf), "sources": sorted(sf)})
    counts = {}
    for f in ("debugonly", "betaonly"):
        counts[f] = {"wiki": sum(f in e["flags"] for e in ref.entries if e.get("origin") != "sources"),
                     "sources_keyword": sum(f in m["flags"] for low in ref.scripts if low in local.scripts
                                            for m in local.scripts[low]["members"]),
                     "sources_with_script_flag": sum(f in effective_source_flags(local.scripts[low], m)
                                                     for low in ref.scripts if low in local.scripts
                                                     for m in local.scripts[low]["members"])}
    if a.json:
        out_json({**meta(ref), "cache": local.path, "scripts_missing_from_sources": missing_scripts,
                  "only_on_wiki": only_wiki, "only_in_sources": only_src, "flag_differences": flag_diffs,
                  "flag_counts": counts})
        return 0
    print(f"This compares the official list (wiki revision {ref.doc.get('wiki_revision')}) with your sources in "
          f"{local.doc.get('sources')}.")
    print(f"Scripts on the official list but not in your sources: {len(missing_scripts)}"
          + (": " + ", ".join(missing_scripts) if missing_scripts else ""))
    for title, items in (("Names on the wiki but not in your sources", only_wiki),
                         ("Names in your sources but not on the wiki", only_src)):
        print(f"{title}: {len(items)}")
        for x in items if a.all else items[:40]:
            print(f"  {x}")
        if not a.all and len(items) > 40:
            print(f"  ... {len(items) - 40} more (use --all or --json)")
    print(f"DebugOnly or BetaOnly marked differently: {len(flag_diffs)}")
    for d in flag_diffs:
        print(f"  {d['name']}: wiki {', '.join(d['wiki']) or 'none'}; sources {', '.join(d['sources']) or 'none'}")
    for f, c in counts.items():
        print(f"{FLAGS[f]}: wiki {c['wiki']}; sources {c['sources_keyword']} by the function keyword, "
              f"{c['sources_with_script_flag']} counting a script-wide {FLAGS[f]}.")
    return 0


# ------------------------------------------------------------------ html and compare (read the sources themselves)

SITE_MARK = ".sf-papyrus-ref-site"
# The whole name, then a space or the line's end: odd text after it must not turn a named script into a
# file-name match, and a broken name (Foo.Bar, Foo:) must not match a shorter one.
SCRIPTNAME_START = re.compile(rf"(?i)^\s*scriptname\s+((?:{pscread.IDENT}:)*{pscread.IDENT})(?=\s|$)")
# A Scriptname line SCRIPTNAME_START can't read: the word alone, "Scriptname:Foo", or the word, a space and
# something that is not an assignment. "ScriptName = 1", "ScriptName += 1", "ScriptName.X = 1",
# "ScriptName[0]" and "ScriptName()" are statements about a variable of that name, not Scriptname lines.
SCRIPTNAME_BROKEN = re.compile(r"(?i)^\s*scriptname(?:\s*$|\s*:|\s+(?![+\-*/%]?=))")
UNREADABLE = object()  # what script_name returns for a Scriptname line it can't read


def script_name(text):
    """The name on the script's Scriptname line, ignoring comments (so a commented-out line never counts).
    "" when there is none; UNREADABLE when the line is there but broken (never match such a file by name)."""
    for _, line in pscread.clean(text):
        m = SCRIPTNAME_START.match(line)
        if m:
            return m.group(1)
        if SCRIPTNAME_BROKEN.match(line):
            return UNREADABLE
    return ""


def default_site():
    return os.path.join(os.path.dirname(default_cache()), "site")


def sources_or_error(given):
    """(path, None) or (None, exit code) after printing the reason."""
    path = given
    if not path:
        path, tried = find_sources()
        if not path:
            print("Error: no Creation Kit script sources found. Looked in:\n  " + "\n  ".join(tried)
                  + "\nInstall the Creation Kit from Steam, or pass --sources <folder or ContentResources.zip>.",
                  file=sys.stderr)
            return None, 2
    if not os.path.exists(path):
        print(f"Error: {path} does not exist. Pass --sources <folder or ContentResources.zip>.", file=sys.stderr)
        return None, 2
    return path, None


def html_command(a):
    """The html command line as the user gave it (the options that change the site), for the site to show."""
    def q(p):
        # Quote anything beyond plain path characters; a trailing backslash would escape the closing quote.
        p = p.rstrip("\\/") or p
        return p if re.fullmatch(r"[A-Za-z0-9_.:\\/-]+", p) else f'"{p}"'
    parts = ["sf-papyrus-ref html"]
    if a.include_fragments:
        parts.append("--include-fragments")
    if a.sources:
        parts.append("--sources " + q(a.sources))
    if os.path.abspath(a.out) != os.path.abspath(default_site()):
        parts.append("--out " + q(a.out))
    return " ".join(parts)


def cmd_html(ref, a):
    path, code = sources_or_error(a.sources)
    if not path:
        return code
    out = os.path.abspath(a.out)
    if os.path.isdir(out) and os.listdir(out) and not os.path.isfile(os.path.join(out, SITE_MARK)):
        print(f"Error: {out} already holds files that this command did not write. Pass --out <an empty or new "
              "folder>, so nothing of yours is overwritten.", file=sys.stderr)
        return 2
    official = {(e["script"].lower(), e["name"].lower()): e for e in ref.entries}
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    log.info("Reading script sources from %s (fragments %s)", path, "included" if a.include_fragments else "left out")
    try:
        os.makedirs(out, exist_ok=True)
        counts = htmlsite.build(pscread, iter_sources(path, a.include_fragments), path, out, official, stamp, log,
                                os.path.join(HERE, "site-assets"), a.include_fragments,
                                {"version": VERSION, "command": html_command(a)})
    except (OSError, zipfile.BadZipFile) as e:
        print(f"Error: could not build the site ({e}). Check that {path} is readable and that you can write to "
              f"{out}, or pass --out <another folder>.", file=sys.stderr)
        return 2
    if not counts:
        print(f"Error: no .psc scripts in {path}. Pass the folder that holds Debug.psc, or ContentResources.zip.",
              file=sys.stderr)
        return 2
    index = os.path.join(out, "index.html")
    if a.json:
        out_json({**meta(ref), "sources": os.path.abspath(path), "out": out, "index": index, **counts})
    else:
        print(f"It read {counts['scripts']} scripts ({counts['members']} functions, events and structs) from {path}.")
        print(f"It linked {counts['calls']} calls to the function they reach.")
        print(f"It wrote {counts['pages']} pages to {out}. Open {index} in your browser.")
        print("These pages hold Bethesda's script text from your own install: keep them on your PC or home network, "
              "and never publish them.")
    return 0


def normalized(text):
    lines = [x.rstrip() for x in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def iter_given(paths, errors):
    """(shown path, text) for every .psc under the given files, folders and zips."""
    for p in paths:
        if not os.path.exists(p):
            errors.append(f"{p}: not found")
        elif os.path.isfile(p) and not p.lower().endswith(".zip"):
            if not p.lower().endswith(".psc"):
                errors.append(f"{p}: not a .psc source file (compare reads Papyrus sources; compiled .pex files "
                              "can't be compared)")
                continue
            try:
                with open(p, encoding="utf-8-sig", errors="replace") as f:
                    yield p, f.read()
            except OSError as e:
                errors.append(f"{p}: could not be read ({e.strerror or e})")
        else:
            try:
                for rel, text in iter_sources(p, include_fragments=True):
                    yield os.path.join(p, rel), text
            except (OSError, zipfile.BadZipFile) as e:
                errors.append(f"{p}: could not be read ({e})")


def cmd_compare(ref, a):
    path, code = sources_or_error(a.sources)
    if not path:
        return code
    by_name, by_file = {}, {}
    try:
        for rel, text in iter_sources(path, include_fragments=True):
            name = script_name(text)
            entry = (rel.replace("\\", "/"), text)
            base = os.path.basename(rel.replace("\\", "/")).lower()
            if name is UNREADABLE:
                by_file[base] = None  # never matched itself, and its file name stays ambiguous
                continue
            if name:
                by_name.setdefault(name.lower(), entry)
            by_file[base] = None if base in by_file else entry  # a file name used twice matches nothing
    except (OSError, zipfile.BadZipFile) as e:
        print(f"Error: could not read the sources {path} ({e}).", file=sys.stderr)
        return 2
    log.info("Read %d Creation Kit scripts from %s", len(by_name), path)
    errors, results = [], []
    for shown, text in iter_given(a.paths, errors):
        name = script_name(text)
        # The file name is used only when the file has no Scriptname line: a mod's own script that shares a
        # file name with one of Bethesda's is not a copy of it.
        unreadable = name is UNREADABLE
        if unreadable:
            name, ck = "", None
        else:
            ck = by_name.get(name.lower()) if name else by_file.get(os.path.basename(shown).lower())
        r = {"file": shown, "script": name, "ck_file": ck[0] if ck else ""}
        if unreadable:
            r["note"] = "the Scriptname line could not be read"
        if not ck:
            r["status"] = "not-in-ck"
        else:
            mine, theirs = normalized(text), normalized(ck[1])
            if mine == theirs:
                r["status"] = "identical"
            else:
                diff = list(difflib.unified_diff(theirs, mine, lineterm="", n=0))
                r["status"] = "changed"
                r["lines_added"] = sum(1 for x in diff if x.startswith("+") and not x.startswith("+++"))
                r["lines_removed"] = sum(1 for x in diff if x.startswith("-") and not x.startswith("---"))
        log.debug("%s: %s (%s)", shown, r["status"], r["ck_file"] or "no match")
        results.append(r)
    counts = {k: sum(r["status"] == k for r in results) for k in ("identical", "changed", "not-in-ck")}
    if a.json:
        out_json({**meta(ref), "sources": os.path.abspath(path), "files": len(results), "counts": counts,
                  "results": results, "errors": errors})
    else:
        for r in results:
            if r["status"] == "changed":
                print(f"changed    {r['file']}  (+{r['lines_added']} -{r['lines_removed']} lines against {r['ck_file']})")
            elif r["status"] == "not-in-ck":
                why = f"  (Scriptname {r['script']})" if r["script"] else f"  ({r['note']})" if r.get("note") else ""
                print(f"not in CK  {r['file']}{why}")
            elif a.all:
                print(f"identical  {r['file']}")
        for e in errors:
            print(f"Error: {e}", file=sys.stderr)
        if results:
            def are(n):
                return f"{n} is" if n == 1 else f"{n} are"
            print(f"It compared {len(results)} script{'s' if len(results) != 1 else ''} with {path}: "
                  f"{are(counts['identical'])} identical, {are(counts['changed'])} changed and "
                  f"{are(counts['not-in-ck'])} not from the Creation Kit."
                  + (f" {len(errors)} paths could not be read." if errors else ""))
    if errors or not results:
        if not results and not errors:
            print("Error: no .psc files in the given paths.", file=sys.stderr)
        return 2
    return 0 if counts["identical"] == len(results) else 1


# ------------------------------------------------------------------ check

RULES = {
    "betaonly": ("error", "is BetaOnly: it is meant for beta builds and should never ship"),
    "debugonly": ("warning", "is DebugOnly: it does nothing in release builds on Xbox and PlayStation"),
    "latent-loop": ("warning", "is Latent and is called inside a loop: each pass waits for it to finish"),
    "repeat-registration": ("warning", "is called again at every {when}: {way}. The save keeps every registration, so "
                            "one option change then runs OnGameplayOptionChanged many times. Call it in an event that "
                            "runs once, such as OnQuestInit in a quest script or OnAliasInit in an alias script"),
}
# The events that come again and again in one playthrough, and what each one comes with. The name in front is that of the
# sender of a remote event: Actor.OnPlayerLoadGame, which a .pex file spells ::remote_Actor_OnPlayerLoadGame.
COMES_AGAIN = {"onplayerloadgame": "load of a save", "onlocationchange": "change of location"}
SENT_BY = re.compile(rf"(?i)(?:::remote_(?P<sent>.+)_|(?P<sender>.+)\.)?(?P<event>{'|'.join(COMES_AGAIN)})")
REGISTERS = "registerforgameplayoptionchangedevent"
# DebugOnly calls that only do nothing on consoles. With --creations they stay warnings; any other DebugOnly call
# (QuitGame, ExecuteConsole, SetGodMode ...) is an error. sf-mod-check's creations-debug rule warns about the same
# on-screen calls and does not report Debug.Trace. The logging calls (the Trace family and the user-log calls) are
# in the same group: a mod that logs is not broken, its log is just empty on consoles.
CONSOLE_IGNORED = {"debug." + n for n in (
    "trace", "notification", "messagebox", "traceuser", "openuserlog", "closeuserlog", "tracestack", "traceandbox",
    "traceconditional", "traceconditionalglobal", "tracefunction", "tracelog", "traceself")}


# ------------------------------------------------------------------ another author's library (check --library)

def pex_declarations(data, name):
    """The declarations in a compiled script, shaped like pscread.read_declarations. A .pex file keeps no default
    values, so whether a parameter may be left out is not known (None)."""
    out = []
    for obj in pexread.read_pex(data, name)["objects"]:
        members = {}
        for f in obj["functions"]:
            if f["debug"][1] == 0:  # not a property's Get or Set
                sig = f"Function {f['name']}({', '.join(f'{t} {n}' for n, t in f['params'])})"
                members.setdefault(f["name"].lower(), {"name": f["name"], "kind": "function", "sig": sig, "flags": [],
                                                       "params": [(n, None) for n, _ in f["params"]]})
        out.append({"name": obj["name"], "extends": obj["extends"], "flags": [], "members": list(members.values()),
                    "compiled": True})
    return out


def with_source_flags(compiled, source):
    """A compiled script's declarations with the flags its source gives: a .pex file doesn't hold them."""
    flags = {m["name"].lower(): m["flags"] for m in source["members"] if m["kind"] != "struct"}
    return {**compiled, "flags": source["flags"],
            "members": [{**m, "flags": flags.get(m["name"].lower(), [])} for m in compiled["members"]]}


def over_cached(checked, cached):
    """The declarations of a checked copy of one of the game's own scripts: the cached functions and flags stay, and the
    copy gives its parent and the functions that only it has."""
    have = {m["name"].lower() for m in cached["members"] if m["kind"] != "struct"}
    return {**cached, "extends": checked["extends"], "members": cached["members"] + [
        m for m in checked["members"] if m["kind"] != "struct" and m["name"].lower() not in have]}


def place(path):
    """Where a script stands: its folder, without the folders named Source and User, so a .psc stands beside its .pex."""
    folder = os.path.dirname(os.path.normcase(os.path.abspath(path)))
    return tuple(x for x in re.split(r"[\\/]", folder) if x.lower() not in ("source", "user"))


def parent_of(s):
    """A script's parent in lowercase. A .pex file names ScriptObject where the source names none."""
    return (s["extends"] or "ScriptObject").lower()


def declares(s):
    """What a call can depend on in a script's declarations: its parent, each function's number of parameters, and flags."""
    shape = {low: count for low, (_, count) in callable_shape(s["members"]).items()}
    return parent_of(s), shape, {(m["name"].lower(), f) for m in s["members"] if m["name"].lower() in shape
                                 for f in effective_source_flags(s, m) & {"betaonly", "debugonly"}}


def known_copies(copies, cached, official):
    """[(declarations, what declares gives)] for a script's checked copies, [(file, declarations, source text or "")], with
    what else is known of them. Only a copy of one of the game's own scripts (on the official list) gives way to the cache:
    any other can have changed since build-local read it. A .pex file holds no flags. It gets those of the .psc file that
    stands in the same place, or else the cached ones."""
    out = []
    for file, d, text in copies:
        if d.get("compiled"):
            source = next((s for f, s, t in copies if t and place(f) == place(file)), cached)
            d = with_source_flags(d, source) if source else d
        says = d
        if text and len(copies) > 1:  # a full property's Get and Set are no functions of the script
            says = pscread.read_declarations(pscread.without_properties(text))
        out.append((over_cached(d, cached) if cached and official else d, declares(says)))
    return out


def script_files(*paths):
    """The files given and the .psc and .pex files below the folders given, each one once, however its path is written."""
    files = {}
    for path in paths:
        found = [] if os.path.isdir(path) else [path]
        for dirpath, dirs, names in os.walk(path):
            dirs.sort()
            found += [os.path.join(dirpath, n) for n in sorted(names) if n.lower().endswith((".psc", ".pex"))]
        for f in found:
            files.setdefault(os.path.normcase(os.path.abspath(f)), f)
    return list(files.values())


def callable_shape(members):
    """{lowercase name: (name, number of parameters)} for the functions and events that a caller can name. The names the
    compiler adds or changes are left out: the Creation Kit's fragments, the two state functions, and a remote or custom
    event, which a .pex file spells another way."""
    out = {}
    for m in members:
        name, low = m["name"], m["name"].lower()
        if (m["kind"] == "struct" or "." in low or low.startswith(("::", "fragment_"))
                or low in ("getstate", "gotostate")):
            continue
        out[low] = (name, len(params_of(m)))
    return out


def differences(source_text, compiled):
    """The names of the functions and events that one of a script's two files lacks or declares with another number of
    parameters. A full property's Get and Set are no functions of the script, so the source is read without them."""
    a = callable_shape(pscread.read_declarations(pscread.without_properties(source_text))["members"])
    b = callable_shape(compiled["members"])
    return [(a.get(k) or b[k])[0] for k in sorted(set(a) | set(b)) if k not in a or k not in b or a[k][1] != b[k][1]]


def read_library(*paths, copies=None):
    """(scripts, errors, not_used) for the .psc and .pex files below a library's folder, or in the paths to check. A
    script found both ways is read from its .psc file, which says which parameters have a default. not_used lists the
    other files that gave nothing: a second copy of a script, or a file without a script name; and a .pex file that
    declares other functions than the .psc file that was read. copies is a dict that gets every copy of each script, in the
    order they were read: {lowercase script name: [(file, declarations, its source text or "")]}."""
    files = [f for f in script_files(*paths) if f.lower().endswith((".psc", ".pex"))]
    scripts, errors, not_used, source, texts = {}, [], [], {}, {}
    for f in sorted(files, key=lambda x: x.lower().endswith(".pex")):
        try:
            with open(f, "rb") as fh:
                data = fh.read()
            if f.lower().endswith(".pex"):
                found, text = pex_declarations(data, f), ""
            else:
                text = data.decode("utf-8-sig", "replace")
                why = pscread.unreadable(text)
                if why:
                    errors.append(f"{f}:{why}")
                    continue
                found = [pscread.read_declarations(text)]
        except (OSError, pexread.PexError) as e:
            errors.append(str(e) if isinstance(e, pexread.PexError) else f"{f}: {e.strerror or e}")
            continue
        for d in found:
            key = d["name"].lower()
            if key and copies is not None:
                copies.setdefault(key, []).append((f, d, text))
            if not key:
                not_used.append({"file": f, "reason": "no script name could be read from it"})
            elif key not in scripts:
                scripts[key], source[key] = d, f
                if not d.get("compiled"):
                    texts[key] = text
            elif d.get("compiled") == scripts[key].get("compiled"):
                not_used.append({"file": f, "reason": f"{source[key]} has the script {scripts[key]['name']} too, and "
                                                      "that copy was used"})
            else:
                log.debug("Declarations: skipped %s (its source was read)", f)
                differ = differences(texts[key], d)
                if differ:
                    more = f" and {len(differ) - 5} more" if len(differ) > 5 else ""
                    not_used.append({"file": f, "reason": f"{source[key]} has the script {scripts[key]['name']} too and "
                                     f"was used, and the two differ in {', '.join(differ[:5])}{more}"})
    return scripts, errors, not_used


def params_of(member):
    """[(name, has a default: True, False or None for not known)] for a function's declaration."""
    if "params" in member:
        return member["params"]
    out = []
    for p in pscread.split_args(member["sig"].partition("(")[2]):
        m = re.match(rf"\s*{pscread.TYPE}\s+({pscread.IDENT})", p)
        out.append((m.group(1) if m else p, "=" in p))
    return out


def params_problem(params, args):
    """Why a call doesn't fit these parameters, or "". args is the list of argument texts from a .psc file, or the
    number of arguments in a compiled call, which always passes every parameter."""
    total = len(params)
    needed = sum(not d for _, d in params)
    takes = f"{total}" if needed == total or any(d is None for _, d in params) else f"{needed} to {total}"
    if isinstance(args, int):
        return "" if args == total else f"was compiled with {args} argument(s); the library's version takes {total}"
    names = [n.lower() for n, _ in params]
    named = {}
    for a in args:
        m = re.match(rf"({pscread.IDENT})\s*=(?!=)", a)
        if m:
            named[m.group(1).lower()] = m.group(1)
    given = len(args) - len(named)
    wrong = [v for k, v in named.items() if k not in names]
    if wrong:
        return f"names a parameter the library's version doesn't have ({', '.join(wrong)})"
    short = [n for i, (n, d) in enumerate(params) if d is False and i >= given and names[i] not in named]
    if len(args) > total or short:
        none = f", and none for {', '.join(short)}" if short else ""
        return f"is called with {len(args)} argument(s){none}; the library's version takes {takes}"
    return ""


# In a .pex, the operand that an instruction writes to, where it isn't the first one (None: it writes to none).
WRITES_TO = {"callmethod": 2, "callstatic": 2, "callparent": 1, "propget": 2, "array_findelement": 1,
             "array_rfindelement": 1, "array_findstruct": 1, "array_rfindstruct": 1, "jmpt": None, "jmpf": None,
             "return": None}
# An argument that is the calling function's own parameter: its position in that function's list.
Passed = collections.namedtuple("Passed", "at")
# Papyrus's own types, which are no scripts. A compiled If on an object casts it to Bool.
BUILT_IN_TYPES = {"bool", "int", "float", "string", "var"}


def type_called_on(call):
    """The type that a call from read_calls is made on, as the script gives it to a cast or a variable, or ""."""
    kind, val = call["target"]
    return val if kind == "cast" else call["types"].get(val.lower(), "") if kind == "var" else ""


def casts_after(code, i, types):
    """(types, value): what the result of the call at code[i] is cast to on the spot, in order, and what holds it then:
    a temp of the compiler's, or None when it went into a variable of the script."""
    casts, value = [], code[i][1][2]
    for op, operands in code[i + 1:]:  # each cast of the result, then of that
        if not str(value[1]).lower().startswith("::temp"):
            return casts, None  # as an optimized .pex does; what follows is a later statement's
        if op != "cast" or operands[1] != value:
            break
        value = operands[0]
        casts.append(types.get(value[1].lower(), ""))
    return casts, value


class Checker:
    def __init__(self, ref, local, allow=(), creations=False, strict=False, library=None, forms=False, checked=None):
        # GetFormFromFile calls for --forms: the ones to look up, and the ones with a value only the game knows
        self.forms, self.form_calls, self.forms_skipped = forms, [], []
        self.form_scripts = []  # for --forms: each checked script's lookups and calls, judged after all are read
        self.cast_as = []  # for --forms: the CastAs calls, with the script each one names and whether it is known
        self.walked = {}  # for repeat_registrations: {lowercase script name: [each file of it, with its calls]}
        self.library = library  # {lowercase script name: declarations} from --library, or None
        self.library_calls, self.untyped, self.library_findings = 0, [], []
        # scripts called that neither the library nor the official list has, and names that nothing known declares
        self.not_in_library = set()
        self.known = self
        # For a script with several checked files, {(file, lowercase name): that file's row of known_copies}, and the
        # lowercase names of the scripts whose copies differ: the tool doesn't choose between those.
        self.copies, self.differ = {}, set()
        if library is not None or checked:
            # What a check knows of scripts: the cache, the scripts being checked and the library, whose copy wins. checked
            # is what read_library's copies gets.
            merged = Local(None, use=False)
            merged.scripts = dict(local.scripts)
            for key, found in (checked or {}).items():
                official = ref.script_name(key)
                known = known_copies(found, local.scripts.get(key), official)
                if len(found) > 1:
                    self.copies.update({(file, key): row for (file, *_), row in zip(found, known)})
                if all(says == known[0][1] for _, says in known):
                    merged.scripts[key] = known[0][0]
                else:
                    self.differ.add(key)
                    if not official:
                        merged.scripts.pop(key, None)
            for key, s in (library or {}).items():
                old = merged.scripts.get(key)
                merged.scripts[key] = with_source_flags(s, old) if old and s.get("compiled") else s
            self.known = Checker(ref, merged)
        if library is not None:
            # indexed once: a run holds thousands of calls against them
            self.holders, self.declared = {}, {e["name"].lower() for e in ref.entries if e["kind"] != "struct"}
            for s in library.values():
                for m in s["members"]:
                    if m["kind"] != "struct":
                        self.holders.setdefault(m["name"].lower(), set()).add(s["name"])
            self.declared.update(m["name"].lower() for s in merged.scripts.values() for m in s["members"]
                                 if m["kind"] != "struct")
        self.ref, self.local = ref, local
        self.allow = {x.strip().lower() for x in allow if x.strip()}
        self.creations, self.strict = creations, strict

    def own_function(self, path, own, chain, name):
        """resolve's answer for a call on the checked file's own script when other copies of it differ: it means that file's
        function. [] for any other call."""
        key = own[0].lower()
        if (chain[:1] != [own[0]] or key not in self.differ or key in (self.library or {})
                or (path, key) not in self.copies):  # a file without a readable name has its file's name
            return []
        s = self.copies[path, key][0]
        return [(s["name"], effective_source_flags(s, m), "exact") for m in s["members"]
                if m["name"].lower() == name.lower() and m["kind"] != "struct"]

    def copy_of(self, script, files, near, says):
        """The one of a script's checked files that a call in the file near goes to, or None. A .psc and a .pex in one place
        are one copy, and a call goes to the file of its own kind there. Copies that differ in their parent or functions, or
        in what says gives for them, are not chosen between."""
        def full(s):
            return self.copies.get((s["where"], script.lower()), ("", ""))[1][:2], says(s)
        places = {}
        for s in files:
            places.setdefault(place(s["where"]), []).append(s)
        able = [s for group in places.values()
                for s in [x for x in group if x["compiled"] == near["compiled"]] or group]
        if any(full(s) != full(able[0]) for s in able[1:]):
            self.differ.add(script.lower())
            return None
        return next((s for s in able if s["compiled"] == near["compiled"]), able[0] if able else None)

    def not_known(self, script):
        return f"{script} " + ("has copies in this run that differ" if script.lower() in self.differ else "was not found")

    def known_script(self, name):
        return bool(self.ref.script_name(name)) or name.lower() in self.local.scripts

    def spelled(self, script):
        """A script's name as its own source or the official list spells it."""
        s = self.local.scripts.get(script.lower())
        return s["name"] if s else self.ref.script_name(script) or script

    def flags_on(self, script, name):
        """(flags, exists) for the function or event script.name, from the official list and the local cache."""
        flags, exists = set(), False
        for e in self.ref.by_name.get(name.lower(), []):
            if e["script"].lower() == script.lower() and e["kind"] != "struct":
                flags |= set(e["flags"])
                exists = True
        s = self.local.scripts.get(script.lower())
        if s:
            m = self.local.function(script, name)
            if m:
                flags |= effective_source_flags(s, m)
                exists = True
        return flags, exists

    def root_of(self, chain):
        """[ScriptObject] for a chain whose last script is known and has no parent, which then has its functions."""
        end = chain[-1].lower() if chain else ""
        return ["ScriptObject"] if end in self.local.scripts and end != "scriptobject" else []

    def from_root(self, name):
        """The answer for a call that no script of a fully known type declares. Every script has ScriptObject's
        functions; any other name belongs to nothing known (another mod, SFSE)."""
        flags, exists = self.flags_on("ScriptObject", name)
        return [("ScriptObject", flags, "exact")] if exists else []

    def resolve(self, chain, name):
        """[(script, flags, confidence)] for a call to name on an object whose type chain is given.
        An empty chain means the type is not known: every official script with that name is a candidate."""
        for s in chain:
            flags, exists = self.flags_on(s, name)
            if exists:
                return [(self.ref.script_name(s) or s, flags, "exact")]
        if chain and chain[-1].lower() in self.local.scripts:
            return self.from_root(name)
        return [(e["script"], set(e["flags"]), "name only") for e in self.ref.by_name.get(name.lower(), [])]

    def resolve_bare(self, chain, imports, name):
        """A call written without an object: the script's own chain first, then each imported script."""
        for s in chain:
            flags, exists = self.flags_on(s, name)
            if exists:
                return [(self.ref.script_name(s) or s, flags, "exact")]
        for s in imports:
            flags, exists = self.flags_on(s, name)
            if exists:
                return [(self.ref.script_name(s) or s, flags, "exact")]
        if chain and chain[-1].lower() in self.local.scripts and not imports:
            return self.from_root(name)
        return [(e["script"], set(e["flags"]), "name only") for e in self.ref.by_name.get(name.lower(), [])]

    def chain_of(self, type_name, own=None):
        """Type chain for a type name; own = (name, extends) of the script being checked."""
        t = (type_name or "").rstrip("[]").strip()
        if not t:
            return []
        if own and t.lower() == own[0].lower():
            return [own[0]] + (self.local.chain(own[1]) if own[1] else [])
        return self.local.chain(t)

    def judge(self, where, line, name, cands, in_loop):
        out = []
        if not cands:
            return out
        exact = cands[0][2] == "exact"
        spelled = {e["name"].lower(): e["name"] for e in self.ref.by_name.get(name.lower(), [])}
        name = spelled.get(name.lower(), name)  # .pex files keep the caller's spelling; show the official one
        labels = [f"{c[0]}.{name}" for c in cands]
        if any(lbl.lower() in self.allow for lbl in labels):
            log.debug("%s:%s: %s allowed", where, line, labels[0])
            return out
        for rule, flag in (("betaonly", "betaonly"), ("debugonly", "debugonly"), ("latent-loop", "latent")):
            if rule == "latent-loop" and not in_loop:
                continue
            has = [c for c in cands if flag in c[1]]
            if not has:
                continue
            if not exact and len(has) < len(cands) and not self.strict:
                log.debug("%s:%s: %s skipped (only %d of %d scripts with that name are %s; --strict reports it)",
                          where, line, name, len(has), len(cands), flag)
                continue
            sev, text = RULES[rule]
            call = labels[0] if exact else " or ".join(f"{c[0]}.{name}" for c in has)
            if rule == "debugonly" and self.creations:
                if all(f"{c[0]}.{name}".lower() in CONSOLE_IGNORED for c in has):
                    # Consoles just ignore these, as sf-mod-check's creations-debug rule also says; the usual
                    # debug-switch pattern is fine on Creations, so this stays a warning.
                    text = "is DebugOnly: consoles ignore it, so Xbox and PlayStation players see nothing"
                else:
                    sev = "error"
            conf = "exact" if exact else ("name only" if len(has) == len(cands) else "name only, some")
            out.append({"file": where, "line": line, "call": call, "rule": rule, "severity": sev,
                        "confidence": conf, "message": f"{call} {text}"})
        return out

    def library_call(self, where, line, chain, name, args, own, imports=(), lost_name=""):
        """Hold one call against the library. chain is the object's type chain in self.known (empty when not known);
        lost_name is what the call is written on when that is no variable of the script and no known script;
        imports are the Import lines a call without an object may also reach; own is the checked script's name, whose
        declarations are known."""
        known, low = self.known, name.lower()
        holders = sorted(self.holders.get(low, ()))
        scripts = list(chain) + list(imports)
        ours = [s for s in scripts if s.lower() in self.library]
        if not chain:
            if lost_name:
                self.not_in_library.add(lost_name)
            if holders or low not in self.declared:
                self.not_typed(where, line, name, holders, "the object's type is not known")
            return
        for s in scripts:
            if s.lower() in self.library:
                m = known.local.function(s, name)
                if m:
                    self.library_calls += 1
                    why = params_problem(params_of(m), args)
                    if why:
                        self.library_finding(where, line, "library-params", [f"{known.spelled(s)}.{m['name']}"],
                                             f"{why}: {m['sig']}")
                    return
            if s.lower() not in self.library and known.flags_on(s, name)[1]:
                if not self.ref.script_name(s) and s.lower() != own.lower():
                    self.not_in_library.add(known.spelled(s))
                return  # declared by a script that is not the library's
        if known.flags_on("ScriptObject", name)[1]:
            return
        # "Missing" needs every parent and every import to be readable; ScriptObject, the root, was just looked at.
        lost = [s for s in (chain[-1], *imports) if s.lower() not in known.local.scripts
                and s.lower() not in ("scriptobject", own.lower())]
        if not ours:  # one of the game's own scripts never leads to the library
            lost = [s for s in lost if not self.ref.script_name(s)]
        if lost:
            self.not_typed(where, line, name, holders, f"the script {self.not_known(known.spelled(lost[0]))}")
            return
        if not ours:
            return
        self.library_calls += 1
        # A call without an object may have meant the script's parent or any imported script, so all are named.
        able = [s for s in chain if s in ours][:1] + [s for s in imports if s in ours]
        calls = list(dict.fromkeys(f"{known.spelled(s)}.{name}" for s in able))
        self.library_finding(where, line, "library-missing", calls, "is not in this version of the library")

    def library_finding(self, where, line, rule, calls, why):
        """Report a call unless --allow names it. calls holds every Script.Name that the call may have meant."""
        if not any(c.lower() in self.allow for c in calls):
            call = " or ".join(calls)
            self.library_findings.append({"file": where, "line": line, "call": call, "rule": rule,
                                          "severity": "error", "confidence": "exact", "message": f"{call} {why}"})

    def not_typed(self, where, line, name, holders, why):
        self.untyped.append({"file": where, "line": line, "call": name, "library_scripts": holders, "reason": why})

    def judge_forms(self):
        """Note the lookups of every script that was read. A call without an object that no function of its own script
        answers goes to the nearest script in its line of parents that has one, when all of those are being checked. A
        .psc file's calls go to its parents' .psc files and a .pex file's to their .pex files, or to the other kind when
        that is the only one: the two can differ, and the game runs the .pex. Copies that differ aren't followed."""
        def lookups(s):
            # A .pex keeps no defaults, and gets those of a .psc here. It has its functions in another order.
            defaults = next((x["defaults"] for x in (s, *files[s["own"][0].lower()]) if x["defaults"]), {})
            return sorted(str((*g[1:], defaults.get(g[1].lower()))).lower() for g in s["gets"])
        files = {}
        for s in self.form_scripts:
            files.setdefault(s["own"][0].lower(), []).append(s)
            s["answers"] = {fn: [(s["where"], *site) for site in sites] for fn, sites in s["calls"].items()}
        for s in self.form_scripts:
            for fn, sites in s["outside"].items():
                at, seen = s, set()
                while at and fn not in at["names"] and at["own"][0].lower() not in seen:
                    seen.add(at["own"][0].lower())
                    parent = at["own"][1].lower()
                    at = self.copy_of(parent, files.get(parent, []), s, lookups)
                if at and fn in at["names"]:
                    at["answers"].setdefault(fn, []).extend((s["where"], *site) for site in sites)
        for s in self.form_scripts:
            self.form_calls_of(s["where"], s["gets"], s["answers"], s["own"], s["defaults"])
        self.form_scripts = []

    def form_calls_of(self, where, gets, calls, own, defaults):
        """Note the Game.GetFormFromFile calls of one script. gets: [(line, function, [ID, plugin name], casts, asked,
        returned)], and calls: {lowercase name of an own function: [(file, line, [arguments], whether one is given by name,
        casts of the result)]}. When returned says that the function's one Return is the lookup, a call's casts are judged
        after the lookup's own. An argument
        is its constant, None or Passed. When a function passes its parameter on, the calls of that function are looked up
        instead, one level deep. A parameter that a call leaves out takes its default, from defaults: {function: [each
        parameter's]}. After an argument given by name, which ones are left out isn't worked out. asked says that the
        function tests something first. Then, or when it makes several lookups, a wrong ID is a note."""
        for line, fn, values, casts, asked, returned in gets:
            passed = [w for w, v in zip(("ID", "plugin name"), values) if isinstance(v, Passed)]
            given = []
            for file, at, args, named, then in calls.get(fn.lower(), []) if passed else []:
                args = args + ([] if named else defaults.get(fn.lower(), [])[len(args):])
                given.append((file, at, [args[v.at] if isinstance(v, Passed) and v.at < len(args) else v for v in values],
                              then))
            if not any(isinstance(form_id, int) and isinstance(plugin, str) for _, _, (form_id, plugin), _ in given):
                self.form_call(where, line, *values, casts, own)
                continue
            sure = not asked and sum(g[1].lower() == fn.lower() for g in gets) == 1
            for file, at, given_values, then in given:
                self.form_call(file, at, *given_values, casts + (then if returned and sure else []), own, fn, sure)
            form_id, plugin = (None if isinstance(v, Passed) else v for v in values)
            what = "ID and plugin name are parameters" if len(passed) > 1 else f"{passed[0]} is a parameter"
            self.forms_skipped.append({"file": where, "line": line, "form_id": form_id, "plugin": plugin, "reason":
                                       f"its {what} of {fn}, so only the calls of {fn} in this script and in the checked "
                                       "scripts that extend it were looked up"})

    def form_call(self, where, line, form_id, plugin, casts, own, through="", sure=True):
        """Note one Game.GetFormFromFile call to look up. form_id and plugin are constants, or anything else when they
        aren't known. through is the function of the script that this line calls to get there, and
        sure whether that function makes this lookup at every call."""
        form_id, plugin = (None if isinstance(v, Passed) else v for v in (form_id, plugin))
        row = {"file": where, "line": line, "form_id": form_id, "plugin": plugin}
        if through:
            row["through"] = through
        if not isinstance(form_id, int) or not isinstance(plugin, str):
            what = " and ".join(w for w, bad in (("ID", not isinstance(form_id, int)),
                                                 ("plugin name", not isinstance(plugin, str))) if bad)
            self.forms_skipped.append({**row, "reason": f"its {what} is not a constant in this script"
                                                        + (f" (called through {through})" if through else "")})
            return
        known = self.known
        checks = []  # each cast with the record types it takes, None when any, or why that is not known
        for cast in casts:
            if cast.lower() in BUILT_IN_TYPES - {"var"}:  # what follows is a cast of a number, text or Bool
                break
            chain = [] if cast.lower() in {"", "var", "form", "scriptobject"} else known.chain_of(cast, own)
            takes = next((pluginread.SCRIPT_RECORDS[s.lower()] for s in chain
                          if s.lower() in pluginread.SCRIPT_RECORDS), None)
            if chain and not takes:
                takes = f"which record types {cast} can be is not known"
                if not known.known_script(chain[-1]):
                    takes += f", because {self.not_known(chain[-1])}"
            checks.append((cast, takes))
        self.form_calls.append((row, checks, sure))

    def cast_as_call(self, where, line, name):
        """Note one CastAs call. name is the script name it gives, or anything else when it isn't a constant."""
        name = name if isinstance(name, str) else None
        self.cast_as.append({"file": where, "line": line, "script": name,
                             "found": None if name is None else self.known.known_script(name) or name.lower() in self.differ})

    def look_up_forms(self, plugins):
        """(findings, errors) for the noted calls. Each plugin is read once."""
        self.judge_forms()
        wanted, found, findings, errors = {}, {}, [], []
        for row, *_ in self.form_calls:
            wanted.setdefault(row["plugin"].lower(), (row["plugin"], set()))[1].add(row["form_id"])
        for key, (name, ids) in wanted.items():
            log.info("Looking up %d IDs in %s", len(ids), name)
            try:
                found[key] = plugins.find(name, ids)
            except pluginread.NotInFolder as e:
                need = "" if e.args[0] == name else f", which {name} needs,"
                found[key] = f"{e.args[0]}{need} is not in the --data folder"
            except (OSError, pluginread.PluginError) as e:
                errors.append(str(e) if isinstance(e, pluginread.PluginError) else f"{e.filename}: {e.strerror or e}")
                found[key] = f"{name} could not be read"
        calls, self.form_calls = self.form_calls, []
        for row, checks, sure in calls:
            hits, plugin = found[row["plugin"].lower()], row["plugin"]
            if isinstance(hits, str):
                self.forms_skipped.append({**row, "reason": hits})
                continue
            call = f'Game.GetFormFromFile(0x{row["form_id"] & 0xFFFFFFFF:06X}, "{plugin}")'
            sig, owner, deleted = hits.get(row["form_id"], ("", "", False))
            if not sig and plugin.lower() == "starfield.esm" and row["form_id"] & 0xFFFFFF < 0x800:
                self.forms_skipped.append({**row, "reason": "the game itself holds IDs below 0x800, such as the "
                                                            "player's (0x14), and they are in no plugin"})
                continue
            # The first cast that rules the record out gives None, whatever the casts before it do.
            cast, takes = next(((c, t) for c, t in checks if isinstance(t, set) and sig not in t), ("", None))
            unknown = next((t for _, t in checks if isinstance(t, str)), None)
            if unknown and not takes and sig and not owner and not deleted:
                self.forms_skipped.append({**row, "reason": f"its ID holds record type {sig}, and {unknown}"})
                continue
            self.form_calls.append(({**row, "record_type": sig}, checks, sure))
            if not sig:
                rule, why = "form-missing", f"returns None: {plugin} has no record with that ID"
            elif owner:
                rule, why = "form-missing", (f"returns None: {plugin} only changes that {sig} record, which belongs to "
                                             f"{owner}. Name {owner} instead")
            elif deleted:
                rule, why = "form-deleted", f"names a deleted record: {plugin} marks that {sig} record as deleted"
            elif takes and takes <= pluginread.PLACED and sig not in pluginread.PLACED:
                rule, why = "form-not-placed", (f"as {cast} gives None: that ID holds record type {sig}, not a reference "
                                                "placed in the world")
            elif takes:
                rule, why = "form-wrong-type", (f"as {cast} gives None: that ID holds record type {sig}, not "
                                                + " or ".join(", ".join(sorted(takes)).rsplit(", ", 1)))
            else:
                continue
            if not sure and "game.getformfromfile" not in self.allow:
                self.form_calls.pop()
                self.forms_skipped.append({**row, "reason": f"{row['through']} may not make or need this lookup for these "
                                                            f"arguments; if it does, {call} {why}"})
                continue
            if "through" in row:
                why += f" (called through {row['through']})"
            if "game.getformfromfile" not in self.allow:
                findings.append({"file": row["file"], "line": row["line"], "call": call, "rule": rule,
                                 "severity": "error", "confidence": "exact", "message": f"{call} {why}"})
        return findings, errors

    def target_chain(self, own, call, where):
        """Type chain of the object a call from read_calls is made on; empty when its type is not known."""
        kind, val = call["target"]
        if kind == "self":
            return self.chain_of(own[0], own)
        if kind == "parent":
            return self.local.chain(own[1]) if own[1] else []
        if kind == "cast":
            return self.chain_of(val, own)
        if kind == "var":
            base = val.rstrip("[]")
            if base.lower() in call["types"]:
                t = call["types"][base.lower()]
                return self.chain_of(t.rstrip("[]") if val.endswith("[]") else t, own)
            if self.known_script(base) or base.lower() == own[0].lower():
                return self.chain_of(base, own)
            log.debug("%s:%d: type of %s not known; matching %s by name", where, call["line"], base, call["name"])
        return []

    def walk_later(self, where, own, compiled, names, calls):
        """Note one script's functions and calls for repeat_registrations. names: {lowercase name: as written}, and calls:
        [(function, line, name, on, chain)], where on is "self", "parent", or "other" for any other object, and chain is
        that object's type chain ([] when not known). A "self" call has the Import lines there."""
        by_function = {}
        for function, *call in calls:
            by_function.setdefault(function.lower(), []).append(call)
        self.walked.setdefault(own[0].lower(), []).append({"where": where, "name": own[0], "extends": own[1],
                                                           "compiled": compiled, "names": names, "calls": by_function})

    def goes_on(self, script, near):
        """The checked file of this script that a call in the file near goes to, or None: near itself when it is its own."""
        def steps(s):  # an event of another object is Actor.OnInit in a .psc, and ::remote_Actor_OnInit in a .pex
            return {(fn.removeprefix("::remote_").replace(".", "_"), name.lower(), on,
                     *(x.lower() for x in chain if x.lower() in self.walked))
                    for fn, calls in s["calls"].items() for _, name, on, chain in calls if name.lower() in self.leads}
        if script.lower() == near["name"].lower():
            return near
        return self.copy_of(script, self.walked.get(script.lower(), []), near, steps)

    def line_of(self, s):
        """A checked script file, then its parents' files as far as they were checked."""
        out = []
        while s and s["name"].lower() not in {x["name"].lower() for x in out}:
            out.append(s)
            s = self.goes_on(s["extends"], s)
        return out

    def goes_to(self, runs_on, here, name, on, chain):
        """([(the script file the called function runs on, the file that has it)], whether the call was typed) for a call in
        the file here, whose function runs on the script of the file runs_on. [] when no checked script has the function."""
        def among(s):
            return next(((s, x) for x in self.line_of(s) if name in x["names"]), None)
        if on == "self" and (hit := among(runs_on)):
            return [hit], True
        if on == "parent":
            hit = among(self.goes_on(here["extends"], here))
            return [(runs_on, hit[1])] if hit else [], True
        for script in chain:
            at = self.goes_on(script, here)
            if hit := among(at):
                return [hit], True
            if not at and script.lower() in self.walked:  # its copies differ, and one can have the function
                return [], True
        if on == "self" or chain or name in self.ref.by_name:
            return [], True
        by_name = [self.goes_on(x, here) for x, files in self.walked.items() if any(name in s["names"] for s in files)]
        return [(s, s) for s in by_name if s and name in s["names"]], False

    def repeat_registrations(self):
        """A finding for each call of REGISTERS that an event of COMES_AGAIN reaches, with the shortest way there through
        the functions of the checked scripts. A way by name only counts where no other leads."""
        callers, self.leads, new = {}, set(), {REGISTERS}
        for s in itertools.chain(*self.walked.values()):
            for function, calls in s["calls"].items():
                for _, name, *_ in calls:
                    callers.setdefault(name.lower(), set()).add(function)
        while new:  # the names of all functions that can lead to a registration
            self.leads |= new
            new = set().union(*(callers.get(name, ()) for name in new)) - self.leads
        found = {}
        for start in itertools.chain(*self.walked.values()):
            events = {}
            for s in self.line_of(start):
                for name in filter(SENT_BY.fullmatch, s["names"]):
                    events.setdefault(name, s)
            for event, has in events.items():
                m = SENT_BY.fullmatch(has["names"][event])
                sender = m["sent"] or m["sender"]
                first = f"{has['name']}.{sender + '.' if sender else ''}{m['event']}"
                steps, by_name, seen = [(start, has, event, [first], True)], [], set()
                # Both lists grow as they go, so the shortest ways come first.
                for runs_on, here, function, way, typed in itertools.chain(steps, by_name):
                    if (runs_on["where"], here["where"], function) in seen:
                        continue
                    seen.add((runs_on["where"], here["where"], function))
                    for line, name, on, chain in here["calls"].get(function, []):
                        low = name.lower()
                        if low not in self.leads:
                            continue
                        onto, exact = self.goes_to(runs_on, here, low, on, chain)
                        # The checked scripts can hold the game's own ScriptObject, whose function this is.
                        registers = low == REGISTERS and all(x["name"].lower() == "scriptobject" for _, x in onto)
                        key = here["where"], line, has["name"].lower(), event
                        if registers and (key not in found or typed and not found[key][0]):
                            found[key] = typed, self.repeat_finding(here["where"], line, COMES_AGAIN[m["event"].lower()],
                                                                    way, typed)
                        for next_on, there in onto:
                            (steps if typed and exact else by_name).append(
                                (next_on, there, low, way + [f"{there['name']}.{there['names'][low]}"], typed and exact))
        return list(itertools.chain(*(finding for _, finding in found.values())))

    def repeat_finding(self, where, line, when, way, typed):
        call = "ScriptObject.RegisterForGameplayOptionChangedEvent"
        if call.lower() in self.allow:
            return []
        severity, text = RULES["repeat-registration"]
        return [{"file": where, "line": line, "call": call, "rule": "repeat-registration", "severity": severity,
                 "confidence": "exact" if typed else "name only",
                 "message": f"{call} {text.format(when=when, way=' > '.join(way))}"}]

    def check_psc(self, path, text):
        info = pscread.read_calls(text)
        # Find, Add, Clear ... on an array: its own functions, not those of what it holds.
        info["calls"] = [c for c in info["calls"] if not type_called_on(c).endswith("[]")]
        own = (info["name"] or os.path.splitext(os.path.basename(path))[0], info["extends"])
        findings, known = [], self.known
        if self.forms:
            constants, gets, own_calls, outside = pscread.read_constants(text), [], {}, {}
            for c in info["calls"]:
                values = [Passed(c["params"][x.lower()]) if x.lower() in c["params"]
                          else constants.get(x.lower(), pscread.literal(x)) for x in c["args"]]
                named = any(re.match(rf"{pscread.IDENT}\s*=(?!=)", x) for x in c["args"])
                site = (c["line"], values, named, c["casts"])
                if c["name"].lower() in info["own"]:
                    if c["target"] == ("self", "") or c["target"][0] == "var" and c["target"][1].lower() == own[0].lower():
                        own_calls.setdefault(c["name"].lower(), []).append(site)
                elif c["target"] == ("self", ""):
                    outside.setdefault(c["name"].lower(), []).append(site)
                imported = c["target"] == ("self", "") and "game" in {s.lower() for s in info["imports"]}
                on_game = c["target"][0] == "var" and c["target"][1].lower() == "game"
                if c["name"].lower() == "getformfromfile" and (on_game or imported) and len(c["args"]) == 2:
                    gets.append((c["line"], c["function"], values, c["casts"], c["asked"], c["returned"]))
                if c["name"].lower() == "castas" and "castas" not in info["own"] and len(values) == 1:
                    self.cast_as_call(path, c["line"], values[0])
            self.form_scripts.append({"where": path, "own": own, "compiled": False, "names": info["own"], "gets": gets,
                                      "calls": own_calls, "outside": outside, "defaults": info["defaults"]})
        self.walk_later(path, own, False, {**{n: n for n in info["own"]},
                                           **{c["function"].lower(): c["function"] for c in info["calls"]}},
                        [(c["function"], c["line"], c["name"], c["target"][0] if c["target"][0] in ("self", "parent") else
                          "other", info["imports"] if c["target"][0] == "self" else known.target_chain(own, c, path))
                         for c in info["calls"]])
        for c in info["calls"]:
            kind, val = c["target"]
            if kind == "self" and c["target"] == ("self", "") and c["name"].lower() not in info["own"]:
                # A bare Name(...) is this script's or a parent's function, or a global from an Import line.
                chain = known.chain_of(own[0], own)
                cands = known.resolve_bare(chain, info["imports"], c["name"])
                findings += self.judge(path, c["line"], c["name"], cands, c["loop"])
                if self.library is not None:
                    self.library_call(path, c["line"], chain, c["name"], c["args"], own[0], info["imports"])
                continue
            if (kind == "self" or kind == "var" and val.lower() == own[0].lower()) and c["name"].lower() in info["own"]:
                continue  # Name(), Self.Name() or OwnScript.Name(): the script's own function, not an official one
            chain = known.target_chain(own, c, path)
            mine = self.own_function(path, own, chain, c["name"])
            findings += self.judge(path, c["line"], c["name"], mine or known.resolve(chain, c["name"]), c["loop"])
            if self.library is not None and not mine:
                lost_name = val.rstrip("[]") if kind == "var" and not chain else ""
                self.library_call(path, c["line"], chain, c["name"], c["args"], own[0], lost_name=lost_name)
        return findings

    def check_pex(self, path, data):
        pex = pexread.read_pex(data, path)
        findings, known = [], self.known
        for obj in pex["objects"]:
            own = (obj["name"], obj["extends"])
            own_fns = {f["name"].lower() for f in obj["functions"]}
            gets, own_calls, outside = [], {}, {}
            walk = []
            for fn in obj["functions"]:
                types = {k.lower(): v for k, v in list(obj["properties"].items()) + list(obj["variables"].items())}
                types.update({n.lower(): t for n, t in fn["params"] + fn["locals"]})
                written = {str(args[WRITES_TO.get(op, 0)][1]).lower() for op, args in fn["code"]
                           if args and WRITES_TO.get(op, 0) is not None}
                twice = sum(f["name"].lower() == fn["name"].lower() for f in obj["functions"]) > 1
                kept = {} if twice else {n.lower(): at for at, (n, _) in enumerate(fn["params"]) if n.lower() not in written}
                asked = next((i for i, (op, _) in enumerate(fn["code"]) if op in ("jmpt", "jmpf")), len(fn["code"]))
                returns = sum(op == "return" for op, _ in fn["code"])
                loops = []
                for i, (op, args) in enumerate(fn["code"]):
                    off = args[0][1] if op == "jmp" else args[1][1] if op in ("jmpt", "jmpf") else None
                    if isinstance(off, int) and off < 0:
                        loops.append((i + off, i))
                dname, dtype = fn["debug"]
                lines = pex["lines"].get((obj["name"].lower(), fn["state"].lower(), dname.lower(), dtype), [])
                for i, (op, args) in enumerate(fn["code"]):
                    if op not in ("callmethod", "callstatic", "callparent"):
                        continue
                    line = lines[i] if i < len(lines) else 0
                    where_line = line or f"{fn['name']}#{i}"
                    values = [v if k != "ident" else Passed(kept[v.lower()]) if v.lower() in kept
                              else obj["constants"].get(v.lower(), (k, None))[1] for k, v in args[3:]] if self.forms else []
                    then = casts_after(fn["code"], i, types) if self.forms and op != "callparent" else ([], None)
                    site = (where_line, values, False, then[0])
                    called, target = (args[1][1], args[0][1]) if op == "callstatic" else (args[0][1], args[1][1])
                    on = ("parent" if op == "callparent" else "self" if op == "callmethod" and str(target).lower() == "self"
                          else "other")
                    typed = target if op == "callstatic" else types.get(str(target).lower(), "") if on == "other" else ""
                    walk.append((fn["name"], where_line, called, on, known.chain_of(typed, own)))
                    if op == "callstatic":
                        if args[0][1].lower() == own[0].lower() and args[1][1].lower() in own_fns:
                            own_calls.setdefault(args[1][1].lower(), []).append(site)
                            continue  # the script's own global function
                        name, on = args[1][1], args[0][1]
                    elif op == "callparent":
                        name, on = args[0][1], own[1]
                    else:
                        name, target = args[0][1], args[1]
                        if target[0] == "ident" and target[1].lower() == "self":
                            if name.lower() in own_fns:
                                own_calls.setdefault(name.lower(), []).append(site)
                                continue
                            on = own[0]
                            outside.setdefault(name.lower(), []).append(site)
                        else:
                            on = types.get(target[1].lower(), "") if target[0] == "ident" else ""
                    if (self.forms and op == "callstatic" and len(args) == 5
                            and (args[0][1].lower(), name.lower()) == ("game", "getformfromfile")):
                        casts, value = then
                        # Directly: Return None casts None into a temp, at times this one, and returns that.
                        direct = fn["code"][i + 1 + len(casts):i + 2 + len(casts)] == [("return", [value])]
                        gets.append((where_line, fn["name"], values, casts, i > asked, returns == 1 and direct))
                    if self.forms and op == "callmethod" and name.lower() == "castas" and len(values) == 1:
                        self.cast_as_call(path, where_line, values[0])
                    in_loop = any(a <= i <= b for a, b in loops)
                    chain = known.chain_of(on, own)
                    mine = self.own_function(path, own, chain, name)
                    findings += self.judge(path, where_line, name, mine or known.resolve(chain, name), in_loop)
                    passed = len(args) - (2 if op == "callparent" else 3)  # after the name, object and result
                    if self.library is not None and not mine:
                        self.library_call(path, where_line, chain, name, passed, own[0])
            self.walk_later(path, own, True, {f["name"].lower(): f["name"] for f in obj["functions"]}, walk)
            if self.forms:
                self.form_scripts.append({"where": path, "own": own, "compiled": True, "names": own_fns, "gets": gets,
                                          "calls": own_calls, "outside": outside, "defaults": {}})
        return findings

    def check_files(self, files):
        """(findings, errors) for these .psc and .pex files."""
        findings, errors = [], []
        for f in files:
            log.debug("Checking %s", f)
            try:
                if f.lower().endswith(".pex"):
                    with open(f, "rb") as fh:
                        findings += self.check_pex(f, fh.read())
                elif f.lower().endswith(".psc"):
                    with open(f, encoding="utf-8-sig", errors="replace") as fh:
                        text = fh.read()
                    why = pscread.unreadable(text)
                    if why:
                        errors.append(f"{f}:{why}")
                    else:
                        findings += self.check_psc(f, text)
                else:
                    errors.append(f"{f}: not a .psc or .pex file")
            except (OSError, pexread.PexError) as e:
                errors.append(str(e) if isinstance(e, pexread.PexError) else f"{f}: {e.strerror or e}")
        return findings, errors


def cmd_check(ref, a):
    allow = [x for item in (a.allow or []) for x in item.split(",")]
    library, plugins, errors, not_used = None, None, [], []
    if getattr(a, "forms", False):
        if not os.path.isdir(a.plugins):
            print(one_line("Error: --forms needs --data <folder>: the folder that holds the plugins, such as the "
                           f"game's Data folder. {a.plugins} is not a folder."), file=sys.stderr)
            return 2
        try:
            plugins = pluginread.Plugins(a.plugins)
        except OSError as e:
            print(one_line(f"Error: {a.plugins} could not be read ({e.strerror or e})."), file=sys.stderr)
            return 2
        if not plugins.files:
            print(one_line(f"Error: no plugin (.esm, .esp or .esl) in {a.plugins}. Pass the game's Data folder."),
                  file=sys.stderr)
            return 2
    folder = getattr(a, "library", None)
    if folder is not None:
        if not os.path.isdir(folder):
            print(one_line(f"Error: --library {folder} is not a folder. Pass the folder that holds the library's "
                           ".psc or .pex files."), file=sys.stderr)
            return 2
        library, errors, not_used = read_library(folder)
        if not library:
            for e in errors + [f"{x['file']}: {x['reason']}" for x in not_used]:
                print(one_line(f"Error: {e}"), file=sys.stderr)
            print(one_line(f"Error: no readable .psc or .pex script in {folder}. Pass the folder that holds the "
                           "library's scripts."), file=sys.stderr)
            return 2
    # A file that can't be read is reported below, when it is checked.
    paths, checked = [p for p in a.paths if os.path.exists(p)], {}
    errors += [f"{p}: not found" for p in a.paths if p not in paths]
    read_library(*paths, copies=checked)
    ch = Checker(ref, a.local, allow, a.creations, a.strict, library, plugins is not None, checked)
    files = script_files(*paths)
    findings, e = ch.check_files(files)
    errors += e
    findings += ch.repeat_registrations() + ch.library_findings
    if plugins is not None:
        f, e = ch.look_up_forms(plugins)
        findings += f
        errors += e
    differ = [{"script": checked[k][0][1]["name"], "files": [f for f, *_ in checked[k]]} for k in sorted(ch.differ) if k in checked]
    if a.json:
        extra = {} if library is None else {"library": os.path.abspath(folder), "library_scripts": len(library),
                                            "library_not_used": not_used,
                                            "library_calls": ch.library_calls, "not_typed": ch.untyped,
                                            "not_in_library": sorted(ch.not_in_library)}
        if plugins is not None:
            extra.update(data_folder=os.path.abspath(a.plugins), forms_looked_up=[r for r, *_ in ch.form_calls],
                         forms_not_checked=ch.forms_skipped, cast_as=ch.cast_as)
        out_json({**meta(ref), "files": len(files), "local_cache": a.local.path if a.local.doc else None,
                  "findings": findings, "errors": errors, "copies_that_differ": differ, **extra})
    else:
        def many(k, word):
            return f"{k} {word}" + ("" if k == 1 else "s")
        for x in findings:
            low = "" if x["confidence"] == "exact" else f" [{x['confidence']}]"
            print(one_line(f"{x['file']}:{x['line']}: {x['severity']}: {x['message']}{low}"))
        for x in ch.untyped:
            has = f" (the library's {', '.join(x['library_scripts'])} has one)" if x["library_scripts"] else ""
            print(one_line(f"{x['file']}:{x['line']}: note: {x['call']}() was not checked against the library: "
                           f"{x['reason']}{has}"))
        for x in not_used:
            print(one_line(f"{x['file']}: note: this library file was not used: {x['reason']}"))
        for x in ch.forms_skipped:
            print(one_line(f"{x['file']}:{x['line']}: note: this GetFormFromFile call was not checked: {x['reason']}"))
        for x in ch.cast_as:
            if x["script"] is None:
                print(one_line(f"{x['file']}:{x['line']}: note: this CastAs call was not checked: its script name is not a "
                               "constant in this script"))
        if differ:
            more = f" and {len(differ) - 5} more" if len(differ) > 5 else ""
            print(one_line(f"note: the run holds copies that differ of {many(len(differ), 'script')}: "
                           f"{', '.join(x['script'] for x in differ[:5])}{more}. Calls on them were matched by name only or "
                           "left out. Check one version of your mod at a time, with each .pex compiled from its .psc."))
        for e in errors:
            print(one_line(f"Error: {e}"), file=sys.stderr)
        errs = sum(x["severity"] == "error" for x in findings)
        print(f"It checked {many(len(files), 'file')} and found {many(errs, 'error')} and "
              f"{many(len(findings) - errs, 'warning')}."
              + (f" {many(len(errors), 'file')} could not be read." if errors else ""))
        if library is not None:
            print(one_line(f"It held {many(ch.library_calls, 'call')} against {many(len(library), 'script')} in "
                           f"{folder}; {many(len(ch.untyped), 'call')} could not be typed."))
            if ch.not_in_library:
                print(one_line("Calls on these names were not held, because that folder has no such script (your mod's "
                               "own scripts, the game's and a parent script's properties belong here): "
                               f"{', '.join(sorted(ch.not_in_library))}."))
        if plugins is not None:
            names = {r["plugin"].lower() for r, *_ in ch.form_calls}
            print(f"It looked up {many(len(ch.form_calls), 'GetFormFromFile call')} in {many(len(names), 'plugin')}; "
                  f"{many(len(ch.forms_skipped), 'call')} could not be checked.")
            named = [x for x in ch.cast_as if x["script"] is not None]
            if ch.cast_as:
                print(f"It looked for the scripts that {many(len(named), 'CastAs call')} name{'s' * (len(named) == 1)}; "
                      f"{many(len(ch.cast_as) - len(named), 'call')} could not be checked.")
            lost = sorted({x["script"].lower(): x["script"] for x in named if not x["found"]}.values())
            if lost:
                print(one_line("No script of these names was found among the scripts checked, the official list, your "
                               "build-local cache and a --library folder (another mod's or a DLC's scripts belong here; "
                               f"otherwise check the spelling): {', '.join(lost)}."))
        if not a.local.doc:
            print("Tip: run 'sf-papyrus-ref build-local' once so calls on inherited functions are matched exactly.")
    if errors:
        return 2
    return 1 if any(x["severity"] == "error" for x in findings) else 0


# ------------------------------------------------------------------ callers (search the user's own sources)

def source_line(lines, code, num):
    """The physical line `num` of a source, with the lines a trailing backslash joins to it. code is the same lines
    without comments: a backslash at the end of a comment joins nothing. Lines at the end that hold comment only, the
    rest of a block comment that starts after the call, are left off."""
    out = lines[num - 1:num]
    while num < len(code) and code[num - 1].rstrip().endswith("\\"):
        out.append(lines[num])
        num += 1
    while len(out) > 1 and not code[num - 1].strip(" \t\\"):
        out.pop()
        num -= 1
    return " ".join(x.strip() for x in out)


def called_on(ch, own, info, call, where):
    """(declaring script, the object's type) for one call; ("", type or "") when no known script declares it."""
    obj = type_called_on(call)
    if obj.endswith("[]"):
        return "Array", obj  # Find, Add, Clear ...: a function of the array itself, not of what it holds
    chain = ch.target_chain(own, call, where)
    imports = info["imports"] if call["target"][0] == "self" else []
    for s in chain + imports + ch.root_of(chain):
        if ch.flags_on(s, call["name"])[1]:
            return s, s if s in imports and s not in chain else chain[0]
    return "", chain[0] if chain else ""


def find_callers(ch, texts, declarer, name):
    """One row for each call to `name` in the sources: every script's when declarer is "", else the calls that
    reach declarer's function. A call whose declaring script can't be worked out is kept, marked "name only"."""
    rows = []
    for rel, text in texts:
        if name.lower() not in text.lower():
            continue
        info = pscread.read_calls(text)
        own = (info["name"] or os.path.splitext(os.path.basename(rel))[0], info["extends"])
        for c in info["calls"]:
            if c["name"].lower() != name.lower():
                continue
            on, typ = called_on(ch, own, info, c, rel)
            if declarer and on and on.lower() != declarer.lower():
                continue
            rows.append({"file": rel.replace("\\", "/"), "line": c["line"], "script": own[0],
                         "function": c["function"], "calls": f"{ch.spelled(on)}.{name}" if on else name,
                         "on_type": ch.spelled(typ), "confidence": "exact" if on else "name only"})
    return rows


def find_quest_uses(texts, quest):
    """One row for each statement that uses a property or variable named after the quest, and one for each
    fragment script the Creation Kit named after it (QF_<quest>_<FormID>)."""
    own = re.compile(rf"(?i)[a-z]+_{re.escape(quest)}_[0-9a-f]{{8}}(?:_\d+)?")
    rows = []
    for rel, text in texts:
        if quest.lower() not in text.lower():
            continue
        script = pscread.read_declarations(text)["name"] or os.path.splitext(os.path.basename(rel))[0]
        row = {"file": rel.replace("\\", "/"), "script": script}
        if own.fullmatch(script.rpartition(":")[2]):
            rows.append({**row, "line": 1, "function": "", "use": "fragment script", "calls": ""})
        for line, fn, call in pscread.read_uses(text, quest):
            use = "call" if call else "mention" if fn else "declaration only"
            rows.append({**row, "line": line, "function": fn, "use": use, "calls": call})
    return rows


def cmd_callers(ref, a):
    query = a.quest if a.quest is not None else a.name
    if (a.name is None) == (a.quest is None):
        print("Error: give callers one thing to search for: a function (Name or Script.Name), or --quest <EditorID>.",
              file=sys.stderr)
        return 2
    script, _, name = query.strip().rpartition(".")
    if not re.fullmatch(pscread.IDENT, name) or (script and (a.quest or not re.fullmatch(
            rf"(?:{pscread.IDENT}:)*{pscread.IDENT}", script))):
        print(f"Error: {one_line(query)} is not a {'quest EditorID' if a.quest is not None else 'function name'}. "
              + ("Pass one like MyQuest01." if a.quest is not None else "Pass Name or Script.Name, without "
                 "parentheses, for example SetStage or Quest.SetStage."), file=sys.stderr)
        return 2
    path, code = sources_or_error(a.sources)
    if not path:
        return code
    log.info("Reading script sources from %s", path)
    try:
        texts = list(iter_sources(path, include_fragments=True))
    except (OSError, zipfile.BadZipFile) as e:
        print(f"Error: could not read the sources {path} ({e}).", file=sys.stderr)
        return 2
    if not texts:
        print(f"Error: no .psc scripts in {path}. Pass the folder that holds the scripts, or ContentResources.zip.",
              file=sys.stderr)
        return 2
    declarer, note, broken = "", "", []
    if a.quest is not None:
        broken = [f"{rel}:{why}" for rel, text in texts if (why := pscread.unreadable(text))]
        unread = {x.partition(":")[0].replace("\\", "/") for x in broken}
        rows = [r for r in find_quest_uses(texts, name)  # its use may be in the part that can't be read
                if not (r["use"] == "declaration only" and r["file"] in unread)]
    else:
        # The sources searched come first; the build-local cache only fills in parents a mod's folder lacks.
        local = Local(None, use=False)
        local.scripts = {**a.local.scripts, **read_scripts(texts, broken)}
        ch = Checker(ref, local)
        if script:
            chain = ch.chain_of(script)
            chain += ch.root_of(chain)
            declarer = next((s for s in chain if ch.flags_on(s, name)[1]), "")
            if not declarer:
                known = ch.known_script(script)
                pool = [m["name"] for s in local.chain(script) for m in local.scripts.get(s.lower(), {}).get("members", [])
                        if m["kind"] != "struct"]
                near = difflib.get_close_matches(name, pool, n=5) if known else difflib.get_close_matches(
                    script, sorted({s["name"] for s in local.scripts.values()} | set(ref.scripts.values())), n=5)
                note = (f"{ch.spelled(script)} and its parents have no function {name}" if known else
                        f"no script named {script} in the sources or on the official list")
                note += "." + (" Did you mean: " + ", ".join(near) + "?" if near else "")
                end = local.chain(script)[-1]
                has = sorted({e["script"] for e in ref.by_name.get(name.lower(), [])}
                             | {s["name"] for s in local.scripts.values() if local.function(s["name"], name)})
                if known and has and end.lower() not in local.scripts:
                    note = (f"{ch.spelled(script)} has no function {name} of its own, and the parents of "
                            f"{ch.spelled(end)} are not known. Run build-local so callers can follow them, or search "
                            f"for the function on the script that declares it: {', '.join(has)}.")
                elif known and not ch.known_script(end):
                    note = (f"{ch.spelled(script)} has no function {name} of its own, and its parent {end} was not found "
                            f"in the sources or the build-local cache. Search for {name} alone to list calls by name.")
            elif declarer.lower() != script.lower():
                note = f"{ch.spelled(script)} inherits {name} from {ch.spelled(declarer)}, so this lists every call to that one."
            above = next((s for s in chain[chain.index(declarer) + 1:] if ch.flags_on(s, name)[1]), "") if declarer else ""
            if above:
                shown, above = f"{ch.spelled(declarer)}.{name}", f"{ch.spelled(above)}.{name}"
                note += (" " if note else "") + (
                    f"{shown} replaces {above}. A call listed under {above} runs {shown} when the object's type is "
                    f"{ch.spelled(declarer)}. Search for {above} to see those calls too.")
        spellings = [m["name"] for s in ([local.scripts[declarer.lower()]] if declarer.lower() in local.scripts
                                         else local.scripts.values())
                     for m in s["members"] if m["name"].lower() == name.lower() and m["kind"] != "struct"]
        spellings += [e["name"] for e in ref.by_name.get(name.lower(), [])]
        rows = [] if script and not declarer else find_callers(ch, texts, declarer, (spellings or [name])[0])
    if a.show_source:
        by_file, split = {rel.replace("\\", "/"): text for rel, text in texts}, {}
        for r in rows:
            if r["file"] not in split:
                text = by_file[r["file"]]
                split[r["file"]] = (text.replace("\r\n", "\n").replace("\r", "\n").split("\n"),
                                    pscread.code_lines(text))
            r["source"] = source_line(*split[r["file"]], r["line"])
    n_scripts, by_name = len({r["file"] for r in rows}), sum(r.get("confidence") == "name only" for r in rows)
    if a.json:
        out_json({**meta(ref), "query": query.strip(), "kind": "quest" if a.quest is not None else "function",
                  "sources": os.path.abspath(path), "scripts_read": len(texts), "count": len(rows),
                  "scripts_found": n_scripts, "name_only": by_name, "note": note, "results": rows, "errors": broken})
        return 2 if broken else 0 if rows else 1
    if note:
        print(one_line(note))
    for r in rows:
        if a.quest is None:
            what = f"{r['function']} calls {r['calls']}"
            if r["on_type"] and r["on_type"].lower() != r["calls"].rpartition(".")[0].lower():
                what += f" on {r['on_type']}"
            what += " [name only]" if r["confidence"] == "name only" else ""
        else:
            what = {"call": f"{r['function']} calls {name}.{r['calls']}", "mention": f"{r['function']} uses {name}",
                    "declaration only": f"declares {name} and never uses it",
                    "fragment script": f"fragment script named after {name}"}[r["use"]]
        print(one_line(f"{r['file']}:{r['line']}: {what}"))
        if a.show_source:
            print("    " + one_line(r["source"]))
    def many(k, word):
        return f"{k} {word}" + ("" if k == 1 else "s")
    found = many(len(rows), "call" if a.quest is None else "use") + (" to " if a.quest is None else " of ") + one_line(query.strip())
    print(f"It read {many(len(texts), 'script')} from {path} and found {found}"
          + (f" in {many(n_scripts, 'script')}" if rows else "")
          + (f", {by_name} matched by name only" if by_name else "") + ".")
    if a.quest is not None:
        print("It matches the quest's EditorID as a property or variable name. A script can hold the quest under "
              "another name, which only the plugin shows.")
    for x in broken:
        print(one_line(f"Error: {x}"), file=sys.stderr)
    return 2 if broken else 0 if rows else 1


# ------------------------------------------------------------------ MCP server (stdio, read-only)

MCP_CALLERS_LIMIT = 100
MCP_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MCP_TOOLS = [
    {"name": "papyrus_lookup",
     "description": "Look up a Starfield Papyrus function, event or struct by name (Name or Script.Name). Returns "
                    "the script it is on, its official flags (Latent, Non-delayed, DebugOnly, BetaOnly, "
                    "Inventory-safe), a link to the official Creation Kit wiki page, and the signature when the "
                    "user has run build-local. found=false means the name is not in the official list: do not "
                    "use it unless it comes from a script you can read.",
     "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "papyrus_script",
     "description": "List every function, event and struct on one Starfield Papyrus script, with flags.",
     "inputSchema": {"type": "object", "properties": {"script": {"type": "string"}}, "required": ["script"]}},
    {"name": "papyrus_list_flag",
     "description": "List every Starfield Papyrus function or event with one official flag, optionally on one script.",
     "inputSchema": {"type": "object", "properties": {
         "flag": {"type": "string", "enum": list(FLAGS)}, "script": {"type": "string"}}, "required": ["flag"]}},
    {"name": "papyrus_check",
     "description": "Check .psc or .pex files (or folders) for BetaOnly calls (errors), DebugOnly calls "
                    "(warnings; errors when creations=true, for console players, except Debug.Trace, Debug.Notification and Debug.MessageBox) and Latent calls inside loops. "
                    "Also warns when RegisterForGameplayOptionChangedEvent runs again at every load of a save or "
                    "change of location. "
                    "With library, also report calls that don't fit that version of another author's script "
                    "library. With forms_data, also look up the constant IDs given to Game.GetFormFromFile in the "
                    "plugins they name (missing, deleted or the wrong type for the cast), and list in cast_as "
                    "the CastAs script names, with found=false for a name no known script has (not an error). "
                    "Read-only.",
     "inputSchema": {"type": "object", "properties": {
         "paths": {"type": "array", "items": {"type": "string"}, "minItems": 1},
         "allow": {"type": "array", "items": {"type": "string"},
                   "description": "Script.Name calls never reported, for example Debug.Trace"},
         "creations": {"type": "boolean"},
         "library": {"type": "string", "description": "Folder of the library's .psc or .pex files"},
         "forms_data": {"type": "string", "description": "Folder that holds the plugins (the game's Data folder)"}},
         "required": ["paths"]}},
    {"name": "papyrus_callers",
     "description": "Find what calls a function (name: Name or Script.Name), or uses a quest (quest: its EditorID), "
                    "in the user's own Creation Kit script sources. Pass name or quest, not both. Returns file, line "
                    "and function for each result, never the source line. count is the total; left_out says how many "
                    "rows the limit cut.",
     "inputSchema": {"type": "object", "properties": {
         "name": {"type": "string"}, "quest": {"type": "string"},
         "sources": {"type": "string", "description": "A folder of .psc files or ContentResources.zip (default: found)"},
         "limit": {"type": "integer", "minimum": 1,
                   "description": f"Most results returned (default {MCP_CALLERS_LIMIT})"}}}},
]


def mcp_call(ref, base, name, args):
    """Run one tool through the same code as the --json commands. Returns (result object, is_error)."""
    import io
    ns = argparse.Namespace(**vars(base))
    ns.json = True
    if name == "papyrus_lookup":
        ns.name, fn = str(args["name"]), cmd_lookup
    elif name == "papyrus_script":
        ns.script, fn = str(args["script"]), cmd_script
    elif name == "papyrus_list_flag":
        if args.get("flag") not in FLAGS:
            return {"error": f"flag must be one of {', '.join(FLAGS)}"}, True
        ns.flag, ns.script, fn = args["flag"], args.get("script"), cmd_list
    elif name == "papyrus_check":
        paths = args.get("paths")
        if not isinstance(paths, list) or not paths:
            return {"error": "paths must be a list of .psc or .pex files or folders"}, True
        allow = args.get("allow") or []
        if isinstance(allow, str):
            allow = [allow]
        if not isinstance(allow, list):
            return {"error": "allow must be a list of Script.Name strings"}, True
        ns.paths, ns.allow = [str(p) for p in paths], [str(x) for x in allow]
        ns.creations, ns.strict, fn = bool(args.get("creations")), False, cmd_check
        library, plugins = args.get("library"), args.get("forms_data")
        ns.library = None if library is None else str(library)
        ns.forms, ns.plugins = plugins is not None, None if plugins is None else str(plugins)
    elif name == "papyrus_callers":
        limit = args.get("limit")
        limit = MCP_CALLERS_LIMIT if limit is None else limit
        if type(limit) is not int or limit < 1:
            return {"error": "limit must be a whole number, 1 or more"}, True
        for key in ("name", "quest", "sources"):
            setattr(ns, key, None if args.get(key) is None else str(args[key]))
        ns.show_source, fn = False, cmd_callers
    else:
        return {"error": f"unknown tool {name}"}, True
    buf, err = io.StringIO(), io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = buf, err
    try:
        code = fn(ref, ns)
    finally:
        sys.stdout, sys.stderr = old_out, old_err
    text = buf.getvalue().strip()
    try:
        result = json.loads(text) if text else {}
    except ValueError:
        result = {"output": text}
    if name == "papyrus_callers" and "results" in result:
        result["left_out"] = max(len(result["results"]) - limit, 0)
        del result["results"][limit:]
    if err.getvalue().strip():
        result["messages"] = err.getvalue().strip().splitlines()
    result["exit_code"] = code
    return result, code == 2


def mcp_reply(msg_id, result=None, error=None):
    out = {"jsonrpc": "2.0", "id": msg_id}
    if error is not None:
        out["error"] = error
    else:
        out["result"] = result
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def cmd_mcp(ref, a):
    """A Model Context Protocol server on stdin and stdout: one JSON-RPC message per line."""
    log.info("MCP server ready (data %s, local cache %s)", ref.path, a.local.path if a.local.doc else "none")
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            # MCP messages are UTF-8 on every OS; a name that can't be encoded is escaped, not an internal error
            stream.reconfigure(encoding="utf-8", newline="\n", errors="backslashreplace" if stream is sys.stdout else "strict")
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except ValueError:
            mcp_reply(None, error={"code": -32700, "message": "Parse error"})
            continue
        if not isinstance(msg, dict):
            mcp_reply(None, error={"code": -32600, "message": "Invalid request"})
            continue
        method, msg_id, params = msg.get("method"), msg.get("id"), msg.get("params")
        if params is None:
            params = {}
        log.debug("MCP %s %s", method, json.dumps(params)[:300])
        if msg_id is None:
            continue  # a notification, such as notifications/initialized
        if not isinstance(params, dict):
            mcp_reply(msg_id, error={"code": -32602, "message": "params must be an object"})
            continue
        try:
            mcp_handle(ref, a, method, msg_id, params)
        except Exception as e:  # one bad request must never stop the server
            log.error("MCP request %s failed: %r", method, e)
            mcp_reply(msg_id, error={"code": -32603, "message": f"Internal error: {e}"})
    return 0


def mcp_handle(ref, a, method, msg_id, params):
    """Answer one MCP request that has an id."""
    if method == "initialize":
        asked = params.get("protocolVersion")
        mcp_reply(msg_id, {"protocolVersion": asked if asked in MCP_VERSIONS else MCP_VERSIONS[0],
                           "capabilities": {"tools": {}},
                           "serverInfo": {"name": "sf-papyrus-ref", "version": VERSION},
                           "instructions": "Offline Starfield Papyrus reference. Look a name up before using "
                                           "it; a name that is not found is not in the official list."})
    elif method == "ping":
        mcp_reply(msg_id, {})
    elif method == "tools/list":
        mcp_reply(msg_id, {"tools": MCP_TOOLS})
    elif method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if not isinstance(args, dict):
            mcp_reply(msg_id, error={"code": -32602, "message": "arguments must be an object"})
            return
        try:
            result, is_error = mcp_call(ref, a, name, args)
        except (KeyError, TypeError) as e:
            result, is_error = {"error": f"missing or bad argument: {e}"}, True
        mcp_reply(msg_id, {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                           "structuredContent": result, "isError": is_error})
    else:
        mcp_reply(msg_id, error={"code": -32601, "message": f"Method not found: {method}"})


MOD_FILE_EXTENSIONS = (".esm", ".esp", ".esl", ".ba2", ".zip", ".7z", ".rar", ".strings", ".dlstrings", ".ilstrings",
                       ".pex", ".psc", ".dll")


def out_problem(path, inputs):
    """Why a file this tool would write must not be written (None when it is fine). A log or cache that named a mod
    file, a link to one of the run's own inputs or a stream would destroy it, and the file is opened for writing
    before anything is read."""
    shown = path.rstrip(". ")
    if shown.lower().endswith(MOD_FILE_EXTENSIONS):
        return "is a mod or script file name, which this option never writes"
    if os.name == "nt" and ":" in os.path.splitdrive(path)[1]:
        return "names an alternate data stream (it has a colon)"
    if os.path.isdir(path):
        return "is a folder"
    for other in inputs:
        try:
            if other and os.path.exists(path) and os.path.exists(other) and os.path.samefile(path, other):
                return f"is the same file as {other}, which this run reads"
        except OSError:
            pass
    return None


def run_inputs(a):
    """The files a command line reads, for out_problem."""
    found = [getattr(a, "data", None), getattr(a, "sources", None)]
    if not (getattr(a, "no_local", False) or a.cmd == "build-local"):
        found.append(getattr(a, "cache", None))
    found += list(getattr(a, "paths", None) or [])
    return [x for x in found if x and os.path.isfile(x)]


def setup_logging(a):
    """Warnings always reach stderr; --verbose adds the details; --log writes everything to a file.
    Returns an error message when the log file can't be opened."""
    for h in list(log.handlers):
        log.removeHandler(h)
        h.close()
    log.setLevel(logging.DEBUG)
    log.propagate = False
    class SafeFormatter(logging.Formatter):
        def format(self, record):
            return safe_text(super().format(record))
    fmt = SafeFormatter("%(levelname)s %(message)s")
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.DEBUG if a.verbose else logging.WARNING)
    console.setFormatter(fmt)
    log.addHandler(console)
    if a.log:
        why = out_problem(a.log, run_inputs(a))
        if why:
            return (f"--log {a.log} {why}. Pass --log <a new .log or .txt file in a folder you can write to>.")
        try:
            fh = logging.FileHandler(a.log, mode="w", encoding="utf-8")
        except OSError as e:
            return (f"could not open the log file {a.log} ({e.strerror or e}). "
                    "Pass --log <a file in a folder you can write to>.")
        fh.setFormatter(fmt)
        log.addHandler(fh)
    return None


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output")
    common.add_argument("--quiet", action="store_true", help="leave out the byline on stderr")
    common.add_argument("--verbose", action="store_true", help="log what was read and decided to stderr")
    common.add_argument("--log", help="also write the log to this file")
    common.add_argument("--data", default=DEFAULT_DATA, help="the name list to read (default: the shipped one)")
    common.add_argument("--cache", default=default_cache(),
                        help="the local cache from build-local (default: %(default)s)")
    common.add_argument("--no-local", action="store_true", help="ignore the local cache")
    ap = argparse.ArgumentParser(prog="sf-papyrus-ref", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="store_true", help="show the version and credits")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("lookup", parents=[common], help="find a function or event by name")
    p.add_argument("name", help="Name or Script.Name, for example Notification or Debug.Notification")
    p = sub.add_parser("script", parents=[common], help="list one script's functions and events")
    p.add_argument("script")
    p = sub.add_parser("list", parents=[common], help="list every entry with a flag")
    p.add_argument("--flag", required=True, choices=list(FLAGS))
    p.add_argument("--script", help="only this script")
    sub.add_parser("data", parents=[common], help="show where the shipped list comes from")
    p = sub.add_parser("build-local", parents=[common],
                       help="read your own Creation Kit script sources into a local cache (signatures, parents)")
    p.add_argument("--sources", help="a folder of .psc files or the CK's ContentResources.zip (default: found)")
    p.add_argument("--include-fragments", action="store_true", help="also read Fragments scripts")
    p = sub.add_parser("diff", parents=[common], help="compare the official list with your local sources")
    p.add_argument("--all", action="store_true", help="print every name, not the first 40 of each list")
    p = sub.add_parser("html", parents=[common],
                       help="build a browsable offline website from your own Creation Kit script sources")
    p.add_argument("--sources", help="a folder of .psc files or the CK's ContentResources.zip (default: found)")
    p.add_argument("--out", default=default_site(), help="the folder to write the site to (default: %(default)s)")
    p.add_argument("--include-fragments", action="store_true", help="also add the Fragments scripts")
    p = sub.add_parser("compare", parents=[common],
                       help="compare .psc files with your Creation Kit sources: identical, changed or not from the CK")
    p.add_argument("paths", nargs="+", help=".psc files, folders or zips")
    p.add_argument("--sources", help="a folder of .psc files or the CK's ContentResources.zip (default: found)")
    p.add_argument("--all", action="store_true", help="also list the identical files")
    p = sub.add_parser("check", parents=[common], help="find BetaOnly, DebugOnly and Latent-in-loop calls, and option "
                                                                 "changes registered at every load")
    p.add_argument("paths", nargs="+", help=".psc or .pex files, or folders searched below them")
    p.add_argument("--allow", action="append", metavar="SCRIPT.NAME",
                   help="calls never reported, for example Debug.Trace (repeat, or separate with commas)")
    p.add_argument("--creations", action="store_true", help="report DebugOnly calls as errors (console players), except the Debug logging and on-screen calls (Debug.Trace, Debug.TraceUser, Debug.Notification, Debug.MessageBox ...), which stay warnings")
    p.add_argument("--strict", action="store_true",
                   help="also report a name-only match when only some scripts with that name carry the flag")
    p.add_argument("--library", metavar="FOLDER",
                   help="also report calls that are missing from this version of another author's script library "
                        "(a folder of its .psc or .pex files), or pass other parameters than it takes")
    p.add_argument("--forms", action="store_true",
                   help="also look up the constant IDs given to Game.GetFormFromFile in the plugins they name (missing, "
                        "deleted or the wrong type for the cast) and list CastAs script names no known script has; "
                        "needs --data with the folder that holds the plugins (the game's Data folder)")
    p = sub.add_parser("callers", parents=[common],
                       help="find what calls a function, or uses a quest, in your own Creation Kit script sources")
    p.add_argument("name", nargs="?", help="Name or Script.Name, for example SetStage or Quest.SetStage")
    p.add_argument("--quest", metavar="EDITORID", help="find the scripts that use this quest instead")
    p.add_argument("--sources", help="a folder of .psc files or the CK's ContentResources.zip (default: found)")
    p.add_argument("--show-source", action="store_true",
                   help="also print each source line (it is the script author's text: keep it on your PC)")
    sub.add_parser("mcp", parents=[common], help="run as a read-only MCP server on stdin and stdout (for AI agents)")
    return ap


def version_text():
    return (f"{BYLINE}\nName list: official Starfield Creation Kit wiki categories (names, flags and links only).\n"
            "Free software under the MIT license, with no warranty.")


def main(argv=None):
    ap = parser()
    a = ap.parse_args(argv)
    if a.version:
        print(version_text())
        return 0
    if not a.cmd:
        ap.print_help()
        return 2
    if getattr(a, "forms", False):  # with --forms, --data is the plugins' folder
        a.plugins, a.data = a.data, DEFAULT_DATA
    problem = setup_logging(a)
    if problem:
        print(f"Error: {problem}", file=sys.stderr)
        return 2
    if not a.quiet:
        print(BYLINE, file=sys.stderr)
    try:
        ref = Ref(a.data)
    except DataError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    a.local = Local(a.cache, use=not a.no_local and a.cmd != "build-local")
    return {"lookup": cmd_lookup, "script": cmd_script, "list": cmd_list, "data": cmd_data,
            "build-local": cmd_build_local, "diff": cmd_diff, "html": cmd_html, "compare": cmd_compare,
            "check": cmd_check, "callers": cmd_callers, "mcp": cmd_mcp}[a.cmd](ref, a)


def run():
    """main() for the command line: a reader that stops early (head, Select-Object -First) ends the run quietly."""
    def closed_pipe(e):
        # Windows reports a closed pipe as EINVAL with no file name; a real file error always names its file.
        return isinstance(e, BrokenPipeError) or (e.errno == 22 and e.filename is None)

    def silence():
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except OSError:
            pass
    for stream in (sys.stdout, sys.stderr):  # a name the console's code page can't show is escaped, not a crash
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    sys.stdout, sys.stderr = SafeStream(sys.stdout), SafeStream(sys.stderr)
    try:
        code = main()
    except OSError as e:
        if not closed_pipe(e):
            raise
        silence()
        return 0
    try:
        sys.stdout.flush()
    except OSError as e:
        if not closed_pipe(e):
            raise
        silence()
    return code


if __name__ == "__main__":
    sys.exit(run())
