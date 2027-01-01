# Changelog

## 0.5.0 (2027-01-01)

`check` can report more than 0.4.1 does for the same scripts. Run your checks again.

### New

- **`check` warns when a script registers for option changes at every load.** Each call of `RegisterForGameplayOptionChangedEvent` adds one more registration, and the save keeps them all, so one option change then runs `OnGameplayOptionChanged` many times. The warning names the event and the functions on the way from it to the call. It follows calls from `OnPlayerLoadGame` and `OnLocationChange`, also from one of your scripts to another. `--allow ScriptObject.RegisterForGameplayOptionChangedEvent` turns it off.

### Fixes

- **`check`, `callers`, `html` and `build-local` read an event whose sender has a namespace**, such as `Event MyMod:Sender.OnReady(...)`. 0.4.1 has this bug: in a `.psc` file it skips the whole event without a word, so the calls in it are neither checked nor found.
- **`check` uses the other scripts that it checks.** A call on one of your own scripts is matched to that script's own function when the tool can tell the object's type. 0.4.1 has this gap without `--library`: it matches such a call by name only, so `Other.Trace("...")` on your own script with a `Trace` function gets the warning about `Debug.Trace`. Such false warnings are gone where the tool can tell the object's type. A call through a property that a parent script declares, a function's result or a chain such as `a.b.Trace()` is still matched by name and marked `[name only]`. A call of your own function that is marked `DebugOnly` in a parent script or another script of yours now gets that warning, which is an error with `--creations`.
- **`check` judges your own scripts as they are now.** 0.4.1 has this bug when `build-local` has read one of your scripts: it goes by the flags that the script had then. A `.pex` holds no flags: without its `.psc` in the same place, it still gets those that `build-local` read.
- **`check` says when the run holds copies of a script that differ in their functions, flags or parent**, such as two versions of your mod. A note names the scripts (`copies_that_differ` in `--json`), and calls are then matched as in 0.4.1. The note also names copies that differ only in calls that lead to a registration for option changes; then only the warning about option changes is affected. Check one version at a time.
- **`check` reads a file once when you name it twice.** 0.4.1 reports its findings twice.
- **`check` reads a `.pex` file that tests an array's type**, such as `akThings is Form[]`. 0.4.1 has this bug: it says `unknown value type 8`, checks nothing in that file and ends with exit code 2.

### Example

The release zip holds this made-up script.

    > sf-papyrus-ref check tests\fixtures\SfprOptions.psc
    sf-papyrus-ref 0.5.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    tests\fixtures\SfprOptions.psc:14: warning: ScriptObject.RegisterForGameplayOptionChangedEvent is called again at every load of a save: SfprOptions.Actor.OnPlayerLoadGame > SfprOptions.Refresh. The save keeps every registration, so one option change then runs OnGameplayOptionChanged many times. Call it in an event that runs once, such as OnQuestInit in a quest script or OnAliasInit in an alias script
    It checked 1 file and found 0 errors and 1 warning.

## 0.4.1 (2026-12-22)

A script that passed 0.4.0 can get an error from 0.4.1, because more of it is checked. Run your checks again.

### Fixes

