# Rad Source

Rad Source is a portable agent skill for finding open-source bugs, proving a fix, and looking after the pull request.

Try asking your agent to `Use $rad-source to find one reproducible Python bug in a maintained SDK. Check for existing fixes and draft the patch with a before/after demo. Keep everything local.`

## Features

- Finds reports in issue trackers and user communities, then checks for competing work.
- Turns bug reports into failing tests and demos reviewers can verify.
- Reviews dependencies and build steps before running unfamiliar code.
- Finds [project instructions](references/selection.md#find-guidance-outside-a-sparse-checkout) even when a sparse checkout hides them.
- Checks contributor permissions and the exact patch, title and body before publication.
- Separates code failures from maintainer approvals and infrastructure problems.
- Keeps a private, phone-readable PR tracker that travels with you.

## Quick start

Clone the skill into your personal skills folder.

```sh
git clone https://github.com/RadmehrVafadar/rad-source.git "$HOME/.agents/skills/rad-source"
```

Alternatively, download the repository ZIP, extract it and rename the inner folder to `rad-source`.
Place that folder under `~/.agents/skills/` or your project's `.agents/skills/`.
The file `rad-source/SKILL.md` should be directly inside the installed folder.
For other agent hosts, use their skill directory or point the agent at [SKILL.md](SKILL.md).
See the [Codex skill locations](https://developers.openai.com/codex/skills/).

Start a session in your working project and ask for one specific outcome.

- `Use $rad-source to find a difficult bug with user impact. Show me the evidence before coding.`
- `Use $rad-source on this issue. Reproduce it, test the fix and prepare a PR. Ask before publishing.`
- `Use $rad-source to review my tracked PRs. Which failures need a code change? No new PRs.`

The instructions work on their own.
The local helpers need Python 3.10+ and the preflight check also uses Git.
They do not use network services, create PRs or need a token.
Your agent uses your authorized tools for live work.

To start an empty tracker, run these commands from the skill folder.
Choose a private directory outside the skill and any upstream clone.

```sh
python scripts/tracker.py --root "$HOME/my-contributions" init
python scripts/tracker.py --root "$HOME/my-contributions" queue
```

Open `PRs.md` in that directory on your phone.
To move your records, [export a private copy](references/tracking.md#transfer-a-private-copy).

```sh
python scripts/tracker.py --root "$HOME/my-contributions" export "$HOME/my-contributions.zip"
```

This unencrypted ZIP contains your ledger and a fresh phone view.
Keep it separate from the public skill.

## Docs

- [Find a useful issue](references/selection.md) covers ownership, community evidence and duplicate checks.
- [Verify a fix](references/verification.md) gives examples of tests that catch silent failures.
- [Publish safely](references/publication.md) explains project policies, review and updating an existing branch.
- [Maintain PRs](references/maintenance.md) explains checks, conflicts and review feedback.
- [Track your work](references/tracking.md) shows how to record submissions and update the phone view.

## Development

Run `python -B -m unittest discover -s tests` for the offline test suite.
Run `python tools/package_skill.py` to build and check a portable ZIP in `dist/`.
The archive contains only the listed runtime files and the license.

## License

Rad Source is available under the [MIT License](LICENSE).
