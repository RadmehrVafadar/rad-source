# Review a portfolio without churning it

## Take one current snapshot

1. Start with the requested PRs, or the unmerged records in the ledger.
   Include drafts, queued changes and any explicit holds.
   Use `tracker.py --root <ledger> queue` for the URLs and last known heads.
   Check other submissions by the same contributor if the user asks for a completeness check.
   Deduplicate by repository and number.
2. Use the host's designated PR tools, with a connected forge or authenticated CLI as a fallback when permitted.
   Fetch the state, draft flag, head and base, mergeability, current checks, review decisions, comments, review threads and linked work.
   Use pagination.
   Note truncated results, missing log access and the time of every observation.
   A missing or unknown result stays unknown.
3. Compare with the previous check time and head, including edits to earlier comments.
   A bot comment may predate a successful check.
   A review that praises the fix may be a comment rather than formal approval.
   A force-push can leave a thread outdated while the bug survives.
   Read both the current code and the thread.
4. Examine the first meaningful failure in the underlying job on this revision.
   If the log tail only shows a test count or stack trace, inspect the full job around the first failed case.
   A suite can count a runtime download timeout as a failed test before that case reaches the code.
   Group dependent failures by root cause.
   Confirm whether the workflow ever started, and whether a newer run superseded the failure.
   Separate passed, skipped, cancelled, neutral, pending, action-required and failing checks.
   Verify trial merges locally with a recent Git using `git merge-tree --write-tree PR_SHA BASE_SHA` where useful.
   It can write Git objects and leaves the checkout and index alone.
   Verify the two revisions and a real common ancestor first.

## Classify before acting

| Signal | Verify | Appropriate action |
| --- | --- | --- |
| Real product failure | Reproduce with the same fixture, runtime and job flags on the PR and its base | Add a failing test and correct the narrow cause on the existing branch if authorized. |
| Reviewer concern | Test the counterexample and relevant controls on the submitted head | Fix confirmed cases. Keep a supported design when evidence contradicts a suggestion. |
| File conflict | Compare the exact overlapping paths and check for a maintainer hold | Resolve narrowly if requested. Being behind main alone is not a conflict. |
| Missing permission, CLA, signature or internal approval | Read the latest check and project process | Identify who can act. Do not fake a declaration, bypass CI or create a meaningless commit to rerun it. |
| Broken runner or upstream problem | Compare the same failing job on main when possible and inspect dependency status | Report the evidence. Use only an authorized targeted retry, with a stop condition. |
| Blocked or inaccessible build | Check whether jobs started, whether the provider needs input and which records are visible | Report what remains unverified. Local tests are separate evidence. |
| Merged, closed or superseded | Confirm the actual result, date and replacement if any | Preserve the original opening time and submission record. Respect closure. |

## Check an update from both starting points

For a follow-up commit, check the proposed tree against the published PR head to isolate the update.
Then check it against the upstream base to see the complete change a maintainer will review.
Use the same reviewed title and body for both checks and adjust the expected file list for each comparison.
If a review addresses a behavior outside the patch, try the same example on upstream before expanding the scope.

Read the branch, head, base and description again before publishing.
Stop if another edit appeared.
After a push, confirm the new head before editing the description.
Read both back and check any fresh review on the new revision.
An automated reviewer can leave an earlier thread open or raise a different case at the same line.

## Patterns from live reviews

- A dependency download returned HTTP 429 during publication.
  Nine sample failures and an aggregate check traced to the same job.
  Editing every sample would have missed the cause.
- A macOS matrix passed the new conversion tests but failed while loading a native dependency on one architecture and restoring packages on another.
  Preserve the relevant passing results without calling the whole run green.
- A red build had no failed jobs because execution waited for input.
  Other failures explicitly required two internal approvers or a maintainer to authorize a patch.
- One suggested synchronization change protected state already private to each awaited request.
  In a second review, 204,800 later lookups triggered no repeat decoding.
  Measure the claimed behavior before changing code.
- A reviewer requested a lifetime guarantee.
  The test needed to catch disposal before serialization as well as absent disposal.
  In another case a green suite missed a value changing from 42 to zero.
- Two PRs had release-note conflicts.
  One needed a combined section and working references.
  The other maintainer asked for no branch updates during a release.
  The same status required different actions.

Only reply, resolve threads, change labels, request reviewers or rerun workflows when the requested scope covers those actions.
Never close a legitimate review thread just to clear a count.
Refresh the record after a real change and distinguish an updated local patch from a published one.
Report code changes first, then contributor or maintainer actions and evidence limitations.
For a one-time review, stop after the snapshot and findings.
Use native notifications or host monitoring when explicitly asked, respecting the host's limits.