- **`check` and `callers`: a `;/` comment that is never closed is an error that names the file and the line.** 0.4.0 has this bug: it ends with exit code 0 and hides every call after the comment's start, a call that the library lacks included.
- **`check` and `callers`: a `Struct` line without a readable name, such as `Struct Pair extra`, is an error that names the file and the line.** 0.4.0 has this bug: it reads the struct's members as the script's own, so a member with a property's name changes that property's type, and `check --library` can pass a call that the library lacks. The compiler refuses both kinds of script. Both now end `check` and `callers` with exit code 2, and `build-local` and `html` print a warning and go on.
- **`callers --quest` names a script that can't be read and ends with exit code 2.** 0.4.0 has this bug: it says nothing about such a script and ends as if it had read it all. Such a script also gets no `declares it and never uses it` row, because the use may be in the unread part.
- **`callers --quest` no longer lists the declaration of a struct's member as the quest.** 0.4.0 has this bug: a member with the quest's EditorID as its name is listed as `declares MQ1 and never uses it`. A line that uses such a member, `myPair.MQ1`, is still listed.
- **`callers --show-source` stops at a block comment that starts after the call.** 0.4.0 has this bug: when the comment's first line ends in a backslash, it prints the following lines of the comment as part of the call.
- **`check --library` notes a `.pex` file that differs from the `.psc` file of the same script.** The `.psc` file is still the one that is read. The note names both files and the functions or events that one lacks or declares with another number of parameters (`library_not_used` in `--json`). 0.4.0 has this gap: it leaves the `.pex` file out without a word.
- **`check --forms` uses the default of a wrapper function's parameter.** With `Form Function Fetch(Int aiID, String asPlugin = "MyMod.esm")`, the call `Fetch(0x800)` is now looked up. 0.4.0 has this gap: it lists the function's own line as not checked and looks nothing up.
- **`check --forms` follows a wrapper function's calls from checked scripts that extend its script.** The call is one without an object, or through `Self.`, in a script that has no function of that name of its own. A script's `.psc` and `.pex` are each followed, so a corrected source doesn't hide a wrong ID in a `.pex` that wasn't compiled again. 0.4.0 has this gap: it looks up only the calls in the function's own script.
- **`check --forms` judges each cast in a chain.** 0.4.0 has this bug: it checks the first cast only, so `(Game.GetFormFromFile(...) as Form) as Quest` passes on a record that is no quest.
- **`check --forms` checks a cast of what a wrapper function returns, such as `Fetch(0x802) as Quest`,** when the function's one `Return` is the lookup itself and a wrong ID would be an error there. 0.4.0 has this gap: it passes such a cast without a note.
- **`check --forms` no longer takes a later cast of a variable for a cast of the lookup in an optimized `.pex`** (one compiled with the compiler's `-optimize` option). In `Form found = Game.GetFormFromFile(...)` and then `Quest work = found as Quest`, the second line only tests what the form is. 0.4.0 has this bug: it reports that test as an error when the record is no quest, though not in the `.psc`.

### Example

The scripts and the plugin here are made up. `MyMod.esm` holds a MISC record at 0x802 and nothing at 0x998 or 0x999. `MyMoreForms` extends `MyForms`. 0.4.0 finds no error here.

    > sf-papyrus-ref check Forms --forms --data Data
    sf-papyrus-ref 0.4.1 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Forms\MyForms.psc:6: error: Game.GetFormFromFile(0x000999, "MyMod.esm") returns None: MyMod.esm has no record with that ID (called through Fetch)
    Forms\MyForms.psc:7: error: Game.GetFormFromFile(0x000802, "MyMod.esm") as Quest gives None: that ID holds record type MISC, not QUST (called through Fetch)
    Forms\MyMoreForms.psc:3: error: Game.GetFormFromFile(0x000998, "MyMod.esm") returns None: MyMod.esm has no record with that ID (called through Fetch)
    Forms\MyForms.psc:8: error: Game.GetFormFromFile(0x000802, "MyMod.esm") as Quest gives None: that ID holds record type MISC, not QUST
    Forms\MyForms.psc:3: note: this GetFormFromFile call was not checked: its ID and plugin name are parameters of Fetch, so only the calls of Fetch in this script and in the checked scripts that extend it were looked up
    It checked 2 files and found 4 errors and 0 warnings.
    It looked up 4 GetFormFromFile calls in 1 plugin; 1 call could not be checked.

## 0.4.0 (2026-12-22)

### Fixes

- **`check` and `callers`: a struct member no longer changes a property's type.** When a script had a struct with a member of the same name as one of its properties, the calls on that property were read as calls on the member's type. `check --library` could then pass a call that the library lacks, with exit code 0 and no note, and `callers` could name the wrong script. `check` without `--library` could leave out the warning about a Latent call in a loop. 0.3.0 has this bug, and 0.2.0 has it in `check`. If you checked a script that has a struct with one of them, check it again with 0.4.0.
- **A comment inside a line, `Struct;/ note /;MyPair`, is read as a space, as the compiler reads it**, also when the comment runs over two lines. 0.3.0 joins the words around it, so it misses that struct, function or call, or it ends the statement at the comment's line break.
- **A type whose name starts with `EndStruct` or `EndState`, such as `EndStructure`, no longer ends the struct or the state it is used in.** In 0.3.0, a struct with such a member changes a property's type as above, and `html` leaves the state out of a function's place.
- **A struct is no longer taken for a function of the same name.** In 0.3.0, `check --library` passes a call to a function that the library lacks when the script has a struct of that name. When a library's script has a struct and a function of one name, it holds the calls against the struct: a missing argument passes, and a right call is an error. `callers` and `html` have the same fault.
- **A `Struct` without its `EndStruct` is an error that names the file and the line**, and `check`, and `callers` with a function name, end with exit code 2. `callers --json` has the new list `errors`. `build-local` and `html` print a warning and go on. The compiler refuses such a script. 0.3.0 reads on without a word and can miss calls. (Corrected after the release: `callers --quest` says nothing about such a script in 0.4.0. 0.2.0 also loses the warning about a Latent call in a loop in plain `check` for this, for the comment inside a line and for the `EndStructure` type.)
- **`check` and `callers`: a cast written with a capital, `(x As Type).Name()`, is read like `(x as Type).Name()`.** 0.3.0 doesn't know the type of such a call: `check --library` lists it as not checked, and `callers` lists it by name only.
- **`check --forms`: an ID whose record the plugin marks as deleted is an error** (rule `form-deleted` in `--json`). 0.3.0 counts such a record as there.
- **`check --forms`: a cast after brackets around the whole call, `(Game.GetFormFromFile(...)) as ObjectReference`, is checked too.** 0.3.0 passes the call without looking at the cast.
- **`check --forms`: a cast to a type that the record can't be, such as `Game.GetFormFromFile(...) as Quest` on a placed reference, is an error** (rule `form-wrong-type` in `--json`). A type of your mod is followed to the game's type that it extends. 0.3.0 only checks casts to `ObjectReference` and the types that extend it, and it passes `as Actor` on any placed reference. A cast to a type whose record types the tool doesn't know is listed as not checked, now also when the ID is a placed reference.
- **`check --forms`: an ID or plugin name passed through a function of the same script is looked up.** When the script has `Form Function Fetch(Int aiID)` with `Return Game.GetFormFromFile(aiID, "MyMod.esm")`, each `Fetch(0x800)` in that script is checked, and an error names the line of that call (`through` in `--json`). It follows one level, only a function that doesn't change the parameter, and only calls in the same script. When the function tests anything before the lookup, or has several lookups, a wrong ID is a note instead of an error. A cast of what the function returns isn't checked. 0.3.0 lists the function's own line as not checked, and nothing else.
- **`check --forms`: a script name given to `CastAs` that no known script has is listed.** A line at the end names each one, and `cast_as` in `--json` has the file and the line of every `CastAs` call. It isn't an error, because the tool can't know every mod's scripts: it looks among the scripts you check, the official list, your `build-local` cache and a `--library` folder. A name that isn't a constant in the script is listed as not checked. 0.3.0 says nothing about `CastAs`.
- **A zip that can't be read, because it has a password or its data is damaged, ends `callers`, `build-local`, `html` and `compare` with an error and exit code 2.** 0.3.0 ends with a Python traceback.
- **`check --library`: a missing function called without an object names each library script that it may have come from: the nearest of the script's parents, and every import.** With several `Import` lines, 0.3.0 names the first imported script, and `--allow` with the right script doesn't silence the error. Now the error reads `LibA.Go or LibB.Go`, and `--allow` with either one silences it.
- **`check --library`: the error for a missing argument names the parameter.** 0.3.0 could say that a call "is called with 1 argument(s); the library's version takes 1 to 2" when the one argument was for the other parameter.
- **`check --library`: a library file that isn't used is named.** When the folder holds two copies of a script, such as two versions side by side, or a `.psc` file whose script name can't be read, a note says which file was left out and which copy was used (`library_not_used` in `--json`). 0.3.0 leaves it out without a word.
- **`callers --show-source`: a comment that ends in a backslash no longer brings in the next line.** 0.3.0 prints the line after it as a part of the call.
- **`callers --quest`: a call through two casts, `((MyQuest01 as Quest) as MyRoles).SetReady()`, is listed as a call.** 0.3.0 lists it as a mention of the quest.
- **`html`: the site's list of commands now has `callers`, and `check --library` and `check --forms`.** The list in sites made with 0.3.0 lacks them.

### Example

The script and the plugin here are made up. `MyMod.esm` holds a placed reference at 0x801, a deleted record at 0x803 and nothing at 0x999.

    > sf-papyrus-ref check Forms --forms --data Data
    sf-papyrus-ref 0.4.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Forms\MyForms.psc:3: error: Game.GetFormFromFile(0x000803, "MyMod.esm") names a deleted record: MyMod.esm marks that MISC record as deleted
    Forms\MyForms.psc:4: error: Game.GetFormFromFile(0x000801, "MyMod.esm") as Quest gives None: that ID holds record type REFR, not QUST
    Forms\MyForms.psc:5: error: Game.GetFormFromFile(0x000999, "MyMod.esm") returns None: MyMod.esm has no record with that ID (called through Fetch)
    Forms\MyForms.psc:10: note: this GetFormFromFile call was not checked: its ID is a parameter of Fetch, so only the calls of Fetch in this script were looked up
    It checked 1 file and found 3 errors and 0 warnings.
    It looked up 3 GetFormFromFile calls in 1 plugin; 1 call could not be checked.
    It looked for the scripts that 2 CastAs calls name; 0 calls could not be checked.
    No script of these names was found among the scripts checked, the official list, your build-local cache and a --library folder (another mod's or a DLC's scripts belong here; otherwise check the spelling): OtherMod:Helper.

## 0.3.0 (2026-12-22)

### What's new

- **`callers`: what calls this function?** It searches your own copy of the game's scripts (or a folder or zip of `.psc` files) for the calls of a function, or the uses of a quest, with file, line and function.
- **`check --library`: will my script work with that version of a library?** It reports calls to functions that the version lacks, or that take other parameters there.
- **`check --forms`: do the IDs my script fetches exist?** It looks up the constant IDs given to `Game.GetFormFromFile` in the plugins they name.
- **The MCP server has a fifth tool, `papyrus_callers`**, and `papyrus_check` takes a library folder and a plugin folder.

### Example

All folders, scripts and plugins here are made up.

    > sf-papyrus-ref callers MyRoles.SetReady --sources MyMod\Scripts\Source
    sf-papyrus-ref 0.3.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    MyRoles.psc:7: Reset calls MyRoles.SetReady
    MyStarter.psc:6: Go calls MyRoles.SetReady
    It read 2 scripts from MyMod\Scripts\Source and found 2 calls to MyRoles.SetReady in 2 scripts.

    > sf-papyrus-ref callers --quest MyQuest01 --sources MyMod\Scripts\Source
    sf-papyrus-ref 0.3.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    MyStarter.psc:6: Go calls MyQuest01.SetReady
    MyStarter.psc:7: Go calls MyQuest01.Start
    It read 2 scripts from MyMod\Scripts\Source and found 2 uses of MyQuest01 in 1 script.
    It matches the quest's EditorID as a property or variable name. A script can hold the quest under another name, which only the plugin shows.

    > sf-papyrus-ref check Patch --library Library
    sf-papyrus-ref 0.3.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Patch\MyPatch.psc:4: error: CoolLib.Spawn is called with 2 argument(s); the library's version takes 1: Function Spawn(int aiCount) native global
    Patch\MyPatch.psc:5: error: CoolLib.Despawn is not in this version of the library
    It checked 1 file and found 2 errors and 0 warnings.
    It held 2 calls against 1 script in Library; 0 calls could not be typed.

    > sf-papyrus-ref check Forms --forms --data Data
    sf-papyrus-ref 0.3.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Forms\MyForms.psc:5: error: Game.GetFormFromFile(0x000999, "MyMod.esm") returns None: MyMod.esm has no record with that ID
    Forms\MyForms.psc:6: error: Game.GetFormFromFile(0x000802, "MyMod.esm") as ObjectReference gives None: that ID holds record type MISC, not a reference placed in the world
    It checked 1 file and found 2 errors and 0 warnings.
    It looked up 3 GetFormFromFile calls in 1 plugin; 0 calls could not be checked.

### Fixed

- **A call on a script in a namespace, such as `MyLib:Tools.Spawn()`, is now matched to that script.** `check` matched such a call by its name alone, and the pages from `html` didn't link it.
- **A call written inside an array index, such as `Spots[Utility.RandomInt(0, 3)].Disable()`, is now read.** `check` and the pages from `html` saw only the call after the index.
- **A call on an entry of an array that a function returns, such as `GetSpots()[0].Disable()`, is now read.** `check` missed it. It is matched by name.
- **A call on what a function returns, such as `GetOwner(akRef as Actor).Reset()`, is no longer taken as a call on `Actor`.** `check` now matches it by name, and the pages from `html` don't link it.
- **`check` with a `build-local` cache now sees the functions every script has, such as `CallFunction`, in a script without a parent.**

### Limits

- `callers --quest` matches the EditorID as a property or variable name. A call through a chain such as `A.B.Name()` is marked `name only`, and a name inside a string is never a call.
- `check --library` compares argument counts and names, not types, and doesn't check events. It doesn't check a short name from an imported namespace (`Import MyLib`, then `Tools.Spawn()`), and it reports a function that a script extender adds to a game script as missing when it's called on a library script that extends that game script.
- `check --forms` passes an ID that lands on another real record, lists IDs that aren't constants as not checked, and doesn't see a property value set in the plugin. It also lists an ID in brackets of its own, an argument given by name and a constant written with `Self.` as not checked.

## 0.2.6 (2026-12-17)

### What's new

- **Python 3.11 or newer.** The README, AGENTS.md and the CI tests now name Python 3.11 as the minimum. Python 3.9 and 3.10 are no longer supported.

### Example

    > sf-papyrus-ref check Scripts\Source --creations
    sf-papyrus-ref 0.2.6 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Scripts\Source\SfprExample\SfprDemoQuest.psc:12: warning: Debug.TraceLog is DebugOnly: consoles ignore it, so Xbox and PlayStation players see nothing
    It checked 2 files and found 0 errors and 1 warning.

### Changes

- **Python 3.11 minimum.** CI runs the tests on Python 3.11 and 3.13, on Windows and Ubuntu.
- **CI actions are pinned by commit.** `checkout`, `setup-python`, `upload-artifact` and `download-artifact` use full commit hashes, with the version in a comment.

## 0.2.5 (2026-12-10)

### What's new

- **Shared test cases.** The tool now passes the shared bad-input cases (wrong file shapes, odd names, output files).

### Fixes

- **A script's own global function is no longer matched to an official one.** A call such as `SfprOwnUtil.Notify()`, where `SfprOwnUtil` is the script being checked and defines its own global `Notify`, was looked up as if it were an official function of the same name. `check` now skips it in `.psc` and `.pex` files.
- **More logging calls are warnings under `--creations`.** `Debug.TraceAndBox`, `Debug.TraceConditional`, `Debug.TraceConditionalGlobal`, `Debug.TraceFunction`, `Debug.TraceLog` and `Debug.TraceSelf` join `Debug.Trace`, `Debug.TraceUser`, `Debug.TraceStack`, `Debug.OpenUserLog`, `Debug.CloseUserLog`, `Debug.Notification` and `Debug.MessageBox`: consoles ignore them, so they are warnings, not errors.
- **A damaged `--data` or `--cache` file no longer gives a traceback.** One of the wrong type, or nested 20,000 deep, is refused with a message naming the file (`--data`, exit 2) or skipped with a warning (`--cache`).
- **`--log` and `--cache` can no longer overwrite an input.** They refuse a mod or script file name, a stream name, a folder, or the same file as an input of the run (`--cache` also refuses the `--log` file).
- **Odd characters in names are shown as escapes.** Controls, bidi and zero-width characters and line breaks are written as `\uXXXX`, so a name in a finding or a heading can't fake an output line, and a name the console (or the MCP server's output) can't show no longer raises an error.
- **One Python version in the README** (3.9 or newer), as in AGENTS.md and the CI tests.
- **The release job can be rerun** and never replaces a file that is already published.

