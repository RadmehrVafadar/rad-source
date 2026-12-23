#!/usr/bin/env python3
"""A private, local pull request ledger. No network requests or credentials."""

import argparse
import json
import os
import re
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

STATES = ("Open", "Draft", "Merged", "Closed")
RATINGS = ("Low", "Medium", "High")
PR = re.compile(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)/?")
MARKER = "<!-- rad-source: generated from changes.json -->"
TEXT = ("company", "change", "reason", "checks")
ALLOWED = set(TEXT) | {
    "url",
    "created",
    "checked",
    "status",
    "rating",
    "issue",
    "head",
    "merged",
    "demo",
    "conflict",
    "project",
}


def stamp(value):
    """Require an offset so a machine's local zone cannot silently change a record."""
    if not isinstance(value, str):
        raise ValueError("A timestamp is missing")
    try:
        parsed = datetime.fromisoformat(
            value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else "")
        )
    except ValueError:
        raise ValueError("Expected an ISO 8601 timestamp") from None
    if parsed.utcoffset() is None:
        raise ValueError("Supply a time zone or Z")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def canonical(value):
    match = PR.fullmatch(value) if isinstance(value, str) else None
    if not match or match[2] in {".", ".."}:
        raise ValueError("Expected https://github.com/owner/repo/pull/number")
    return value.rstrip("/")


def safe_link(url):
    if not isinstance(url, str) or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError("Invalid source URL")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.query
        or "\\" in url
        or not re.fullmatch(r"[a-zA-Z0-9.-]+", parts.netloc)
    ):
        raise ValueError(
            "Use a public HTTPS permalink without credentials, ports or query strings"
        )
    return quote(url, safe="/:%.#-_")


def validate(row):
    row["url"] = canonical(row.get("url"))
    for key in TEXT + ("demo", "project", "conflict"):
        if key not in TEXT and row.get(key) is None:
            continue
        value = row.get(key)
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 2000
            or any(ord(c) < 32 for c in value)
            or value.lstrip()[0] in "=+@-"
        ):
            raise ValueError(f"Provide plain, nonempty, single-line text for {key}")
    if row.get("status") not in STATES or row.get("rating") not in RATINGS:
        raise ValueError("Invalid status or merge likelihood")
    for key in ("created", "checked"):
        row[key] = stamp(row.get(key))
    if row["checked"] < row["created"]:
        raise ValueError("Check time predates opening")
    if row.get("merged") is not None:
        row["merged"] = stamp(row["merged"])
        if row["status"] != "Merged" or not row["created"] <= row["merged"] <= row["checked"]:
            raise ValueError("Inconsistent merge time or status")
    if row.get("issue") is not None:
        safe_link(row["issue"])
    head = row.get("head")
    if head is not None and (
        not isinstance(head, str) or not re.fullmatch(r"[\da-fA-F]{40}|[\da-fA-F]{64}", head)
    ):
        raise ValueError("Supply a full hexadecimal head SHA")
    return row


def parse_rows(payload):
    rows = json.loads(payload.decode("utf-8-sig"))
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected an array of records")
    seen = set()
    for row in rows:
        key = validate(row)["url"].casefold()
        if key in seen:
            raise ValueError("Duplicate PR in ledger")
        seen.add(key)
    return rows


def read_rows(path):
    return parse_rows(path.read_bytes())


def apply(rows, patch):
    if not isinstance(patch, dict) or patch.keys() - ALLOWED:
        raise ValueError("Expected a record with documented fields only")
    url = canonical(patch.get("url"))
    old = next((r for r in rows if r["url"].casefold() == url.casefold()), None)
    now = datetime.now(timezone.utc).isoformat()
    updated = {**(old or {}), "checked": now, **patch}
    if old is not None:
        updated["url"] = old["url"]
        if stamp(updated["created"]) != old["created"]:
            raise ValueError("The original opening time must not change")
        if stamp(updated["checked"]) < old["checked"]:
            raise ValueError("Refusing an older observation")
        if old["status"] == "Merged" and updated["status"] != "Merged":
            raise ValueError("A merged PR cannot reopen")
        if updated.get("head") != old.get("head"):
            if not patch.get("head") or not patch.get("checks"):
                raise ValueError("A new head needs a new checks summary and full SHA")
            updated.pop("hosted", None)
            if "conflict" not in patch:
                updated.pop("conflict", None)
        if updated["status"] != old["status"] and "checks" not in patch:
            raise ValueError("Include current checks when status changes")
    validate(updated)
    if old is None:
        rows.append(updated)
    else:
        rows[rows.index(old)] = updated


def plain(text):
    return re.sub(r"([\\\x60*_\[\]<>#!|~])", r"\\\1", text)


