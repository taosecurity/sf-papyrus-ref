# AGENTS.md: sf-papyrus-ref for AI assistants

These are plain steps for an AI assistant helping someone use sf-papyrus-ref. Every command here was run once on sf-papyrus-ref 0.5.0 before release. The [README](README.md) has the full description.

## 1. What it is for

sf-papyrus-ref is an offline reference for Starfield's Papyrus scripting language.

- **Use it before you write or suggest a Papyrus call.** Look the name up to confirm that it exists, see which script it is on, and see its flags.
  - A name that comes back `found: false` is not on the official list. Don't use it unless you can read the script that defines it, for example the user's own scripts or a script extender's documented source.
- **Use `check` after you change a script.** It reports BetaOnly calls (errors), DebugOnly calls (warnings; they do nothing on Xbox and PlayStation) and Latent calls inside `While` loops. It also warns when `RegisterForGameplayOptionChangedEvent` runs again at every load of a save or change of location: move that call to an event that runs once, such as `OnQuestInit` in a quest script or `OnAliasInit` in an alias script.
- **Use `check --library <folder>`** when a mod calls another author's script library, against the version the user's players will have. **Use `check --forms --data <folder>`** when a script calls `Game.GetFormFromFile`.
- **Use `callers`** to see how the game's own scripts call a function or use a quest, instead of guessing.
- **Don't use it** to decide whether a script compiles. The Papyrus compiler decides that. It also doesn't cover Skyrim or Fallout 4, or script extender (SFSE) functions.

## 2. Prerequisites

- Python 3.11 or newer (tested on 3.11 and 3.13). Standard library only. Windows or Linux.
- Optional, for signatures: the Starfield Creation Kit from Steam, which provides `Tools\ContentResources.zip`.

## 3. Install

Download `sf-papyrus-ref-0.5.0.zip` and `sf-papyrus-ref-0.5.0.zip.sha256` from https://github.com/taosecurity/sf-papyrus-ref/releases, then check the zip:

    certutil -hashfile sf-papyrus-ref-0.5.0.zip SHA256

On Linux, run `sha256sum -c sf-papyrus-ref-0.5.0.zip.sha256` instead. Unzip it (Extract All on Windows makes one folder, `sf-papyrus-ref-0.5.0`; on Linux use `unzip sf-papyrus-ref-0.5.0.zip -d sf-papyrus-ref-0.5.0`) and keep its files together; `sf_papyrus_ref.py` loads `pexread.py`, `pscread.py`, `pluginread.py`, `htmlsite.py`, `data/` and `site-assets/` from its own folder.

## 4. Prove the install works

From the unzipped folder:

    python -I sf_papyrus_ref.py lookup Debug.Notification --no-local

It prints `Debug.Notification  (function)`, then `Flags: DebugOnly`, and exits with code 0. The full test suite is `python -I -m unittest discover -s tests`, and it ends with `OK`.

## 5. Common tasks

- Look a name up, with or without its script (JSON for reading by a program):

      python -I sf_papyrus_ref.py lookup GetValue --json

- Read signatures from the user's own Creation Kit (once; it takes about a second and writes only the cache):

      python -I sf_papyrus_ref.py build-local

  If it says no sources were found, ask the user where the Creation Kit's script sources are, and pass `--sources <folder or ContentResources.zip>`.

- List a script's functions and events:

      python -I sf_papyrus_ref.py script ObjectReference

- List every Latent function:

      python -I sf_papyrus_ref.py list --flag latent