### Example

    > sf-papyrus-ref check Scripts\Source --creations
    sf-papyrus-ref 0.2.5 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Scripts\Source\SfprExample\SfprDemoQuest.psc:12: warning: Debug.TraceLog is DebugOnly: consoles ignore it, so Xbox and PlayStation players see nothing
    It checked 2 files and found 0 errors and 1 warning.

## 0.2.4 (2026-11-24)

### Fixes

- **Quest functions are on the shipped list.** `Quest.SetStage`, `Quest.GetStageDone`, `Quest.GetStage`, `Quest.SetAllStages` and the events of `ReferenceAlias` and `RefCollectionAlias` (`OnLoad`, `OnDeath` and the rest) were reported as "not in the official list" unless you had run `build-local`. The cause: the official wiki has no page for many functions and events of the quest and alias scripts (mostly the ones Bethesda writes in Papyrus rather than natively), and the list is built from the wiki's pages. The build now adds those names from the Creation Kit's sources (291 names, with their DebugOnly and BetaOnly keywords and nothing else), and `lookup` says "The official wiki has no page for this name" for them.
- **`check --creations` no longer fails the usual debug-switch pattern.** `Debug.Trace`, `Debug.Notification` and `Debug.MessageBox` are warnings with `--creations`, as in `sf-mod-check release --profile creations`: consoles ignore them. Any other DebugOnly call, such as `Debug.QuitGame`, is still an error. You no longer need `--allow Debug.Trace,Debug.Notification`.
- **`check` exits 0 when it found only warnings.** It exits 1 only when there is an error (BetaOnly, or DebugOnly under `--creations`). Before, any finding made it exit 1.
- **The release zip no longer nests a folder.** The files are at the top of the zip, so Windows' Extract All makes one folder, `sf-papyrus-ref-0.2.4`. The README and AGENTS.md say so, and give the Linux command.

