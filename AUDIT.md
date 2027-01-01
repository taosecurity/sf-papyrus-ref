# sf-papyrus-ref: audits

Backfilled on 2026-12-04 from our review notes; each review ran on the date in its heading.

## Release review of 0.5.0 (2027-01-01)

- `/code-review high` ran five rounds on the changes since v0.4.1, and every finding was counted, also small ones. Round 1 (e4ed3cd..a83cbdb) had 11 findings, 5 of them blocking; they were fixed in the commits up to 80a1536. Rounds 2 and 3 had 7 and 8 findings, 4 of them blocking each time. All of these were about which of several differing copies of a script counts, and the first two answers were wrong on made-up scripts that 0.4.1 gets right. 3ed2558 replaced them with one simple rule: when copies of a script differ, `check` matches calls as 0.4.1 did and says so. 741 cases with such copies give the same as 0.4.1. Round 4 (4f3854f..ca2579b) had 7 findings, 1 of them blocking: a fix for folder names on Linux had no test. ba700c5 added it. Round 5 (ca2579b..7c24747) had 1 finding and 0 blocking.
- `/security-review` ran on the same five ranges. Round 1 had 1 finding: a path with a null byte stopped a whole request to the MCP server. It was fixed in b91d204. Rounds 2 to 5 found nothing.
- Not fixed, because they were seen on made-up scripts only: the warning about option changes can follow the first of two versions that differ only in an `Import` line, and can go on to an imported script when a parent's copies differ. With `--forms`, a parent's copies that differ only in the plugin they look in are not named in the note.

## Release review of 0.4.1 (2026-12-22)

- `/code-review high` ran three rounds on the changes since v0.4.0, and every finding was counted, also small ones and ones older than the changes. Round 1 (v0.4.0..b479c68) had 7 findings, 1 of them blocking: a false error from `check --forms` on an optimized `.pex`. It was fixed in 6cfc47e, and 663f265 and 797a8aa made the README clearer. Round 2 (v0.4.0..797a8aa) had 8 findings, 1 of them blocking: a corrected `.psc` hid the wrong IDs of its older `.pex` from `check --forms`. It was fixed in 4cc07ad, and d7c5f29 and 00045f5 corrected the docs. Both fixes have tests that fail without them. Round 3 (v0.4.0..00045f5) had 6 findings and 0 blocking.
- `/security-review` ran one round on v0.4.0..00045f5 and found no security problem. A plugin name that comes from a parameter's default or from a script that extends another is still only looked up in the folder's own listing, and a parent script's name opens no file. The changes add no new place where the tool opens or writes a file. The compiled test scripts hold no user or computer name.
- Not fixed, because they are rare or the README names them as limits: `check --forms` doesn't follow a call through a parent script's name, and can miss calls of an inherited function named `Get` or `Set` when the script has a full property. `check --library` can mix up such a function with a full property's `Get` or `Set`. A lookup inside `TryLockGuard` is an error in the `.psc` and only a note in the `.pex`. A script with a number of more than 4,300 digits as a parameter's default ends `check` with a Python traceback; the security review saw this one.

## Release review of 0.4.0 (2026-12-22)

- `/code-review high` ran three rounds on the changes since v0.3.0, and every finding was counted, also small ones and ones older than the changes. Round 1 (v0.3.0..e2c8428) had 10 findings, 3 of them blocking: false errors from `check --forms` through a function that may not make its lookup, and two places where the docs promised more than the check does. They were fixed in be76a2e and ee767f8. Round 2 (v0.3.0..ee767f8) had 8 findings, 1 of them blocking: one more false error of the same kind. 8df0b7a fixed it with one simpler rule: when the function tests anything before its lookup, a wrong ID is a note. The fixes of the false errors have tests that fail without them. Round 3 (v0.3.0..8df0b7a) had 8 findings and 0 blocking.
- `/security-review` ran one round on v0.3.0..8df0b7a and found 0 problems. Plugin names, also those passed through a function, are only looked up in the folder's own listing, and names given to `CastAs` open no file. A zip is read in memory and never unpacked, and one that can't be read is always an error. The new checks write no files, and `papyrus_callers` still never returns source lines.
- Not fixed, because they are rare or only leave something out: `lookup`, `script`, `html` and `diff` can mix up a struct and a function of the same name in one script, `callers --quest` lists a struct member that has the quest's name, `callers --show-source` can print the rest of a block comment that starts after a call, and `check --forms` doesn't follow a call through a variable of the script's own type.

## Release review of 0.3.0 (2026-12-22)

- `/code-review high` ran five rounds on the changes since v0.2.6. Rounds 1 to 4 (v0.2.6..15cb5ef, ..4d54ec7, ..0009b6a and ..af09e9f) found 8, 6, 3 and 3 blocking problems, all in `check --library`, `check --forms`, `callers` and the call reader they share. They were fixed in 4d54ec7, 0009b6a, af09e9f and 11c774c, with tests that fail without the fixes. Most were calls that were matched to the wrong script, missed, or passed over without a word. Round 5 (v0.2.6..11c774c) found 0 blocking problems.
- `/security-review` ran one round on v0.2.6..11c774c and found 0 problems. A plugin name in a script is only looked up in the folder's own listing, so it can't lead to a file outside that folder. The new options write no files, and `papyrus_callers` never returns source lines.
- Round 5's three smaller finds are listed as limits in the README: short names from an imported namespace, functions a script extender adds to a game script, and IDs in brackets or given by name.

## Release review of 0.2.6 (2026-12-17)

- `/code-review high` ran one round on the changes since v0.2.5 (v0.2.5..e3ab882) and found 0 blocking problems. A rerun was also clean.
- `/security-review` ran one round on v0.2.5..e3ab882 and found 0 problems. All four pinned CI action SHAs were checked against their release tags.
- Nothing was found, so nothing was fixed. The release changes the Python minimum to 3.11, the CI matrix and the action pins; the tool's code behavior is unchanged.

## Release review of 0.2.5 (2026-12-10)

- `/code-review high` ran two rounds on the changes since v0.2.4. Round 1 (v0.2.4..e71318b) found 3 blocking problems. They were fixed in a2e1847: `build-local --cache` now refuses the `--data` and `--log` files, MCP output escapes a name it can't encode, and the CHANGELOG now matches the code. Round 2 (v0.2.4..a2e1847) found 0 blocking problems.
- `/security-review` ran one round on v0.2.4..a2e1847 and found 0 problems.
- The README's Known limits section lists the known leftovers, including hand-edited data files and line breaks in logged names.

## Full-source review of 0.2.4 (2026-11-27)

- Two reviews of the whole source at the released tag: `/code-review high` and `/security-review`. Our review notes call this Round 3.
- The code review reported 10 findings. The security review reported 0 findings.
- A triage pass proved each finding and found nothing that blocked, so no new release was made.
- The leftovers are one real item (C1: a script's own global function matches the official one by name) and nine smaller ones. They are recorded in our review notes (Round 3, 2026-11-27) and are open next steps for the tool.

## Release review of 0.1.0 (2026-11-20)

- `/code-review` at medium level found 10 findings before the first release. All were fixed, and the tests grew to 27. The fixes included following Import lines in the check, scanning `.pex` property handlers, handling a damaged cache, keeping the MCP server alive on bad parameters, and the Python 3.9 `write_text` call.
- `/security-review` ran on a throwaway repository with an empty base commit and found nothing.
- The notes record later fix commits from code-review rounds for 0.2.2, 0.2.3 and 0.2.4 (2026-11-22 to 2026-11-24), but they give no findings counts for those rounds.