def render(rows):
    counts = [f"{sum(r['status'] == state for r in rows)} {state.lower()}" for state in STATES]
    out = [
        "# Open source contributions",
        "",
        f"**{len(rows)} submitted**",
        "",
        ", ".join(counts),
        "",
    ]
    if rows:
        out.extend(["Times are UTC. Merge likelihood is an estimate.", ""])
    for r in sorted(rows, key=lambda row: row["created"], reverse=True):
        owner, repo, number = PR.fullmatch(r["url"]).groups()
        project = r.get("project") or f"{owner}/{repo}"
        opened = r["created"].replace("T", " ")[:-1]
        checked = r["checked"].replace("T", " ")[:-1]
        out.extend(
            [
                f"## {plain(r['company'])} - {plain(project)}",
                "",
                f"**{r['status']}** - [PR #{number}]({r['url']})",
                "",
                f"Opened {opened}",
                "",
                plain(r["change"]),
                "",
            ]
        )
        if r.get("demo"):
            out.extend([f"Demo - {plain(r['demo'])}", ""])
        if r["status"] in ("Open", "Draft"):
            out.extend([f"**{r['rating']} merge likelihood.**", plain(r["reason"]), ""])
        if r.get("conflict"):
            out.extend([f"Conflict - {plain(r['conflict'])}", ""])
        out.extend([plain(r["checks"]), ""])
        if r.get("issue"):
            out.extend([f"[Issue or report]({safe_link(r['issue'])})", ""])
        out.extend([f"Checked {checked}", ""])
    return "\n".join(out + [MARKER, ""])


def export_private(data, target):
    if target.suffix.lower() != ".zip":
        raise ValueError("Choose a new private .zip file")
    if target.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Keep private exports outside the skill folder")
    if data.is_symlink() or not data.is_file():
        raise ValueError("Expected a regular changes.json file")

    # One snapshot keeps both members in sync, even during a ledger update.
    payload = data.read_bytes()
    rows = parse_rows(payload)
    files = {"changes.json": payload, "PRs.md": render(rows).encode("utf-8")}
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
    try:
        with os.fdopen(fd, "w+b") as stream:
            with zipfile.ZipFile(stream, "w") as archive:
                for name, content in files.items():
                    archive.writestr(zipfile.ZipInfo(name), content, zipfile.ZIP_DEFLATED)
            with zipfile.ZipFile(stream) as check:
                if check.namelist() != list(files) or any(
                    check.read(name) != content for name, content in files.items()
                ):
                    raise ValueError("Private export verification failed")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    print(f"Verified {len(rows)} PRs in a private, unencrypted ZIP")


def atomic_write(path, text):
    fd, name = tempfile.mkstemp(prefix=".rad-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def writer(root):
    lock = root / ".rad-source.lock"
    try:
        handle = lock.open("x", encoding="utf-8")
    except FileExistsError:
        raise ValueError("Ledger locked. Check for an active writer before recovery") from None
    try:
        with handle:
            yield
    finally:
        lock.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Private ledger directory")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Create an empty ledger or verify an existing one")
    record = sub.add_parser("record", help="Insert or update one PR by canonical URL")
    record.add_argument("input", help="UTF-8 JSON file, or - for stdin")
    sub.add_parser("render", help="Rebuild PRs.md from changes.json")
    export = sub.add_parser("export", help="Copy the ledger and a fresh view to a private ZIP")
    export.add_argument("output", type=Path, help="New .zip path outside the skill folder")
    sub.add_parser(
        "queue", help="List unmerged URLs and last checked heads, oldest check first"
    )
    args = parser.parse_args(argv)
    root = args.root.expanduser().resolve()
    data, view = root / "changes.json", root / "PRs.md"
    if args.command == "queue":
        rows = read_rows(data)
        for r in sorted(rows, key=lambda row: row["checked"]):
            if r["status"] in ("Open", "Draft"):
                print(r["url"], r.get("head") or "-", r["checked"], r["status"], sep="\t")
        return
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Choose a private ledger outside the skill folder")
    if args.command == "export":
        export_private(data, args.output.expanduser())
        return
    if args.command == "init":
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with writer(root):
        if data.is_symlink() or view.is_symlink():
            raise ValueError("Refusing a symlinked ledger or phone view")
        new = not data.exists()
        if new and (args.command != "init" or view.exists()):
            raise ValueError("Missing ledger. Choose a new directory and run init")
        rows = [] if new else read_rows(data)
        if view.exists():
            saved = view.read_text(encoding="utf-8-sig")
            if not saved.endswith(MARKER + "\n"):
                raise ValueError("Refusing to replace a custom PRs.md")
            if args.command != "render" and saved != render(rows):
                raise ValueError("View edited or stale. Save manual work and run render")
        if args.command == "record":
            text = (
                sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
            )
            apply(rows, json.loads(text.decode("utf-8-sig")))
        markdown = render(rows)
        if new or args.command == "record":
            atomic_write(data, json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
        atomic_write(view, markdown)
        if read_rows(data) != rows or view.read_text(encoding="utf-8") != markdown:
            raise ValueError("Saved ledger or view differs from expected data")
    print(f"Verified {len(rows)} PRs in changes.json and PRs.md")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f"Tracker stopped: {error}")