### Example

    > sf-papyrus-ref check Scripts\Source --creations
    sf-papyrus-ref 0.2.4 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Scripts\Source\PTCR\CourierQuestScript.psc:81: warning: Debug.Trace is DebugOnly: consoles ignore it, so Xbox and PlayStation players see nothing
    Scripts\Source\PTCR\CourierQuestScript.psc:83: warning: Debug.Notification is DebugOnly: consoles ignore it, so Xbox and PlayStation players see nothing
    It checked 2 files and found 0 errors and 2 warnings.

    > sf-papyrus-ref lookup Quest.SetStage
    Quest.SetStage  (function)
      Flags: none
      The official wiki has no page for this name; it is defined in the Creation Kit's script sources.

## 0.2.3 (2026-11-22)

### Fixes

- **Long script names no longer run into each other.** On the A-Z page, fragment names such as `DLC03:Fragments:TopicInfos:TIF_SFBGS003_DialogueTAHQ_FD000DE9` were wider than their column and overlapped the next one, at any zoom level.
  - When a script's namespace is exactly its folder (for example `DLC03:Fragments:Quests:` in `DLC03/Fragments/Quests`), the list shows only the last part of its name, because the heading already gives the folder. The namespace stays in the page, visually hidden, so Ctrl+F and screen readers still find the full name, and the full name is also the link's tooltip. Any other name is shown in full.
  - Each folder's list is sorted A to Z by the name you see.
  - A name that is still too long wraps inside its own column.
  - The other column lists wrap the same way, including names shown as plain text: What's new, Most extended, Inherited, the stand-alone scripts and "places call this function".

