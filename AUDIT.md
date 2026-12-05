# sf-papyrus-ref: audits

Backfilled on 2026-12-04 from ToolReviews\NOTES.md and the tool's notes; each review ran on the date in its heading.

## Full-source review of 0.2.4 (2026-11-27)

- Two reviews of the whole source at the released tag: `/code-review high` and `/security-review`. Our review notes call this Round 3.
- The code review reported 10 findings. The security review reported 0 findings.
- A triage pass proved each finding and found nothing that blocked, so no new release was made.
- The leftovers are one real item (C1: a script's own global function matches the official one by name) and nine smaller ones. They are recorded in our review notes (Round 3, 2026-11-27) and are open next steps for the tool.

## Release review of 0.1.0 (2026-11-20)

- `/code-review` at medium level found 10 findings before the first release. All were fixed, and the tests grew to 27. The fixes included following Import lines in the check, scanning `.pex` property handlers, handling a damaged cache, keeping the MCP server alive on bad parameters, and the Python 3.9 `write_text` call.
- `/security-review` ran on a throwaway repository with an empty base commit and found nothing.
- The notes record later fix commits from code-review rounds for 0.2.2, 0.2.3 and 0.2.4 (2026-11-22 to 2026-11-24), but they give no findings counts for those rounds.
