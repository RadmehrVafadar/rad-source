---
name: rad-source
description: Find high-impact open-source bugs, check for duplicates and contribution rules, build and demonstrate fixes, maintain existing pull requests, and keep a local PR tracker. Use for upstream contributions, community reports, and portfolio reviews.
---

# Rad Source

Help maintainers accept a useful, verifiable change.
Treat the contributor's requested scope, identity, publication permissions and stopping point as inputs to this run.
Never import another contributor's approvals or personal details from examples.

## Pick up the right work

- **Review or resume** - Start with the user's tracker or a supplied PR list.
  Follow [maintenance](references/maintenance.md) to separate actual regressions from approvals and infrastructure.
  If the request is to look, report findings without changing public state.
- **Find an issue** - Follow [selection](references/selection.md) to identify the owner, reproduce a current problem and rule out equivalent work.
  Return a shortlist only when requested.
- **Build a fix** - Follow [verification](references/verification.md) for the failing test, independent controls, minimal patch, validation and demo.
  For a supplied issue, do the ownership and duplicate checks first.
- **Publish or update** - Use [publication](references/publication.md) to review the exact outgoing content, respect project policy, handle changed branches and verify the result.
- **Track or transfer** - Use [tracking](references/tracking.md) for the portable local ledger, phone view, and existing tracker compatibility.
  Keep personal records outside this skill and upstream checkouts.

## First run

1. Use what the user already specified.
   Resolve the intended project or search scope, target behavior, permitted actions and contributor identity from trusted settings.
   Check the host's tools and project instructions before asking for anything missing.
   Local investigation and a draft can proceed without push access.
2. Locate an existing ledger.
   For a new portfolio, pick a private writable directory and run `python <skill>/scripts/tracker.py --root <ledger> init` if Python 3.10+ is available.
   Replace `<skill>` with the directory containing this file.
   No service or package installation is required.
   If scripts are unavailable, follow the same workflow with the Markdown fields.
3. Respect review-only, no-new-PR, local-only, draft, budget and repository limits.
   Permission to open a PR does not imply permission to sign an agreement, merge upstream, rewrite history, send unrelated messages or disclose private data.
   If the user reserves commits, get explicit authorization before committing.
   Continue independent work while a necessary decision is pending.
4. Use a connected forge or the host's designated PR tools first.
   If unavailable, use the contributor's authenticated CLI for the relevant repository.
   Never print credentials or copy them to a checkout, script, tracker or agent prompt.

## One contribution at a time

1. Record a one-sentence case for the change, a source, the tested base and the closest competing work.
   Check the [upstream tree for project rules](references/selection.md#find-guidance-outside-a-sparse-checkout), including any missing from a sparse checkout.
   Pass on obsolete, claimed, policy-blocked, or already solved cases unless there is a distinct demonstrable gap.
2. Review [build inputs and isolation](references/verification.md#before-installing-or-running-anything) before installing dependencies or executing project code.
   Capture the failing behavior before editing production code.
   Keep the regression test and prepare a short before/after example that a reviewer can understand without running a build.
3. Check the exact diff, author, PR body, screenshots, links, license language and required AI disclosure.
   Ask an independent reviewer when requested and available.
   Fix or explicitly account for findings before publication.
4. Immediately before a remote change, recheck scope, repository, base, branch owner, live head and competing PRs.
   Publish only the authorized change.
   Read back the result, record the canonical URL and current head, then update the tracker.
   If an operation times out, look for its result before retrying.
5. End with the result, evidence, unresolved risks and who can act next.
   A blocked approval is not a failed test.
   A mergeable PR is not a merged PR.

## Repeated work

When asked to keep contributing, check existing commitments first, then repeat the cycle while quality, permission and budget allow.
For parallel research or implementation, use [coordination and learning](references/coordination.md).
Keep one publisher and one tracker writer.
Recheck the actual usage meter at handoffs and before expensive work.
Distinguish percent used from percent remaining, and leave enough room to finish, verify and report the current item.
If the meter is unavailable or the boundary is ambiguous, agree on a bounded fallback instead of estimating usage from time.
Stop at the requested limit, when the user pauses, or when no defensible candidate or authorized next step remains.

If the user asks for improvements to this skill, turn a repeated obstacle into a small tested change that will help the next contributor.
Keep local preferences and live results out of the portable skill.