### Example

    > sf-papyrus-ref html --include-fragments --out PapyrusSource
    sf-papyrus-ref 0.2.3 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    It read 5033 scripts (24731 functions, events and structs) from C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
    It linked 87540 calls to the function they reach.
    It wrote 5036 pages to C:\Users\<you>\Documents\PapyrusSource. Open C:\Users\<you>\Documents\PapyrusSource\index.html in your browser.
    These pages hold Bethesda's script text from your own install: keep them on your PC or home network, and never publish them.

The example ran from the Documents folder; the user name in the path is replaced with `<you>`.

## 0.2.2 (2026-11-22)

### What's new

- **Every page carries a personal-use warning.** A small line under the header says that the pages are built from the owner's own Starfield game files, contain Bethesda's proprietary content, and must not be shared, published or distributed.
- **The site links back to sf-papyrus-ref.** Each page's footer names the tool and its version with a link to this repository, and the front page shows the exact command that built it.
- **The front page explains how the site was made.** The section "This is how the site is made." opens with the intellectual-property warning. It then gives the command, the sources and versions read, the five steps the tool took, a short description of every command, and how to build your own copy.

### Example

    > sf-papyrus-ref html --include-fragments --out PapyrusSource
    sf-papyrus-ref 0.2.2 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    It read 5033 scripts (24731 functions, events and structs) from C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
    It linked 87540 calls to the function they reach.
    It wrote 5036 pages to C:\Users\<you>\Documents\PapyrusSource. Open C:\Users\<you>\Documents\PapyrusSource\index.html in your browser.
    These pages hold Bethesda's script text from your own install: keep them on your PC or home network, and never publish them.