- Check a mod's scripts, letting Debug.Trace through (try the bundled example first):

      python -I sf_papyrus_ref.py check tests/fixtures --allow Debug.Trace

  In `SfprFixture.psc` and `SfprFixture.pex` alike, it finds `Debug.Notification` and `Debug.MessageBox` (DebugOnly; the second is in a property's Set handler), `Utility.Wait` in a loop (Latent) and `Game.Warning` (BetaOnly). In `SfprOptions.psc` and `SfprOptions.pex`, it finds the same `RegisterForGameplayOptionChangedEvent` call twice, once for each event that leads to it. It exits with code 1.

  Pass the mod's whole folder, not single files: a call from one script to another is followed only among the scripts you pass. Pass one version of the mod at a time. When copies of a script differ, the tool doesn't choose between them: calls on it from other scripts are matched by name only or left out, and `copies_that_differ` lists the script and its files.

- Before a Bethesda Creations upload, check with DebugOnly as an error (the Debug logging and on-screen calls, such as `Debug.Trace`, `Debug.TraceUser` and `Debug.MessageBox`, stay warnings, so no `--allow` is needed for them):

      python -I sf_papyrus_ref.py check "<mod folder>" --creations --json

- Find what calls a function, or uses a quest, in the user's own Creation Kit sources (file, line and function; `--sources <folder or zip>` searches something else):

      python -I sf_papyrus_ref.py callers Quest.SetStage --json
      python -I sf_papyrus_ref.py callers --quest <EditorID> --json

  Don't add `--show-source` to output you'll share: the lines are the script author's text. A row marked `name only` may belong to another script. `errors` in the JSON names scripts that couldn't be read fully; the results are still given, and the exit code is 2.

- Hold a mod's scripts against one version of a library it calls (a folder of its `.psc` or `.pex` files):

      python -I sf_papyrus_ref.py check "<mod folder>" --library "<library folder>" --json

  It compares argument counts and names, not types. `not_typed` lists the calls it couldn't check. `not_in_library` names the scripts called that aren't in the library's folder or on the official list: the mod's own scripts, the game's quest scripts and properties that a parent script declares belong there, and one of the library's scripts there means that this version lacks it. A finding's `call` can hold several names joined by `or`, and `library_not_used` lists the library files that weren't used, with the reason. That includes a `.pex` file whose functions (fragments aside), events or parameter counts differ from the `.psc` file that was read instead: tell the user, because the version in the game may be the `.pex`.

- Look up the IDs a mod's scripts give to `Game.GetFormFromFile` (`--data` is the folder that holds the plugins):

      python -I sf_papyrus_ref.py check "<mod folder>" --forms --data "<the game's Data folder>" --json

  `forms_looked_up` gives each ID's `record_type`, and `forms_not_checked` the calls it couldn't check. A finding's `rule` is `form-missing`, `form-deleted`, `form-not-placed` or `form-wrong-type`. A row with `through` was looked up at a call of that function, in its own script or in a checked script that extends it. A script checked as both `.psc` and `.pex` has rows for each file: an error in the `.pex` alone often means that it was compiled from an older source. `cast_as` lists every `CastAs` call as `file`, `line`, `script` (null when it isn't a constant) and `found` (true, false or null): false means no known script has the name, which is never an error. An ID that lands on another real record passes when the cast allows its type.

- Compare the official list with the user's sources:

      python -I sf_papyrus_ref.py diff

- Build a browsable website of the user's Creation Kit scripts (about ten seconds; add `--include-fragments` for all of them):

      python -I sf_papyrus_ref.py html --out "<empty or new folder>"

  It prints the path of `index.html` to open. It refuses a folder that holds files it didn't write. The pages hold Bethesda's script text: tell the user to keep them on their PC or home network, and never upload, commit or publish them yourself.

- Find which of a mod's `.psc` files are Bethesda's scripts, changed or not:

      python -I sf_papyrus_ref.py compare "<mod folder>" --json

  Each result has `file`, `script` (the name on its Scriptname line, or empty), `status` (`identical`, `changed` or `not-in-ck`), `ck_file`, and for changed files `lines_added` and `lines_removed`. A file whose Scriptname line can't be read has an empty `script`, the status `not-in-ck` and a `note` that says so. It exits with 0 when everything is identical, and with 1 otherwise.

## 6. MCP server for Claude Code

Register it once (use the real path of the unzipped folder):

    claude mcp add sf-papyrus-ref -- python -I <folder>/sf_papyrus_ref.py mcp --quiet

It offers five read-only tools:

- `papyrus_lookup` takes `{"name"}`.
- `papyrus_script` takes `{"script"}`.
- `papyrus_list_flag` takes `{"flag", "script"?}`.
- `papyrus_check` takes `{"paths", "allow"?, "creations"?, "library"?, "forms_data"?}`. `library` is the library's folder, and `forms_data` the folder that holds the plugins.
- `papyrus_callers` takes `{"name"?, "quest"?, "sources"?, "limit"?}`: pass `name` or `quest`. It returns at most 100 rows unless `limit` says more; `count` is the total and `left_out` the rows cut. It never returns source lines.

Each returns the same JSON as the matching command with `--json`, plus `exit_code`. The server speaks MCP over stdin and stdout, one JSON-RPC message per line, and makes no network connections.

## 7. Inputs, outputs, exit codes and logs

