# Keep the contributor's tracker portable

Use the user's existing source of truth and export tools when present.
Never place personal records in the shared skill or a third-party PR.
Keep raw reports, approvals, unsuccessful candidates, and private review logs separate from the list of published PRs.
Choose a ledger directory outside installed skills and project checkouts.

## First use

Run from the skill directory or substitute the path to the script.
Use Python 3.10 or newer, with no extra packages.

```sh
python scripts/tracker.py --root ../my-contributions init
python scripts/tracker.py --root ../my-contributions queue
```

On Windows, `py -3` can replace `python`.
The ledger has two files.
`changes.json` is authoritative and `PRs.md` is a generated, phone-readable view with the newest submissions first.
Times are UTC.
The queue prints each open or draft PR's URL, last known head, check time and state, oldest observation first.
It makes no network calls.

## Transfer a private copy

Use an existing private directory outside the skill and project checkouts.
Choose a new filename for each snapshot.

```sh
python scripts/tracker.py --root ../my-contributions export ../private-backup.zip
```

The export contains just the original `changes.json` and a fresh `PRs.md` generated from that same snapshot.
It keeps every field in the ledger, including metadata from other tools.
It does not copy a custom phone view, scratch notes, screenshots or the rest of the folder.
The command refuses to overwrite an existing archive.

This ZIP is unencrypted.
Transfer it privately and never attach it to a contribution or include it in the public skill.
To restore, extract both files into a new private directory and run `queue` there with the corresponding `--root`.
Copy any custom reports separately if you need them.

## Record only after verifying publication

For live work, read the canonical PR URL, actual opening time, current status, full commit SHA and checks from the host.
For a supplied offline snapshot, record only confirmed submissions, use its observation time for `checked`, omit unavailable heads, and identify unknown hosted checks and the source of the snapshot in `checks`.
Do not claim you reviewed the live PR.
If an opening or observation time is missing, keep the entry in notes until the missing fact is available.
Write one small UTF-8 JSON object outside the upstream checkout.
The following example uses an illustrative project.
Substitute real values and evidence before recording anything.

```json
{
  "company": "Example",
  "url": "https://github.com/example/widget/pull/123",
  "created": "2026-06-02T14:30:00Z",
  "status": "Open",
  "change": "The writer waits for detached batches before returning from close.",
  "issue": "https://github.com/example/widget/issues/42",
  "demo": "The receiver stores all five records after close.",
  "rating": "Medium",
  "reason": "The regression is reproducible and fixed locally. Maintainer review is pending.",
  "checks": "The focused suite passed. Hosted integration tests need approval."
}
```

```sh
python scripts/tracker.py --root ../my-contributions record ../record.json
```

Use `record -` to read JSON from standard input.
Use one writer.
An existing URL updates the same entry even if its case or trailing slash differs.
A new record requires the fields above except `issue` and `demo`.
Include `head` whenever known.
Optional fields include `project`, `checked`, `merged` and `conflict`.
Use full timestamps with a zone.
The check time defaults to now, so supply the observation time explicitly when importing old evidence.
Do not include raw logs, short-lived signed URLs, query tokens or identity details.
Use `Open`, `Draft`, `Merged` or `Closed`.
The merge likelihood is a judgment with a concise reason, never an approval prediction presented as fact.

- **High** - Confirmed demand, a focused proven fix and a strong signal of acceptance.
- **Medium** - Clear benefit and proof with meaningful review, compatibility or CI questions outstanding.
- **Low** - Material technical doubts, competing solutions or policy barriers remain.

For a refresh, send just the URL and changed fields.
Include fresh checks when the head or status changes.
Set `conflict` to null when a conflict clears.
Changes to a head invalidate prior hosted counts.
Do not move a merged record back to open or overwrite its opening time.
Keep the original record if a lookup failed.

## Compatibility and recovery

The script accepts a JSON array using the fields above.
It retains unknown fields from an existing ledger, including project-specific metadata.
A portfolio with its own view or spreadsheet generator should keep using that generator.
To try this view safely, copy only its compatible `changes.json` to a new private directory, then run `render` instead of `init`.
To read an existing ledger without writing, use `queue`.

The two outputs are each written atomically, with JSON first.
If a write stops between them, verify the JSON and back up any manual notes before running `python scripts/tracker.py --root <ledger> render`.
This replaces the generated view.
It refuses an unrelated Markdown file.
If a process died while holding `.rad-source.lock`, verify no active writer remains before removing that specific stale lock.
After updates, reopen the files and compare the expected URL, timestamps, head and state.
For spreadsheets, verify row counts, date types and links in the saved export.

Without Python or on another forge, keep equivalent records in an existing tracker or a Markdown file.
Use one heading per PR and separate the change, evidence, current blocker, likelihood, checked time and source links onto short lines.