### Notes

- The example ran from the Documents folder; the user name in the path is replaced with `<you>`.
- The warning text also appears in the README's `html` section and in AGENTS.md, so people and AI assistants read it before they build.

## 0.2.1 (2026-11-21)

### What's new

- **The `html` front page explains the scripts.** It says what a script is and how the game uses it, with a diagram. It names the game and Creation Kit versions (read from `Starfield.exe` and `CreationKit.exe`) and the content the sources cover: the base game, the free update in SFBGS00D.esm and the Trackers Alliance.
- **One script is explained line by line.** The front page walks a novice through `DefaultSetGlobalOnTriggerEnter`. The release ships only the explanations; the lines come from your own Creation Kit when the site is built.
- **Each folder has a description.** The "Scripts by folder" table and the A-Z page say what kind of scripts each folder holds.
- **What's new lists script changes.** Each rebuild compares the scripts with the last build and lists the ones that were added, removed or changed, for example after a Creation Kit update.

### Example

    > sf-papyrus-ref html
    sf-papyrus-ref 0.2.1 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    It read 1702 scripts (8381 functions, events and structs) from C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
    It linked 30068 calls to the function they reach.
    It wrote 1705 pages to C:\Users\<you>\AppData\Local\sf-papyrus-ref\site. Open C:\Users\<you>\AppData\Local\sf-papyrus-ref\site\index.html in your browser.
    These pages hold Bethesda's script text from your own install: keep them on your PC or home network, and never publish them.

