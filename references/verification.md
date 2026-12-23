# Produce evidence a maintainer can check

## Before installing or running anything

1. Read the pinned source first.
   Inspect install hooks, inherited build targets, generators, test setup and plugins.
   Check the URLs and versions they resolve, including downloads outside the package manager.
   One build tried to fetch a generator even when package restore was disabled.
2. Prefer known tools and verified cached packages.
   For missing dependencies, separate download from execution where possible.
   Check publisher, origin and integrity against a trusted lockfile or release before enabling scripts.
   Local checksums alone cannot establish provenance.
   Check whether the test command can reinstall dependencies or run setup hooks.
   Set the package manager to stop on stale dependencies and verify its effective offline settings before running tests.
3. Use disposable storage, synthetic fixtures and a clean environment without credentials.
   Protect existing work and keep diagnostics and caches outside the patch.
   For untrusted code use an isolated environment without host secrets, writable personal mounts or a host control socket.
   Disable external networking there when the tests permit it.
   A proxy setting or an offline package manager cannot contain arbitrary test code.
4. When independent security review is requested, have the reviewer check the inputs and plan before installation and execution.
   Recheck new dependencies, unexpected downloads, extra build steps or changes to the isolation boundary.
   Stop a suspect step and preserve minimal redacted evidence.
   Continue safe independent work while investigating.

## Reuse pinned inputs in a sparse checkout

List the paths and object IDs in the pinned tree before expanding the checkout.
Check for missing blobs with lazy fetching disabled.
Reuse a file from another checkout only if its Git blob ID matches, and check the file mode and path before writing.
A dependency can have the right name and different bytes in an earlier checkout.

If a partial clone reports a bad revision, check the command result, active operations and local objects before retrying.
After confirming the pinned blobs are still missing, a fetch of those exact object IDs with `-c fetch.negotiationAlgorithm=noop` can avoid negotiating incomplete local history.
Keep normal transport and integrity checks in place.
Recheck every fetched ID and the working tree before running tests.

## Make the failure observable

Pin the target commit, runtime, dependency versions, input and command.
Verify which tests actually ran from fresh reports.
Copying an older source file over a newer build can leave the executable unchanged.
When switching between a baseline and a fix, use separate output directories or a clean rebuild.
Confirm the test runner loaded the expected artifact, especially when a test unexpectedly passes on both versions.
A build once overrode a single-test selector and ran a suite that opened sockets.
When narrowing a selector in a disposable copy, keep it identical for both runs and leave it out of the patch.

Start at the public API or actual user workflow.
Write the regression test first and run it against unchanged production code.
Confirm it fails for the reported reason.
A missing SDK, inconclusive network response or failed fixture setup does not establish the bug.
For follow-ups, run the same probe against the baseline, submitted head and proposed revision.
Use the same inputs and configuration on both sides.
If a user asks for a near-production reproduction, supplement the small test with a real local integration when feasible.

## Choose an independent check

Use the row closest to the failure.
These are lessons from verified contributions, not requirements to run every technique.

| Failure pattern | Check that caught the problem |
| --- | --- |
| Binary conversion or serialization | Read each direction against known bytes or independent expected values. A round trip can hide matching mistakes. Try sliced data, nonzero bit offsets, nulls, empty inputs and byte boundaries. |
| Constructors or schema changes | Inspect the actual stored fields and reload a value with non-default data. A single constructor must be able to recover what was saved. Test split coverage, ties, case differences and explicit mappings. |
| Nested updates | Compare the actual command and final database state. Try object replacement and scalar updates, immutable fields, missing properties, strict modes and explicit overrides. |
| Links or query generation | Parse the result in the downstream consumer. Compare selected IDs or expression trees, including right-hand grouping, escaped delimiters, control characters, aliases and keys. A URL can parse and still mean the wrong thing. |
| Lists, pages or repeated records | Test a second page, repeated nested objects, empty results and mixed successes. Verify ordering, duplicates, partial failure and caller-owned identifiers. |
| Split commands or output files | Force multiple batches and compare the entire artifact against one invocation on the same inputs. Check counts and contents, including shared imports. Successful exits can hide one batch overwriting another. |
| Iterators and background writes | Pause after a read that looks ahead. Flush or compact, then compare the next value with a direct read. Use order-sensitive values and insert a new key between two old ones to detect missed updates. |
| Async cleanup or batching | Place a barrier between removing work from the queue and registering the request. Test close, cancellation, failure before scheduling and concurrent flush. Compare acknowledged items with receiver state. |
| Resource lifetimes | Assert the resource is live through its final use and disposed afterward. A deliberately early dispose and a missing dispose should both fail the test. Check thread, socket and watcher counts after repeated use. |
| Transport errors | Separate a response the client never received from a partial response, a buffered write failure and a producer failure. Preserve the primary failure when cleanup also fails. If the operation succeeded, surface the cleanup error. |
| Caches and retries | Use two distinct clients, stale values and actual call counters. Verify that retry state is shared before adding locks and that decoding really repeats before adding a cache. |
| File paths and concurrency | Exercise equivalent spellings, aliases, symlinks where supported, same-name files in different directories and interrupted cleanup. Measure whether coordination delays unrelated requests. |
| Media or file formats | Compare output with an independent decoder or sample count. Try threshold values on both sides, false markers inside valid payloads, malformed sizes and untagged controls. |
| Performance | Alternate baseline and revised runs with identical workloads. Report sample size, unit, environment, spread and an unchanged behavior check. A stress run supports a deterministic regression test. |

## Verify the change

- Fix the smallest code path consistent with the behavior.
  Preserve public compatibility, legitimate overrides, cancellation, ordering and error semantics.
  When preservation is impossible, prefer the project's documented explicit failure to silently corrupting data.
- Rerun the same failing test, adjacent tests, affected suites, and project-required lint, formatting, types, API baselines, documentation and license checks.
  Include relevant runtime and platform versions.
  State exactly which checks were skipped, mocked, blocked or run only on a substitute platform.
- When results look surprising, check the tested binary, resolved dependencies, working directory, stale artifacts and discovery filter.
  Twenty tests once failed because the test host was outside the solution tree.
  Compare existing warnings by code and message, not just totals.
- Review the final diff for dependency churn, fixture size, unrelated snapshots, generated files, accidental line endings and test-only workarounds.
  Keep a short private verification note with commands, revisions, failures before, results after and reproduction limits.

## Demonstrate the fix

Use the clearest faithful evidence the project accepts.
For a UI bug, show the same action and viewport before and after.
For a library, a short runnable snippet, a before/after table or exact output is often easier to review than a video.
Include a case that must remain unchanged.
Never label a simulation as production or guess an output.
For a user report, include the [source evidence](selection.md#community-evidence) separately.

One real example exposed an arithmetic grouping error.

| Filter | Submitted link selected | Revised link selected |
| --- | ---: | ---: |
| `ID eq 10 sub (5 sub 2)` | 3 | 7 |

Reparsing 250 arithmetic trees exposed 160 mismatches before the revision and none afterward.
An independent browser URL parser also exposed lost tabs and line breaks.

In a streaming insert exercise, the client lost 18 of 161 error codes it actually received.
The revision kept all 149 it received in a separate run.
Each run attempted 750 inserts.
Reporting every attempt as a received error would overstate what the fix covers.