- **Inputs:** names on the command line; `.psc` and `.pex` files or folders for `check`, and with `--library` or `--forms` a library's folder or the plugins' folder; the Creation Kit's sources (or `--sources`) for `build-local` and `callers`.
- **Outputs:** text on stdout, or JSON with `--json`. JSON includes `author`, `license`, `url`, `version` and `wiki_revision`. A one-line byline goes to stderr unless `--quiet` is given.
- **Exit codes:**
  - `lookup` and `script`: 0 found, 1 not found.
  - `list` and `callers`: 0 some, 1 none.
  - `check`: 0 no errors (warnings are printed but do not fail), 1 errors found.
  - `compare`: 0 all identical, 1 some changed or not from the Creation Kit.
  - `html`, `build-local`, `diff` and `data`: 0 done.
  - Every command: 2 for bad options, unreadable files or no sources.
- **Logs:** `--verbose` prints what was read and decided to stderr, and `--log <file>` writes the same to a file.
- **Cache:** `build-local` writes `%LOCALAPPDATA%\sf-papyrus-ref\local.json` on Windows, or `~/.cache/sf-papyrus-ref/local.json` on Linux. `--cache` changes the path and `--no-local` ignores the cache.

## 8. Limits

- It never changes the user's scripts, plugins or game files. It writes only its cache, the `html` site folder and the `--log` file.
- **Don't share, upload or commit the `html` site.** It holds Bethesda's script text from the user's own install. sf-papyrus-ref does not exist to share Bethesda's proprietary intellectual property: the site is for the game owner's personal, educational use only, and it must not be published, distributed or shared with others. Never put it in a repository, a release, a web page that others can reach or a message.
- It never uploads anything and makes no network connections.
- **Don't share or commit the local cache.** It is made from Bethesda's script sources.
- The shipped list holds names, flags and wiki links only. Without `build-local` there are no signatures, and a call inherited from a script that you don't check is matched by name. Findings marked `name only` are less certain.
- `callers --quest` matches the EditorID as a property or variable name; a quest held under another name isn't found. A name inside a string is never a call.
- `check --library` compares argument counts and names, not types, and doesn't check events. A short name from an imported namespace (`Import MyLib`, then `Tools.Spawn()`) isn't checked, and `not_in_library` lists `Tools` even when the library has `MyLib:Tools`. A function that a script extender adds to a game script, called on a library script that extends it, is reported as missing from the library: confirm it in the extender's sources, then pass `--allow Script.Name`.
- `check --forms` passes an ID that lands on another real record that the cast allows, and doesn't see a property value set in the plugin. It checks a cast only for the game types whose record types it knows (not `Ammo`, `Door`, `Light` or `Terminal`, for example), and follows an ID through one function, from calls in its own script and calls without an object (or through `Self.`) in checked scripts that extend it. There a wrong ID is only a note when that function tests anything before the lookup or has several lookups. A cast of what the function returns (`Fetch(0x800) as Quest`) is checked only when the function's one `Return` is the lookup itself and a wrong ID would be an error there. Calls through a variable or `Parent.` aren't followed. A `CastAs` name is looked for among the checked scripts, the official list, the `build-local` cache and a `--library` folder, so without `build-local` most names show as not found. In a `.psc`, an ID in brackets of its own, an argument given by name and a constant written with `Self.` are listed as not checked.
- A `.psc` script that can't be read (a `Struct` line without a readable name, a `Struct` with no `EndStruct`, or a `;/` comment that is never closed) is an error for `check` and `callers` (exit code 2), and a warning for `build-local` and `html`. A `{` doc comment that is never closed isn't noticed, and what comes after it is skipped without a word. The compiler refuses such a script.
- The warning about option changes registered at every load (`rule` is `repeat-registration` in `--json`) starts from `OnPlayerLoadGame` and `OnLocationChange` only, doesn't follow timers, `CallFunction` names, a property's `Get` or `Set`, or a call on a parent's type to the script that extends it, and doesn't read tests. Read the code on the way that the message names: a call behind an `If` that lets it run only once is fine. A script that calls `UnregisterForGameplayOptionChangedEvent` first gets the warning too, and whether that removes every registration in the save isn't known. When you have read every such warning and all are fine, pass `--allow ScriptObject.RegisterForGameplayOptionChangedEvent`, which hides all of them.
- `check` reads scripts lightly. It is not a compiler, and calls on chained expressions (`a.b.Name()`) are matched by name only.
