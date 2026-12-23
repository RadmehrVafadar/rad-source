# Coordinate parallel work and learn from it

## Divide responsibility

When the user authorizes delegation and it is available, separate independent investigations by repository or component.
Use a single agent when isolation or coordination would cost more than it saves.
Assign each checkout and issue to one writer.
Keep publication, approval decisions and tracker writes with the coordinator unless explicitly delegated.

- **Scout** - Return a small set of sources, ownership, current reproduction, nearest competing changes, applicable rules and reasons to pass.
- **Implementer** - Work in one designated checkout on a pinned base, reproduce first, make the narrow patch and present a public-safe demo.
  Do not commit, push, post or accept terms unless the assigned task explicitly allows it.
- **Independent reviewer** - Try to disprove the behavior, inspect adversarial but safe edge cases, and review the exact diff, metadata, text, assets and links for leakage or misleading claims.
  Distinguish reading a log from rerunning the test.
- **Coordinator** - Reconcile evidence, inspect the outgoing change, confirm permissions, publish once if authorized, verify the host and upsert the record.

Pass only the relevant public or sanitized evidence, not entire conversations, credentials or unrelated checkout data.
Do not treat a teammate's summary as proof of remote state.
When delegation is unavailable, do a separate inspection pass and label it as self-review.

A useful handoff fits in a short note.

```text
Target and tested base / live PR head
Public symptom and closest alternative fix
Overlap, policy or rights questions
Failing command and observed result
Changed files and reviewed tree
Passing controls, broader checks and gaps
Public before/after example
Side effects already performed and remaining blockers
```

## Share the request budget

Have one coordinator run searches for all workers using the same account.
Keep a short list of queries, results, timestamps and pinned commits so the next worker can start from existing evidence.
Use one scoped search at a time, then read the closest matches.
Refresh issue activity, competing work and the target branch just before publishing.

If GitHub reports a secondary rate limit, pause requests across the team and finish local work.
Follow `Retry-After` when provided and wait for the reset time if the remaining quota is zero.
Without either signal, wait at least a minute and respect any longer delay in the message.
Resume with one needed request, increase the delay after another limit and stop after repeated errors.
Changing tools or workers does not clear the limit.
See [GitHub's rate limit guidance](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api#exceeding-the-rate-limit).

## Control scope and cost

Record which limit the user means, starting reading, scope of the meter, reset window and stop rule.
Use the official usage view available in this host.
Never copy raw account diagnostics, credentials or unrelated session data into a record.
A context window, a billing allowance and a rate-limit window are different quantities.
For example, 20% used means stop near 20 on a used-percent meter.
To leave 20% remaining, stop before roughly 80% used on the same meter.
Account for in-flight work and coarse readings.
If a limit resets, do not quietly start another allowance.
Stop launching new work early enough to reconcile results and preserve evidence.
Do not spend resources simply to consume an allowance.

## Improve the workflow only when requested

Keep a private note when a real obstacle costs repeated effort, an earlier safeguard misses a defect, or feedback reveals a wrong assumption.

1. Identify the narrow failure and what observation would have prevented it.
   For example, a test suite passed against an old installed package.
   Record the resolved module path and compare it with the candidate checkout next time.
2. Choose the smallest remedy.
   Put judgment in a reference, repeated deterministic checks in a script, and project-specific details in that project's local notes.
   Avoid turning one reviewer's preference into a rule for every repository.
3. Test the change against a synthetic or safely anonymized reproduction.
   Include a counterexample where the check should stay quiet and a clean-install run.
   If the change adds dependencies, privileges or background behavior, reconsider whether the benefit warrants it.
4. Update affected instructions, validate links and run the skill's tests.
   Inspect its actual package contents and publish skill revisions separately from third-party changes, only within the user's authorization.
   Do not create recurring jobs or silently change machine settings.
5. Use the revised workflow on the next eligible task.
   Keep the change only if it improves the decision or measurably reduces unnecessary work without reducing evidence quality.
