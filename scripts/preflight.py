#!/usr/bin/env python3
"""Check the outgoing Git tree and PR draft locally. No push or remote lookup."""

import argparse
import hashlib
import json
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


# Hints for a human reader, including files omitted from a sparse checkout.
GUIDANCE = re.compile(
    rb"(?i)(?:^|/)(?:(?:agents|claude|gemini|copilot-instructions|contributing|"
    rb"code[-_]of[-_]conduct|security|cla|dco|contributor[-_]license[-_]agreement|"
    rb"ai(?:[-_](?:usage|policy|guidelines|contributions?))?|pull_request_template|"
    rb"issue_template)(?:\.(?:md|markdown|rst|txt))?|"
    rb"(?:pull_request_template|issue_template)/[^/]+\.(?:md|ya?ml)|"
    rb"[^/]+\.instructions\.md|\.(?:github|agents|claude)/skills/.+/skill\.md)\Z"
)


class CheckError(Exception):
    pass


def git(repo, *args):
    cmd = ["git", "--no-pager", "-c", "core.fsmonitor=false", "-C", str(repo), *args]
    # A push sends the original objects, even if a local replacement changes Git's view.
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
    }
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


def changes(repo, base, tree, where, findings, expected_paths=None):
    args = (
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--no-relative",
        "--ignore-submodules=none",
    )
    raw = git(repo, *args, "--name-only", "-z", base, tree, "--")
    names = [name for name in raw.split(b"\0") if name]
    if expected_paths:
        expected = set(map(os.fsencode, expected_paths))
        actual = set(names)
        if actual != expected:
            raise CheckError(
                f"Patch paths differ from --expect-path ({len(expected - actual)} missing, "
                f"{len(actual - expected)} unexpected)."
            )
    for path in names:
        scan(path, where, findings)
        if SENSITIVE.search(path):
            findings[f"{where}: sensitive filename"] += 1
        if MEDIA.search(path):
            findings[f"{where}: inspect asset and metadata"] += 1
    # A real addition can start with "++ b/" and look like a file header.
    patch = git(
        repo, *args, "--no-color", "--unified=0", "--output-indicator-new=>", base, tree, "--"
    )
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
        if line.startswith(b">"):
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


def list_guidance(repo, ref):
    target = resolve(repo, ref)
    raw = git(repo, "ls-tree", "-r", "-z", "--name-only", "--full-tree", target)
    paths = [path for path in raw.split(b"\0") if GUIDANCE.search(path)]
    print(f"Upstream {target}")
    print(f"{len(paths)} candidate files. Check project and organization policies separately.")
    for path in paths:
        findings = Counter()
        scan(path, "path", findings)
        if findings:
            print("[sensitive path withheld, inspect the tree locally]")
        else:
            print(json.dumps(path.decode("utf-8", errors="surrogateescape")))
    return 0


def review_draft(args, findings):
    draft = args.body.read_bytes()
    if not draft.strip() or b"\0" in draft:
        raise CheckError("Use a nonempty UTF-8 body.")
    try:
        draft.decode("utf-8")
    except UnicodeError:
        raise CheckError("Use a UTF-8 body.") from None
    scan(draft, "body", findings)
    print(f"Body SHA256 {hashlib.sha256(draft).hexdigest()}")
    if not args.title_file:
        if args.draft_sha256 is not None or args.text_only:
            raise CheckError("This check requires a title file.")
        print("Body only, title unchecked.")
        return

    raw = args.title_file.read_bytes()
    title = raw.removesuffix(b"\r\n") if raw.endswith(b"\r\n") else raw.removesuffix(b"\n")
    try:
        line = title.decode("utf-8")
    except UnicodeError:
        raise CheckError("Use a UTF-8 title.") from None
    if not line.strip() or "\0" in line or "".join(line.splitlines()) != line:
        raise CheckError("Use one nonempty title line.")
    scan(title, "title", findings)
    digest = hashlib.sha256(b"rad-source-draft-v1\0" + title + b"\0" + draft).hexdigest()
    if args.draft_sha256 is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", args.draft_sha256):
            raise CheckError("Expected 64 hexadecimal digits for the reviewed draft.")
        if args.draft_sha256.lower() != digest:
            raise CheckError("Draft differs from the reviewed title or body.")
    print(f"Draft SHA256 {digest}")


def review_message(message, expected):
    if not message.strip() or b"\0" in message:
        raise CheckError("Use a nonempty UTF-8 commit message.")
    try:
        message.decode("utf-8")
    except UnicodeError:
        raise CheckError("Use a UTF-8 commit message.") from None
    digest = hashlib.sha256(message).hexdigest()
    if expected is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise CheckError("Expected 64 hexadecimal digits for the reviewed commit message.")
        if digest != expected.lower():
            raise CheckError("Commit message differs from the reviewed bytes.")
    print(f"Message SHA256 {digest}")


