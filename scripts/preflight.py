#!/usr/bin/env python3
"""Check the outgoing Git tree and PR draft locally. No push or remote lookup."""

import argparse
import hashlib
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

# These are review prompts. Do not include matched content in diagnostics.
RULES = {
    "private key": rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    "access token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{26,})\b",
    "authorization header": rb"(?i)authorization[\"']?\s*[:=]\s*[\"']?(?:bearer|basic)\s+\S{8,}",
    "credential literal": rb"(?i)\b(?:password|secret|api[_-]?key|access[_-]?token)[\"']?\s*[:=]\s*[\"']?[^\s\"'$<>]{10,}",
    "credentials in URL": rb"(?i)https?://[^/\s]+:[^/\s]+@",
    "signed URL": rb"(?i)[?&](?:x-amz-signature|access_token|sig|api_key)=[^&\s]{8,}",
    "local path": rb"(?i)(?:[A-Z]:[\\/]+Users[\\/]+|(?<![a-z0-9./_-])(?:file://)?/(?:home|Users)/)[^/\\\s]+[/\\]",
    "email in content": rb"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
}
SENSITIVE = re.compile(
    rb"(?i)(?:^|/)(?:\.env(?:\..*)?|\.npmrc|\.pypirc|\.netrc|id_(?:rsa|ed25519)|"
    rb"credentials(?:\.json)?|changes\.json|PRs\.md|PR-review\.md|[^/]+\.(?:pem|key|pfx|p12|log|sqlite|db|zip))$"
)
MEDIA = re.compile(rb"(?i)\.(?:png|gif|jpe?g|webp|svg|webm|mov|mp4|pdf|xlsx|ipynb)$")


class CheckError(Exception):
    pass


def git(repo, *args):
    cmd = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-C", str(repo), *args]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
    result = subprocess.run(cmd, capture_output=True, env=env, check=False)
    if result.returncode:
        if "--check" in args:
            raise CheckError(
                "Git diff --check failed. Inspect whitespace and conflict markers locally."
            )
        raise CheckError(
            f"Git {args[0]} failed. Verify the checkout, history and inputs locally."
        )
    return result.stdout


def resolve(repo, ref):
    return (
        git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        .strip()
        .decode()
    )


def scan(data, where, findings):
    for label, pattern in RULES.items():
        if re.search(pattern, data):
            findings[f"{where}: {label}"] += 1


def changes(repo, base, tree, where, findings):
    args = (
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--ignore-submodules=none",
    )
    raw = git(repo, *args, "--name-only", "-z", base, tree, "--")
    names = [name for name in raw.split(b"\0") if name]
    for path in names:
        scan(path, where, findings)
        if SENSITIVE.search(path):
            findings[f"{where}: sensitive filename"] += 1
        if MEDIA.search(path):
            findings[f"{where}: inspect asset and metadata"] += 1
    patch = git(repo, *args, "--no-color", "--unified=0", base, tree, "--")
    additions = []
    for line in patch.splitlines():
        if line.startswith((b"Binary files ", b"GIT binary patch")):
            findings[f"{where}: binary content"] += 1
        if line.startswith(
            (
                b"new file mode 120000",
                b"new file mode 160000",
                b"new mode 120000",
                b"new mode 160000",
            )
        ):
            findings[f"{where}: symlink or submodule"] += 1
        if line.startswith(b"+") and not line.startswith(b"+++ b/"):
            additions.append(line[1:])
    scan(b"\n".join(additions), where, findings)
    return len(names)


def staged_merge(repo, target):
    # A merge has not moved HEAD yet. Diff its resolution against the incoming
    # upstream commit, without treating unrelated upstream files as our patch.
    path = git(repo, "rev-parse", "--git-path", "MERGE_HEAD").rstrip(b"\n")
    try:
        parents = (repo / os.fsdecode(path)).read_bytes().splitlines()
    except FileNotFoundError:
        return False
    if parents != [target.encode()]:
        raise CheckError("Expected a single pending merge parent matching --base.")
    return True


def inspect(args):
    repo = args.repo
    head, target = resolve(repo, "HEAD"), resolve(repo, args.base)
    base = git(repo, "merge-base", head, target).strip().decode()
    tree = (
        (git(repo, "write-tree") if args.staged else git(repo, "rev-parse", "HEAD^{tree}"))
        .strip()
        .decode()
    )
    if args.tree and tree != args.tree:
        raise CheckError("Tree differs from the reviewed tree. Recheck before publishing.")
    draft = args.body.read_bytes()
    if not draft.strip() or b"\0" in draft:
        raise CheckError("Use a nonempty UTF-8 PR body.")
    try:
        draft.decode("utf-8")
    except UnicodeError:
        raise CheckError("Use a UTF-8 PR body.") from None
    findings = Counter()
    if args.staged and staged_merge(repo, target):
        base = target
        findings["pending: inspect merge parents"] += 1
    scan(draft, "body", findings)
    count = changes(repo, base, tree, "patch", findings)
    if not count:
        raise CheckError("The candidate has no changes from the common base.")
    git(repo, "diff", "--no-ext-diff", "--no-textconv", "--check", base, tree, "--")
    # Inspect intermediate commits too. A later deletion does not erase a secret.
    revs = git(repo, "rev-list", "--reverse", f"{target}..{head}").splitlines()
    for rev in revs:
        commit = rev.decode()
        message = git(repo, "show", "-s", "--format=%B", commit)
        scan(message, "commit message", findings)
        line = git(repo, "rev-list", "-1", "--parents", commit).split()
        if len(line) < 2:
            raise CheckError(
                "An outgoing commit has no visible parent. Fetch sufficient history."
            )
        if len(line) > 2:
            findings["history: inspect merge parents"] += 1
        elif commit != head or args.staged:
            changes(repo, line[1].decode(), commit, "history", findings)
    if args.staged:
        if git(repo, "diff", "--no-ext-diff", "--no-textconv", "--name-only", "-z", "--"):
            findings["checkout: unstaged tracked changes"] += 1
    else:
        if git(
            repo,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--name-only",
            "-z",
            "HEAD",
            "--",
        ):
            findings["checkout: tracked changes outside the commit"] += 1
    untracked = git(repo, "ls-files", "--others", "--exclude-standard", "-z").count(b"\0")
    print(f"Upstream {target}\nPatch base {base}\nHead {head}\nTree {tree}")
    print(f"Body SHA256 {hashlib.sha256(draft).hexdigest()}")
    print(
        f"{count} changed files, {len(revs)} outgoing commits, {untracked} untracked files excluded."
    )
    for finding, n in sorted(findings.items()):
        print(f"REVIEW {finding} ({n})")
    print(
        "Inspect the diff, full history, author, committer, text, links and assets independently."
    )
    return 1 if findings else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path, help="Trusted Git checkout")
    parser.add_argument(
        "--base", required=True, help="Fetched upstream revision, preferably a full SHA"
    )
    parser.add_argument(
        "--body", required=True, type=Path, help="Local proposed PR description"
    )
    parser.add_argument(
        "--staged", action="store_true", help="Check index plus outgoing history"
    )
    parser.add_argument(
        "--tree", help="Fail if the candidate differs from this reviewed Git tree"
    )
    args = parser.parse_args(argv)
    try:
        return inspect(args)
    except (CheckError, OSError) as exc:
        print(
            f"Preflight incomplete: {exc if isinstance(exc, CheckError) else 'Check local files and Git.'}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
