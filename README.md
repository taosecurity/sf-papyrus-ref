# sf-papyrus-ref

sf-papyrus-ref answers "does this Papyrus function exist in Starfield, on which script, and is it safe on Xbox?" offline, from the command line, in about a tenth of a second. It also checks your mod's scripts for calls that never work on consoles or should never ship, holds them against a version of another author's library or against the plugins they fetch records from, and finds what calls a function in your own copy of the game's scripts.

Download the latest zip from the [releases page](https://github.com/taosecurity/sf-papyrus-ref/releases), unzip it, open a Command Prompt in the folder and look a name up:

```
sf-papyrus-ref lookup Debug.Notification
```

For AI assistants: step-by-step instructions are in [AGENTS.md](AGENTS.md). They include the MCP server setup for Claude Code.

## Example

Look up a function. This run is on a fresh install, before `build-local`, so it shows the official flags and wiki page but no signature yet:

```
> sf-papyrus-ref lookup Debug.Notification
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Debug.Notification  (function)
  Flags: DebugOnly
  Official page: https://starfield.creationkit.bethesda.net/w/index.php?title=Notification_-_Debug
Run 'sf-papyrus-ref build-local' once to see signatures from your own Creation Kit sources.
```

Check a script. The release zip holds a small made-up test script in `tests\fixtures`, as source (`.psc`) and compiled (`.pex`):

```
> sf-papyrus-ref check tests\fixtures\SfprFixture.psc --allow Debug.Trace
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
tests\fixtures\SfprFixture.psc:8: warning: Debug.Notification is DebugOnly: it does nothing in release builds on Xbox and PlayStation
tests\fixtures\SfprFixture.psc:11: warning: Utility.Wait is Latent and is called inside a loop: each pass waits for it to finish
tests\fixtures\SfprFixture.psc:15: error: Game.Warning is BetaOnly: it is meant for beta builds and should never ship
tests\fixtures\SfprFixture.psc:31: warning: Debug.MessageBox is DebugOnly: it does nothing in release builds on Xbox and PlayStation
It checked 1 file and found 1 error and 3 warnings.
```

## What it does for you

- **It looks up a name.** `lookup` tells you which script has a function, event or struct, gives its official flags and links to its page on the official Creation Kit wiki. A name that isn't on the official list is reported as not found, with near matches. The tool never guesses. The wiki has no pages for the quest and alias functions and events that Bethesda writes in Papyrus, such as `Quest.SetStage`, `Quest.GetStageDone` and `ReferenceAlias.OnLoad`, so the shipped list adds their names from the Creation Kit's sources (marked "no wiki page" in the lookup).
- **It lists a script.** `script Actor` shows every function and event on Actor.
- **It filters by flag.** `list --flag latent` shows every Latent function.
- **It checks your scripts.** `check` reads your `.psc` sources or compiled `.pex` files, and reports:
  - **BetaOnly** calls, as errors. They are meant for Bethesda's beta builds and should never ship.
  - **DebugOnly** calls, as warnings, or as errors with `--creations` (except the Debug logging and on-screen calls (`Debug.Trace`, `Debug.TraceUser`, `Debug.Notification`, `Debug.MessageBox` and the like), which stay warnings). These calls do nothing in release builds on Xbox and PlayStation, so a `Debug.Notification` or `Debug.MessageBox` that the player should see is invisible on a console.
  - **Latent** calls inside a `While` loop, as warnings. The script waits for each one to finish on every pass.
  - **Option changes registered again at every load**, as a warning: a `RegisterForGameplayOptionChangedEvent` call that runs at every load of a save or every change of location.
  - With `--library`, calls that don't fit one version of another author's script library.
  - With `--forms`, `GetFormFromFile` IDs that the named plugin doesn't hold, has deleted or holds as another kind of record than the script casts to, and `CastAs` script names that no known script has.
- **It finds what calls a function.** `callers` searches your own copy of the game's scripts for the calls of a function, or the uses of a quest.
- **It turns your Creation Kit's scripts into a website.** `html` builds a set of pages you open in your browser: search, one page per script with its functions and events, the inheritance tree, every place a function is called from, and the highlighted source. It is made from your own Creation Kit on your own PC and stays there.
- **It tells you which scripts came from the Creation Kit.** `compare` checks a folder of `.psc` files against your Creation Kit's sources: identical, changed (and by how many lines), or not from the Creation Kit at all. Use it on a mod you downloaded to see which of Bethesda's scripts it changes.
- **It helps AI agents.** `mcp` runs a small read-only server that Claude Code and other agents can query, so they look a name up instead of inventing one.

The five flags come from the official wiki: Latent, Non-delayed, DebugOnly, BetaOnly and Inventory-safe. The wiki's [Latent Functions](https://starfield.creationkit.bethesda.net/w/index.php?title=Category:Latent_Functions) and [Non-Delayed Native Functions](https://starfield.creationkit.bethesda.net/w/index.php?title=Category:Non-Delayed_Native_Functions) pages explain the two timing flags.

## Install

sf-papyrus-ref needs Python 3.11 or newer, on Windows or Linux. There's nothing else to install, because it uses Python's standard library only.

1. Install Python 3.11 or newer from [python.org](https://www.python.org/downloads/). On the first screen of the installer, tick **Add python.exe to PATH**. To check that it worked, open a new Command Prompt and type `python --version`. It should print a version number.
2. Download `sf-papyrus-ref-0.5.0.zip` and its `.sha256` file from the [releases page](https://github.com/taosecurity/sf-papyrus-ref/releases).
3. Check the zip. On Windows, run `certutil -hashfile sf-papyrus-ref-0.5.0.zip SHA256` and compare the result with the `.sha256` file. On Linux, run `sha256sum -c sf-papyrus-ref-0.5.0.zip.sha256`.
4. Unzip it. In File Explorer, right-click the zip, choose **Extract All** and pick a folder, for example `C:\Tools`. The zip holds the files directly, so Windows makes one folder named after the zip, `C:\Tools\sf-papyrus-ref-0.5.0`, and nothing is nested inside it. On Linux, run `unzip sf-papyrus-ref-0.5.0.zip -d sf-papyrus-ref-0.5.0`. Keep its files together.
5. Open the unzipped folder in File Explorer, click the address bar at the top, type `cmd` and press Enter. A Command Prompt window opens in that folder, ready for the commands below.
6. Try it:

   ```
   sf-papyrus-ref lookup Utility.Wait
   ```

On Linux, use `./sf-papyrus-ref lookup Utility.Wait`. The launchers simply run `python -I sf_papyrus_ref.py` with your arguments, so `python -I sf_papyrus_ref.py lookup Utility.Wait` works too.

## Words used here

- **Papyrus:** Starfield's scripting language. Scripts are written as `.psc` source files and compiled into `.pex` files that the game runs. A mod's scripts are what make things happen in the game, such as starting a quest or giving an item.
- **Function, event and struct:** a function is something a script can call (`Debug.Notification`), an event is something the game calls on a script when a thing happens (`OnActivate`), and a struct is a small group of named values.
- **Creation Kit (CK):** Bethesda's official editor for making Starfield mods. Its download includes the source of the game's own scripts, in `Tools\ContentResources.zip`.
- **Latent:** a function that makes the script wait until it finishes, such as `Utility.Wait`.
- **DebugOnly and BetaOnly:** functions that work only in debug or beta builds of the game. On Xbox and PlayStation they do nothing.
- **SFSE:** the Starfield Script Extender, which adds features the game lacks, on PC only. Its functions aren't on the official list.
- **Library:** scripts another author publishes for mods to call.
- **FormID and EditorID:** the number and the name a record has in a plugin (an `.esm`, `.esp` or `.esl` file).
- **MCP (Model Context Protocol):** a standard way for AI assistants to call a tool.

## lookup: where a name lives

Give it a name, or a script and a name. The Example above shows a name that exists. A misspelled name is reported as not found, with near matches, and exits with code 1:

```
> sf-papyrus-ref lookup Notifcation
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Notifcation: Not in the official list. It may be a script extender (SFSE) function, a function from another mod's script, or a made-up name. The Papyrus compiler is the final judge.
Did you mean: Notification, OnStoryInfection, GetClassification, IsInFaction, GetLocation
```

## script: everything on one script

`script` lists a script's functions, events and structs, with each one's flags:

```
> sf-papyrus-ref script Utility
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Utility - Functions (25)
  CallGlobalFunction  [Latent, Non-delayed]
  CallGlobalFunctionNoWait  [Non-delayed]
  ExpiryDay
  GameTimeToString
...
  Wait  [Latent]
...
```

## list: everything with one flag

`list --flag` takes latent, nondelayed, debugonly, betaonly or invsafe. Add `--script` to look at one script only:

```
> sf-papyrus-ref list --flag latent --script Utility
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Utility.CallGlobalFunction  (function)
Utility.Wait  (function)
Utility.WaitGameTime  (function)
Utility.WaitMenuPause  (function)
4 entries flagged Latent on Utility.
```

## data: where the list comes from

```
> sf-papyrus-ref data
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Data file: ...\sf-papyrus-ref\data\official-names.json
The list comes from official wiki revision 8392 and was built on 2026-11-24.
It holds 103 scripts, 1401 functions, 540 events and 3 structs.
Flags: Latent 63, Non-delayed 194, DebugOnly 58, BetaOnly 2, Inventory-safe 37
Names and flag categories from the official Starfield Creation Kit wiki (starfield.creationkit.bethesda.net), plus the names of quest and alias functions and events the wiki lacks (origin: sources). Names, flags and links only: no wiki text, no signatures and no game script sources.
```

## build-local: read signatures from your own Creation Kit (recommended)

The shipped list holds names and flags only. Run this once to add signatures and parent scripts from your own Creation Kit:

```
> sf-papyrus-ref build-local
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
It read 1702 scripts (8381 functions, events and structs) from C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
102 of the 103 scripts on the official list are among them.
It saved the local cache to C:\Users\<you>\AppData\Local\sf-papyrus-ref\local.json. The cache stays on this machine, so never share it.
```

(The user name in the cache path is replaced with `<you>`.)

It finds `Tools\ContentResources.zip` in your Steam Starfield folder (in any Steam library) and reads the script sources inside it without extracting them. That takes about a second. It saves a cache to `%LOCALAPPDATA%\sf-papyrus-ref\local.json` on Windows, or `~/.cache/sf-papyrus-ref/local.json` on Linux. The cache is made from Bethesda's files, so keep it on your machine.

- **Steam:** found on its own. The Creation Kit is a free Steam tool ("Starfield Creation Kit").
- **Game Pass:** the Creation Kit ships only on Steam. If you have the sources somewhere else, pass their location with `--sources`.
- **Extracted sources, MO2 or Vortex:** if you unpacked the sources into a folder (for example `Data\Scripts\Source`, or an MO2 mod folder), pass it with `--sources <folder>`. Use the folder that holds `Debug.psc`.

Once the cache exists, these commands improve:

- `lookup` and `script` show each signature, and `lookup` also finds functions on the game's other scripts, such as quest scripts. After `build-local`, the Example lookup gains the line `Signature (your sources): Function Notification(string asNotificationText) native global`.
- `check` follows parent scripts. For example, a call to `MoveTo` on an Actor is matched to `ObjectReference.MoveTo`.
- `diff` compares the official list with your sources (see below).

## diff: the official list against your sources

`diff` shows names and flags present in only one of the two lists. The sources mark more functions DebugOnly than the wiki does, and `check` uses both.

```
> sf-papyrus-ref diff --quiet
This compares the official list (wiki revision 8392) with your sources in C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
Scripts on the official list but not in your sources: 1: Array
Names on the wiki but not in your sources: 2
  Game.EnableFastTravel
  ObjectReference.OnDeath
Names in your sources but not on the wiki: 497
  ActiveMagicEffect.OnActivate
...
```

## callers: what calls this, in the game's own scripts

`callers` searches script sources on your own PC: your Creation Kit's by default, or a folder of `.psc` files or a zip with `--sources`. It gives the file, line and function of every call:

```
> sf-papyrus-ref callers MyRoles.SetReady --sources MyMod\Scripts\Source
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
MyRoles.psc:7: Reset calls MyRoles.SetReady
MyStarter.psc:6: Go calls MyRoles.SetReady
It read 2 scripts from MyMod\Scripts\Source and found 2 calls to MyRoles.SetReady in 2 scripts.
```

`--quest <EditorID>` instead finds the scripts that use a quest, and what they do with it:

```
> sf-papyrus-ref callers --quest MyQuest01 --sources MyMod\Scripts\Source
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
MyStarter.psc:6: Go calls MyQuest01.SetReady
MyStarter.psc:7: Go calls MyQuest01.Start
It read 2 scripts from MyMod\Scripts\Source and found 2 uses of MyQuest01 in 1 script.
It matches the quest's EditorID as a property or variable name. A script can hold the quest under another name, which only the plugin shows.
```

(`MyMod\Scripts\Source` is a made-up folder.) Fragment scripts, where quest stage code lives, are always read.

- `callers Script.Name` for a function the script inherits searches the parent's function and says so. In a mod's folder, that needs `build-local` to have run once. Each line also shows the object's own type when it differs. When the script replaces a parent's function with its own, `callers` says so: a call listed under the parent's function can run the script's own.
- `--quest` matches the EditorID as a property or variable name, and the fragment scripts named after the quest. A quest held under another name shows only in the plugin. Any `Something.MyQuest01` counts as a use, also when it is a struct's member of that name.
- A call through another object (`A.B.Name()`), a function's return value or a property the parent script declares is marked `[name only]`.
- A name inside a string, such as `CallFunction("Name")`, is never a call.
- It prints no source lines unless you add `--show-source`. Those lines are the script author's text: keep them on your PC.
- `--json` gives every result with `count`, `scripts_found`, `name_only` and `errors`.
- A script that can't be read (a `Struct` line without a readable name, a `Struct` with no `EndStruct`, or a `;/` comment that is never closed) is named in an error after the results, and `callers` ends with exit code 2, also with `--quest`.

## html: browse your Creation Kit's scripts as a website

`html` reads the script sources from your own Creation Kit and writes a website you open in your browser. It needs no internet and no server.

```
> sf-papyrus-ref html
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
It read 1702 scripts (8381 functions, events and structs) from C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
It linked 30075 calls to the function they reach.
It wrote 1705 pages to C:\Users\<you>\AppData\Local\sf-papyrus-ref\site. Open C:\Users\<you>\AppData\Local\sf-papyrus-ref\site\index.html in your browser.
These pages hold Bethesda's script text from your own install: keep them on your PC or home network, and never publish them.
```

(The user name in the path is replaced with `<you>`.) It takes about ten seconds. The site has:

- **A front page explains the scripts.** It says what a script is and how the game uses it, names the game and Creation Kit versions and the content the sources cover, walks through one short script line by line, and describes each folder. Its What's new list shows which scripts were added, removed or changed since the last build.
- **Search sits at the top of every page.** Type part of a name, or `Script.Name`, and press Enter. Press `/` to jump to the box.
- **Each script has its own page.** The page shows its parent scripts and the scripts that extend it, its functions, events and structs with their declarations and flags, its properties and states, what it inherits, and the highlighted source with line numbers.
- **Each function lists where it is called.** A line such as "3 places call this function" opens the list, with links to the exact lines. A call is listed when its object's type is clear from the source. Calls through a chain such as `a.b.Name()` can't be placed, so the lists can be short.
- **The site also has an A-Z list** by folder and an **inheritance tree**.

Options:

- `--include-fragments` also adds the quest, scene, topic and terminal fragment scripts. That makes about 5,000 scripts instead of about 1,700.
- `--out <folder>` writes the site somewhere else. The tool refuses a folder that already holds files it didn't write, so it never overwrites anything of yours. Run it again into the same folder to rebuild it, for example after a Creation Kit update.
- `--sources <folder or zip>` reads sources from somewhere other than the Steam Creation Kit, as with `build-local`.

> **Warning:** sf-papyrus-ref does not exist to share Bethesda's proprietary intellectual property. The site it builds is intended solely for the use of the person who owns the game and builds it from their own Creation Kit. It is a representation of game content for personal, educational purposes, and it must not be published, distributed or shared with others.

The pages hold Bethesda's script text, so **keep them on your PC or your home network and never publish them**. Every page says so in its header, and each page tells search engines not to index it. Each page's footer links back to this repository, and the front page explains how the site was made and how to build your own. To serve them on your home network, copy the folder to any web server. The pages work under a strict Content-Security-Policy (`script-src 'self'`), because they have no inline scripts.

## compare: which scripts came from the Creation Kit

`compare` checks `.psc` files (files, folders or zips) against your Creation Kit's sources. It matches each script by its `Scriptname` line. Only a file with no `Scriptname` line is matched by its file name, so your own script that happens to share a file name with one of Bethesda's is reported as not from the Creation Kit. Line endings and trailing spaces don't count as changes.

```
> sf-papyrus-ref compare MyMod\Scripts\Source --all
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
identical  MyMod\Scripts\Source\Debug.psc
not in CK  MyMod\Scripts\Source\MyQuestScript.psc  (Scriptname MyQuestScript)
changed    MyMod\Scripts\Source\Utility.psc  (+4 -0 lines against Scripts/Source/Utility.psc)
It compared 3 scripts with C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip: 1 is identical, 1 is changed and 1 is not from the Creation Kit.
```

- Without `--all`, identical files are left out of the list. They are still counted.
- A **changed** script is a copy of one of Bethesda's scripts with edits. When two mods change the same script, they conflict: only one compiled copy can be in the game's folder, and the mod your mod manager installs last wins.
- `--json` gives every result, with the lines added and removed.
- A file whose `Scriptname` line is there but can't be read (for example `Scriptname Foo.Bar`) is reported as not from the Creation Kit, with a note that says so. It is never matched by its file name.
- It compares against the fragments too, so it always reads all of your Creation Kit's scripts.

## check: check your scripts

```
sf-papyrus-ref check "C:\MyMod\Scripts\Source" --allow Debug.Trace
```

The Example above shows its output on the bundled test script.

- Give it files or folders (folders are searched below them), holding `.psc` sources or compiled `.pex` scripts.
- Give it your mod's whole folder. It uses all the scripts there, so it can match a call on one of your own scripts to that script's own function, and follow calls from one script to another. Your own scripts count as they are in the files you check, also when `build-local` has read an older version. A `.pex` holds no flags: without its `.psc` in the same place, it gets those that `build-local` read. For a copy of a game script on the official list that `build-local` has read, the flags of the game's own version count.
- Check one version of your mod at a time. When the run holds copies of a script that differ in their functions, flags or parent, such as two versions of your mod or a backup, the tool matches calls as 0.4.1 did: it uses none of your other scripts. With `--library`, it uses the first copy it reads, and with `--forms` alone, it uses that copy for the form lookups and casts only. A note names the scripts (`copies_that_differ` in `--json`), and the warning about option changes isn't followed through them. The note also names copies that differ only in calls that lead to a registration for option changes; then only the warning about option changes is affected. A `.psc` and its `.pex` are one copy when they declare the same and are in the same folder, not counting folders named `Source` and `User`, so `Scripts\Source\User\X.psc` goes with `Scripts\X.pex`.
- `--allow Script.Name` never reports that call. `--allow Debug.Trace` suits mods that log on purpose, because a Trace that vanishes on a console does no harm. Repeat the option, or separate names with commas.
- `--creations` makes DebugOnly calls errors, except the Debug logging and on-screen calls (`Debug.Trace`, `Debug.TraceUser`, `Debug.OpenUserLog`, `Debug.Notification`, `Debug.MessageBox` and the like): consoles simply ignore those, so they stay warnings (as in `sf-mod-check release --profile creations`), and a mod that shows its messages behind a debug switch passes without `--allow`. Any other DebugOnly call, such as `Debug.QuitGame`, is an error. Use it before you publish to Bethesda Creations, where console players will run your mod.
- `--json` writes the findings for a script or a build step.
- A finding marked `[name only]` was matched by its name alone, because the tool could not tell the object's type. Run `build-local` for exact matches. `--strict` also reports names that only some scripts flag.
- It is a light reader, not a compiler. The Papyrus compiler stays the final judge of whether a script is correct.
- A `.psc` script with a `Struct` line without a readable name, a `Struct` with no `EndStruct`, or a `;/` comment that is never closed can't be read. `check` says so with the file and the line, gives no findings for that script and ends with exit code 2. A `{` doc comment that is never closed isn't noticed, and what comes after it is skipped without a word. The compiler refuses such a script.

### Option changes registered at every load

Each call of `RegisterForGameplayOptionChangedEvent` adds one more registration, and the save keeps them all. A script that calls it at every load is then told many times about one change of an option. `check` warns about such a call and shows the way there:

```
> sf-papyrus-ref check tests\fixtures\SfprOptions.psc
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
tests\fixtures\SfprOptions.psc:14: warning: ScriptObject.RegisterForGameplayOptionChangedEvent is called again at every load of a save: SfprOptions.Actor.OnPlayerLoadGame > SfprOptions.Refresh. The save keeps every registration, so one option change then runs OnGameplayOptionChanged many times. Call it in an event that runs once, such as OnQuestInit in a quest script or OnAliasInit in an alias script
It checked 1 file and found 0 errors and 1 warning.
```

- It starts from the events `OnPlayerLoadGame` and `OnLocationChange`, a script's own or another object's (`Actor.OnPlayerLoadGame`), and follows the calls through the functions of the scripts you check. It doesn't start from other events, such as `OnLoad`, and doesn't follow a timer, a name in `CallFunction("Name")` or a property's `Get` or `Set`. A call on a variable of a parent's type goes to the parent's function, not to that of a script that extends it.
- It doesn't read the tests around a call. A call behind an `If` that lets it run only once gets the warning too. So does a script that calls `UnregisterForGameplayOptionChangedEvent` first: whether that removes every registration the save holds isn't known to us. `--allow ScriptObject.RegisterForGameplayOptionChangedEvent` turns the warning off.
- `[name only]` means that the tool couldn't tell the type of an object on the way, and followed the function's name.

## check --library: will my script work with that version of a library?

Your mod calls another author's script library, and the library has more than one version. `--library` takes a folder that holds one version's `.psc` or `.pex` files, and reports as an error each call to a function that version doesn't have, or that takes other parameters there:

```
> sf-papyrus-ref check Patch --library Library
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Patch\MyPatch.psc:4: error: CoolLib.Spawn is called with 2 argument(s); the library's version takes 1: Function Spawn(int aiCount) native global
Patch\MyPatch.psc:5: error: CoolLib.Despawn is not in this version of the library
It checked 1 file and found 2 errors and 0 warnings.
It held 2 calls against 1 script in Library; 0 calls could not be typed.
```

(`Patch` and `Library` are made-up folders: your scripts, and the library's.)

- The limits: it compares the number of arguments and the names of named arguments, **not their types**. It doesn't check your `Event` signatures against what the library sends, and that covers callback functions that a library calls by name.
- A compiled `.pex` library keeps no default values, so a `.psc` call that passes too few arguments goes unseen there. When the folder holds both, the `.psc` file is read. When the two declare other functions or events, or other numbers of parameters, a note names both files and up to five of the names. It compares nothing else, such as parameter types, and leaves out the functions that the compiler adds and the Creation Kit's fragment functions (`Fragment_...`).
- A script in the library replaces the official list's names for that script.
- A library file that isn't used gets a note that says why and which copy was used, for example when the folder holds two versions side by side. Give `--library` one version's folder. `--json` lists these in `library_not_used`.
- A function that is called without an object and is missing can name several scripts, such as `LibA.Go or LibB.Go`: the nearest of your script's parents that is in the library, and each library script that it imports. `--allow` with any one of the names leaves the call out.
- A call whose object's type isn't known, or that leads to a script it can't find, is listed as a `note:` and not checked. A script that it can't find can be one this version of the library lacks altogether, a parent or an Import. When the type isn't known and only scripts outside the library have a function of that name, there's no note.
- It knows the scripts you check, the library's and the ones in your `build-local` cache, so give it your mod's whole folder.
- When your scripts call a script that isn't in the library's folder or on the official list, the last line names that script. Your mod's own scripts and the game's quest scripts belong in that line, and so do the properties a parent script declares, because it can't tell those from a script's name. **If it names one of the library's scripts, this version of the library lacks it.**
- When a script imports a whole namespace (`Import MyLib`), a call by the short name, such as `Tools.Spawn()` for `MyLib:Tools`, is listed as a `note:` and not checked, and the last line names `Tools` even when the library has `MyLib:Tools`. Write `MyLib:Tools.Spawn()` to have it checked.
- A script extender can add functions to the game's own scripts, and your `build-local` cache doesn't have those. Calling one on a library script that extends such a game script is reported as `is not in this version of the library`, although it can work in the game. `--allow Script.Name` leaves that call out.

## check --forms: do the IDs my script fetches exist?

`Game.GetFormFromFile` returns None, with no compile error, when its ID is wrong. `--forms` looks each constant ID up in the plugin the call names. Here `--data` is the folder that holds the plugins, usually the game's `Data` folder:

```
> sf-papyrus-ref check Forms --forms --data Data
sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
Forms\MyForms.psc:5: error: Game.GetFormFromFile(0x000999, "MyMod.esm") returns None: MyMod.esm has no record with that ID
Forms\MyForms.psc:6: error: Game.GetFormFromFile(0x000802, "MyMod.esm") as ObjectReference gives None: that ID holds record type MISC, not a reference placed in the world
It checked 1 file and found 2 errors and 0 warnings.
It looked up 3 GetFormFromFile calls in 1 plugin; 0 calls could not be checked.
```

(`Forms` and `Data` are made-up folders with a made-up script and plugin.) It reports an error when the plugin has no record with that ID, when the plugin only changes another plugin's record, when it marks the record as deleted, and when the record can't be the type that the result is cast to, such as `as Quest` on a placed reference. A type of your mod is followed to the game's type that it extends. It reads plugins and never changes them.

An ID or plugin name that a function of your script takes as a parameter is looked up at each call of that function, when the function doesn't change the parameter and the script has only one function of that name.

The calls are those in the same script, and those made without an object (or through `Self.`) in a checked script that extends it and has no function of that name of its own. Every script in the line of parents between the two must be among the ones being checked. This follows one level only. The function's own line is still listed as not checked, because another script can call it too.

When you check a script's `.psc` and its `.pex`, each file's calls are looked up, so an ID that is wrong in both is reported for both. An error for the `.pex` alone often means that it was compiled from an older source: compile the script again and repeat the check. When the paths hold two copies of a `.psc` that others extend, such as a backup folder, calls are followed through the first copy read only. Check one copy of your scripts.

A parameter that a call leaves out takes its default, when that is a literal; after an argument given by name, no default is filled in. A `.pex` keeps no defaults, so when a `.psc` calls a function that was read from a `.pex`, a call that leaves the ID or the plugin name out isn't looked up.

When such a function tests anything before the lookup (with `If`, `While`, `&&` or `||`), or has more than one lookup, a wrong ID is a `note:`, not an error: the function may not make that lookup at that call. The note says what would be wrong.

A cast inside the function is checked. A cast of what the function returns, such as `Fetch(0x800) as Quest`, is checked too, but only when the function's one `Return` statement is the lookup itself (with or without casts), and the function neither tests anything before the lookup nor has a second one. In any other case that cast gets no note. A function whose lookup takes no parameter is looked up at its own line only, so a cast of what it returns isn't checked either.

`--forms` also looks at the script name given to `CastAs`, which is how a script reaches another mod's script without building against it. A name that isn't among the scripts you check, the official list, your `build-local` cache and a `--library` folder is listed at the end. That is never an error.

The limits:

- **An ID that lands on another real record passes, unless the cast rules that record out.** A large plugin holds millions of placed references, so a small typo often lands on one. `--json` lists each looked-up record's type (`record_type`), so you can see what you got.
- Only an ID and plugin name that are constants in the script are looked up: a literal, a `Const` variable or property, or (in `.psc`) an `AutoReadOnly` property. A sum, or (in `.pex`) an `AutoReadOnly` property, is listed as not checked. So is an ID that goes through two functions or through a function that changes it. A call through a variable of the script's own type or of a type that extends it (`akOther.Fetch(0x999)`), through the name of a parent script (`MyBase.Fetch(0x999)`, for a global function) or through `Parent.` isn't looked up and gets no note of its own. Calls in scripts that don't extend the function's script, or that you don't check along with it, aren't looked up either.
- In a `.psc`, an ID in brackets of its own (`(0x800)`), an argument given by name (`aiFormID = 0x800`) and a constant written with `Self.` are listed as not checked too, with the reason "not a constant". Write the ID or the constant's name plainly to have it looked up.
- A property value set in the plugin, over the script's default, isn't seen.
- A plugin that isn't in the folder, or a plugin it needs that isn't, is listed as not checked, not as an error.
- An ID below 0x800 that `Starfield.esm` doesn't hold, such as the player's (0x14), is listed as not checked: the game itself holds those.
- A cast is checked only for the game types whose record types the tool knows. Some, such as `Ammo`, `Door`, `Light` and `Terminal`, are not among them. A cast to one of those, or to a script whose parents it can't find, is listed as not checked. Give it your mod's whole folder, and run `build-local` once.
- For `CastAs`, without a `build-local` cache most names are listed as not found. So are a DLC's scripts that your Creation Kit's sources lack, and Fragments scripts unless `build-local` ran with `--include-fragments`. A name passed through a function's parameter is listed as not checked and isn't followed.

## Use it from Claude Code (MCP)

Add it once (use the folder where you unzipped it):

```
claude mcp add sf-papyrus-ref -- python -I C:\Tools\sf-papyrus-ref\sf_papyrus_ref.py mcp --quiet
```

The agent then has five read-only tools: `papyrus_lookup`, `papyrus_script`, `papyrus_list_flag`, `papyrus_check` (which also takes a library folder and a plugin folder) and `papyrus_callers`. A good line for your project's `CLAUDE.md` is "Look up every Papyrus function with papyrus_lookup before using it, and run papyrus_check on scripts you change." Other MCP clients start the same command.

## Commands and exit codes

| Command | What it does | Exit code |
|---|---|---|
| `lookup <Name or Script.Name>` | Where a name lives, its flags, its page, its signature | 0 found, 1 not found |
| `script <Script>` | Every function, event and struct on a script | 0 found, 1 not found |
| `list --flag <flag> [--script X]` | Every entry with a flag (latent, nondelayed, debugonly, betaonly, invsafe) | 0 some, 1 none |
| `data` | Which wiki revision the shipped list comes from | 0 |
| `build-local [--sources <path>]` | Builds the local cache from your Creation Kit sources | 0 done |
| `diff [--all]` | The official list against your sources | 0 done |
| `html [--out <folder>] [--include-fragments]` | A browsable website of your Creation Kit's scripts | 0 done |
| `compare <paths> [--all]` | `.psc` files against your Creation Kit's sources | 0 all identical, 1 some changed or not from the CK |
| `check <paths> [--allow X] [--creations] [--strict] [--library <folder>] [--forms --data <folder>]` | BetaOnly, DebugOnly and Latent-in-loop calls, option changes registered at every load, and with `--library` or `--forms`, library and ID errors | 0 no errors (warnings are printed), 1 errors found |
| `callers <Name or Script.Name> \| --quest <EditorID> [--sources <path>] [--show-source]` | What calls a function or uses a quest in your own sources | 0 some, 1 none |
| `mcp` | Read-only MCP server on stdin and stdout | 0 when the client closes it |

Exit code 2 always means a problem with the input: a bad option, a file that could not be read, or no sources found. `check` and `callers` can print results before they end with 2. `build-local` and `html` only warn about a script that can't be read (see `check` above), and go on.

Every command takes `--json`, `--quiet` (no byline), `--verbose`, `--log <file>`, `--cache <file>`, `--no-local` and `--data <file>` (another name list; with `check --forms`, `--data <folder>` is the plugins' folder instead). `--version` shows the version and credits.

## Logs

If something goes wrong, run the same command with `--verbose` to see on screen what it read and decided, or with `--log sf-papyrus-ref.log` to save that to a file. The log names every file read and every call it matched by name only. It can show your user folder and Steam library paths, so read it before you post it.

## What is in the data, and what isn't

`data/official-names.json` lists, for each official Papyrus function, event and struct: its name, its script, its kind, its flags and a link to its official wiki page. The flags are the official wiki's category pages, and the list was built with `tools/build_names.py` from wiki revision 8392.

The tool ships **no** text from the wiki, **no** signatures and **no** script sources. Signatures appear only after you run `build-local`, and the website appears only after you run `html`. Both come from the copy of the Creation Kit on your own machine.

## Known limits

- When one run of `check` holds copies of a script that differ in their functions, flags or parent, every script in that run is checked as 0.4.1 did, with more matches by name only. Check one version of your mod at a time.
- A non-Auto property's `Get` and `Set` handlers are read as script members, so they show in `diff` and `script` for scripts with full properties. `check --library` also takes them for functions of the library's script. If that script has a real function named `Get` or `Set` too, a call of it can be held against the property's handler, and a right call can be an error.
- In a `.pex`, the handler of a custom event whose own name ends in `_OnPlayerLoadGame` or `_OnLocationChange` is taken for the game's event, so it can get the warning about option changes by mistake. The `.psc` is read right.
- After a string that isn't closed on its line, later line numbers are one too low. Such a script doesn't compile.
- An explicit `Self.Name()` call also looks through the script's Import lines.
- In `html`, array methods (`Find`, `Clear` and others) are looked up on the element type, not on Array, so the call index can link such a call to the wrong script.
- The release zip's `sf-papyrus-ref.cmd` has LF line endings; cmd.exe runs it fine.
- With `--strict`, an `--allow` entry for one script's function also hides a same-named function on other scripts.
- A character the Windows console's code page can't show (such as Japanese text) is written as a `\uXXXX` escape, never a crash.
- A `--data` or `--cache` file is checked only for its overall shape. A hand-edited file with the right outline but wrong entries inside can still stop the tool with an error message and a traceback. Files the tool wrote itself are fine.
- A line break inside a name given on the command line is escaped in `check` findings, but can still start a new line in the `--log` file and in some `Did you mean` lines.

## Similar tools

- [Papyrus Index](https://papyrus.bellcube.dev/) by BellCube is a searchable site for Papyrus in several games. Its Starfield data is from game version 1.15.216.
- [Starfield.Script(Reference) HTML App](https://www.nexusmods.com/starfield/mods/18170) on Nexus Mods is a ready-made offline page for browsing Starfield's scripts. `html` builds a similar site from your own Creation Kit instead, so it always matches your version.
- [papyrus-tools](https://github.com/Kiyozz/papyrus-tools) by Kiyozz is a Papyrus linter, formatter and language server.
- Bethesda's VS Code extension (in the Creation Kit's `Tools\VSCodePapyrusAddon`) and [Papyrus Language Tools](https://github.com/joelday/papyrus-lang) give completion and hover help while you edit.
- The [official Creation Kit wiki](https://starfield.creationkit.bethesda.net/) has the full description of every function.

## Updates

When Bethesda updates the wiki, a new release of the name list follows. `sf-papyrus-ref data` shows which revision you have. Maintainers rebuild the list with `python -I tools/build_names.py --mirror <saved copy of the wiki> --diff`.

## Found a mistake?

Open an issue: https://github.com/taosecurity/sf-papyrus-ref/issues

## Credits and License

- sf-papyrus-ref is by Richard Bejtlich. It uses only the [Python](https://www.python.org/) standard library.
- The function and event names and their flags are from Bethesda's [official Starfield Creation Kit wiki](https://starfield.creationkit.bethesda.net/).
- The `.pex` reader is adapted from [sf-pex-tools](https://github.com/taosecurity/sf-pex-tools).
- Starfield, the Creation Kit and Papyrus belong to Bethesda Softworks. This is a community tool, and Bethesda neither made nor endorses it.
- [PRIVACY.md](PRIVACY.md) says what the tool reads and writes.

sf-papyrus-ref is free software under the [MIT License](LICENSE), with no warranty.