def review_git(args, findings):
    # A subdirectory can hide untracked files and narrow diffs with diff.relative.
    root = git(args.repo, "rev-parse", "--show-toplevel").removesuffix(b"\n")
    repo = Path(os.fsdecode(root))
    head, target = resolve(repo, "HEAD"), resolve(repo, args.base)
    base = git(repo, "merge-base", head, target).strip().decode()
    tree = (
        (git(repo, "write-tree") if args.staged else git(repo, "rev-parse", "HEAD^{tree}"))
        .strip()
        .decode()
    )
    if args.tree is not None and tree != args.tree:
        raise CheckError("Tree differs from the reviewed tree. Recheck before publishing.")
    if args.staged and staged_merge(repo, target):
        base = target
        findings["pending: inspect merge parents"] += 1
    count = changes(repo, base, tree, "patch", findings, args.expect_path)
    if not count:
        raise CheckError("The candidate has no changes from the common base.")
    git(repo, "diff", "--no-ext-diff", "--no-textconv", "--check", base, tree, "--")
    if args.message_file:
        planned = args.message_file.read_bytes()
        scan(planned, "commit message", findings)
        review_message(planned, args.message_sha256)
    # Inspect intermediate commits too. A later deletion does not erase a secret.
    revs = git(repo, "rev-list", "--reverse", f"{target}..{head}").splitlines()
    if not args.staged and args.message_sha256 is not None:
        if head.encode() not in revs:
            raise CheckError("No outgoing HEAD message to verify.")
        # Pretty formats can re-encode text and add a trailing newline.
        _, separator, raw = git(repo, "cat-file", "commit", head).partition(b"\n\n")
        if not separator:
            raise CheckError("Cannot read the outgoing commit message.")
        review_message(raw, args.message_sha256)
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
    print(
        f"{count} changed files, {len(revs)} outgoing commits, {untracked} untracked files excluded."
    )


def inspect(args):
    findings = Counter()
    review_draft(args, findings)
    if args.text_only:
        print("No Git changes checked.")
    else:
        review_git(args, findings)
    for finding, n in sorted(findings.items()):
        print(f"REVIEW {finding} ({n})")
    if args.text_only:
        print("Inspect the issue text, links and assets independently.")
    else:
        print(
            "Inspect the diff, full history, author, committer, text, links and assets independently."
        )
    return 1 if findings else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, help="Trusted Git checkout")
    parser.add_argument("--base", help="Fetched upstream revision, preferably a full SHA")
    parser.add_argument(
        "--guidance", action="store_true", help="List possible policy files at --base"
    )
    parser.add_argument("--body", type=Path, help="Local Markdown draft")
    parser.add_argument("--title-file", type=Path, help="File with one UTF-8 title line")
    parser.add_argument("--draft-sha256", help="Check the previously reviewed title and body")
    parser.add_argument(
        "--message-file", type=Path, help="Review a planned commit message with --staged"
    )
    parser.add_argument(
        "--message-sha256", help="Match the exact bytes of the planned message or outgoing HEAD"
    )
    parser.add_argument("--text-only", action="store_true", help="Review only an issue draft")
    parser.add_argument(
        "--staged", action="store_true", help="Check index plus outgoing history"
    )
    parser.add_argument(
        "--tree", help="Fail if the candidate differs from this reviewed Git tree"
    )
    parser.add_argument(
        "--expect-path",
        action="append",
        metavar="PATH",
        help="Require exactly these changed paths (repeat per repository-relative path)",
    )
    args = parser.parse_args(argv)
    patch_options = (
        args.staged
        or args.tree is not None
        or args.expect_path is not None
        or args.message_file is not None
        or args.message_sha256 is not None
    )
    if args.guidance:
        if not args.repo or not args.base:
            parser.error("Supply --repo and --base to list guidance")
        if (
            args.body
            or args.title_file
            or args.draft_sha256 is not None
            or patch_options
            or args.text_only
        ):
            parser.error("--guidance cannot be combined with draft or patch checks")
    elif not args.body:
        parser.error("Supply --body for a draft or patch check")
    elif args.text_only:
        if args.repo or args.base is not None or patch_options:
            parser.error("--text-only does not accept Git options")
    elif not args.repo or not args.base:
        parser.error("Supply --repo and --base for a Git review")
    elif args.message_file and not args.staged:
        parser.error("--message-file requires --staged")
    elif args.staged and args.message_sha256 is not None and not args.message_file:
        parser.error("--staged needs --message-file to check --message-sha256")
    try:
        if args.guidance:
            return list_guidance(args.repo, args.base)
        return inspect(args)
    except (CheckError, OSError) as exc:
        print(
            f"Preflight incomplete: {exc if isinstance(exc, CheckError) else 'Check local files and Git.'}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