### Fixes

- The site's headings, summaries and footer are now full sentences, and so are the summary lines that `html`, `compare`, `check`, `build-local`, `data` and `diff` print.

## 0.2.0 (2026-11-21)

### What's new

- **`html` builds a website of your Creation Kit's scripts.** It reads the script sources from your own Creation Kit and writes pages you open in your browser, offline. They include search, one page per script, the inheritance tree, every place a function is called from, and the highlighted source.
- **`compare` tells you which scripts came from the Creation Kit.** It checks `.psc` files against your Creation Kit's sources and reports each one as identical, changed (with lines added and removed) or not from the Creation Kit. Use it to see which of Bethesda's scripts a mod changes.

### Example

    > sf-papyrus-ref html
    sf-papyrus-ref 0.2.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Read 1702 scripts (8381 functions, events and structs) from C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip.
    Linked 30068 calls to the function they reach.
    Wrote 1705 pages to C:\Users\<you>\AppData\Local\sf-papyrus-ref\site. Open C:\Users\<you>\AppData\Local\sf-papyrus-ref\site\index.html in your browser.
    These pages hold Bethesda's script text from your own install: keep them on your PC or home network, and never publish them.

    > sf-papyrus-ref compare MyMod\Scripts\Source --all
    sf-papyrus-ref 0.2.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    identical  MyMod\Scripts\Source\Debug.psc
    not in CK  MyMod\Scripts\Source\MyQuestScript.psc  (Scriptname MyQuestScript)
    changed    MyMod\Scripts\Source\Utility.psc  (+4 -0 lines against Scripts/Source/Utility.psc)
    Compared 3 scripts with C:\Program Files (x86)\Steam\steamapps\common\Starfield\Tools\ContentResources.zip: 1 identical, 1 changed, 1 not from the Creation Kit.

### Notes

- The release still ships no script sources. The website exists only on the PC that runs `html`, made from that PC's own Creation Kit. Keep it there, or on your home network.
- The pages work offline and under a strict Content-Security-Policy, because they have no inline scripts.

## 0.1.0 (2026-11-20)

### What's new

This is the first release. sf-papyrus-ref is an offline reference for Starfield's Papyrus scripting language: it tells you whether a function or event exists, which script it is on, and whether it is safe on Xbox and PlayStation. It also checks your mod's `.psc` and `.pex` scripts for calls that do nothing on consoles or should never ship.

### Example

    > sf-papyrus-ref lookup Debug.Notification
    sf-papyrus-ref 0.1.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    Debug.Notification  (function)
      Flags: DebugOnly
      Official page: https://starfield.creationkit.bethesda.net/w/index.php?title=Notification_-_Debug
    Run 'sf-papyrus-ref build-local' once to see signatures from your own Creation Kit sources.

    > sf-papyrus-ref check tests\fixtures\SfprFixture.psc --allow Debug.Trace
    sf-papyrus-ref 0.1.0 by Richard Bejtlich - MIT - https://github.com/taosecurity/sf-papyrus-ref
    tests\fixtures\SfprFixture.psc:8: warning: Debug.Notification is DebugOnly: it does nothing in release builds on Xbox and PlayStation
    tests\fixtures\SfprFixture.psc:11: warning: Utility.Wait is Latent and is called inside a loop: each pass waits for it to finish
    tests\fixtures\SfprFixture.psc:15: error: Game.Warning is BetaOnly: it is meant for beta builds and should never ship
    tests\fixtures\SfprFixture.psc:31: warning: Debug.MessageBox is DebugOnly: it does nothing in release builds on Xbox and PlayStation
    Checked 1 files: 1 errors, 3 warnings.

### Commands

- `lookup`, `script`, `list --flag` and `data` answer from a shipped list of the official Starfield Creation Kit wiki's Papyrus names and flags (wiki revision 8392: 103 scripts, 1,390 functions, 260 events and 3 structs). The list holds names, flags and links only.
- `build-local` reads your own Creation Kit's script sources into a local cache, so that `lookup` and `script` show signatures and `check` follows parent scripts.
- `diff` compares the official list with your sources.
- `check` reports BetaOnly calls, DebugOnly calls and Latent calls inside loops in `.psc` and `.pex` scripts, as text or JSON.
- `mcp` runs a read-only Model Context Protocol (MCP) server, so that AI assistants such as Claude Code can query the reference.

### Download

Download `sf-papyrus-ref-0.1.0.zip` and its `.sha256` file below, unzip it anywhere and follow the Install steps in the README. It needs Python 3.9 or newer and nothing else.
