import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "tracker.py"


def record(**fields):
    return {
        "url": "https://github.com/example/widget/pull/10",
        "company": "Example",
        "created": "2025-06-02T10:30:00-04:00",
        "checked": "2025-06-02T15:30:00Z",
        "status": "Open",
        "rating": "Medium",
        "reason": "A reviewer reproduced it.",
        "change": "Keep the correct résumé when filtering.",
        "checks": "Unit tests passed.",
        "head": "a" * 40,
        **fields,
    }


class TrackerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name, "contribution ledger")
        self.data = self.root / "changes.json"
        self.view = self.root / "PRs.md"
        self.run_cli("init")

    def run_cli(self, *args, data=None, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--root", str(self.root), *args],
            input=json.dumps(data).encode() if data is not None else None,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr.decode(errors="replace"))
        return result.stdout.decode()

    def save(self, patch, ok=True):
        return self.run_cli("record", "-", data=patch, ok=ok)

    def rows(self):
        return json.loads(self.data.read_text(encoding="utf-8"))

    def test_empty_idempotent_and_utf8_input_file(self):
        self.run_cli("init")
        self.assertEqual(self.rows(), [])
        self.assertFalse(self.run_cli("queue"))
        file = self.root / "test case.json"
        file.write_text(json.dumps(record(), ensure_ascii=False), encoding="utf-8-sig")
        self.run_cli("record", str(file))
        self.assertEqual(self.rows()[0]["created"], "2025-06-02T14:30:00Z")
        self.assertIn("résumé", self.view.read_text(encoding="utf-8"))

    def test_upsert_preserves_original_time_and_unknown_fields(self):
        self.data.write_text(
            json.dumps([record(note="keep me", hosted={"failure": 1}, conflict="notes.md")]),
            encoding="utf-8",
        )
        self.run_cli("render")
        self.save(
            {
                "url": "https://github.com/Example/Widget/pull/10/",
                "head": "b" * 40,
                "checks": "Rechecked.",
            }
        )
        self.assertEqual(len(self.rows()), 1)
        row = self.rows()[0]
        self.assertEqual(row["note"], "keep me")
        self.assertNotIn("hosted", row)
        self.assertNotIn("conflict", row)
        self.assertEqual(row["created"], "2025-06-02T14:30:00Z")
        self.assertIn("b" * 40, self.run_cli("queue"))

    def test_state_and_order(self):
        self.save(record())
        second = record(
            url="https://github.com/example/widget/pull/11",
            created="2025-06-02T15:00:00Z",
            checked="2025-06-03T15:00:00Z",
            status="Draft",
        )
        self.save(second)
        page = self.view.read_text(encoding="utf-8")
        self.assertLess(page.index("PR #11"), page.index("PR #10"))
        queue = self.run_cli("queue")
        self.assertLess(queue.index("/10"), queue.index("/11"))
        self.save(
            {
                "url": record()["url"],
                "status": "Merged",
                "checks": "Merged after review.",
                "merged": "2025-06-04T10:00:00Z",
                "checked": "2025-06-04T11:00:00Z",
            }
        )
        self.assertNotIn("/10", self.run_cli("queue"))
        self.save({"url": record()["url"], "status": "Open", "checks": "Reopened."}, ok=False)
        self.assertEqual(self.rows()[0]["status"], "Merged")

    def test_bad_updates_cannot_damage_ledger(self):
        self.save(record())
        before = self.data.read_bytes(), self.view.read_bytes()
        for patch in [
            {"head": "b" * 40},
            {"head": "wrong", "checks": "Reviewed."},
            {"status": "Closed"},
            {"created": "2025-06-01T10:00:00Z"},
            {"checked": "2025-06-02T14:55:00Z"},
            {"checked": "2025-06-02T16:00:00"},
            {"checked": "2025-06-01T00:00:00Z"},
            {"checks": "=SUM(1,2)"},
            {"company": "two\nlines"},
            {"git_token": "ignored"},
            {"issue": "https://site.invalid/path?temporary=abc"},
            {"issue": "http://site.invalid/path"},
            {"issue": "https://username:credential@example.invalid/path"},
            {"rating": "Guaranteed"},
            {"url": "https://github.com/example/widget/pull/10?extra=1"},
        ]:
            with self.subTest(keys=list(patch)):
                self.save({"url": record()["url"], **patch}, ok=False)
                self.assertEqual(before, (self.data.read_bytes(), self.view.read_bytes()))

    def test_untrusted_link_text_cannot_embed_images(self):
        self.save(record(change="![image](https://example.invalid/file) <img>"))
        page = self.view.read_text(encoding="utf-8")
        self.assertNotIn("![image]", page)
        self.assertNotIn("<img>", page)

    def test_protect_custom_view_lock_and_recovery(self):
        manual = "Personal notes\n"
        self.view.write_text(manual, encoding="utf-8")
        self.save(record(), ok=False)
        self.run_cli("render", ok=False)
        self.assertEqual(self.view.read_text(encoding="utf-8"), manual)
        self.view.unlink()
        self.run_cli("render")
        lock = self.root / ".rad-source.lock"
        lock.touch()
        self.save(record(), ok=False)
        self.assertTrue(lock.exists())
        lock.unlink()
        self.save(record())
        self.view.write_text(manual + self.view.read_text(encoding="utf-8"), encoding="utf-8")
        self.save(record(), ok=False)
        self.run_cli("render")
        self.assertEqual(len(self.rows()), 1)
        self.assertNotIn(manual, self.view.read_text(encoding="utf-8"))

    def test_private_export_uses_only_the_validated_snapshot_and_fresh_view(self):
        self.save(record())
        fresh = self.view.read_bytes()
        rows = self.rows()
        rows[0]["hosted"] = {"pending": 1}
        self.data.write_text(json.dumps(rows), encoding="utf-8-sig")
        self.view.write_text("Private scratch notes", encoding="utf-8")
        (self.root / "notes.txt").write_text("Private scratch notes", encoding="utf-8")
        original = self.data.read_bytes()
        target = self.root.parent / "private backup.zip"
        self.run_cli("export", str(target))
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(sorted(archive.namelist()), ["PRs.md", "changes.json"])
            self.assertEqual(archive.read("changes.json"), original)
            self.assertEqual(archive.read("PRs.md"), fresh)
        self.assertEqual(self.data.read_bytes(), original)
        self.assertEqual(self.view.read_text(encoding="utf-8"), "Private scratch notes")
        if sys.platform != "win32":
            self.assertEqual(target.stat().st_mode & 0o077, 0)

    def test_export_refuses_clobbering_and_invalid_inputs(self):
        existing = self.root / "old.zip"
        existing.write_bytes(b"old")
        self.run_cli("export", str(existing), ok=False)
        self.assertEqual(existing.read_bytes(), b"old")
        self.run_cli("export", str(self.root / "bad.txt"), ok=False)
        new = self.root / "new.zip"
        self.data.write_text(json.dumps([record(), record()]), encoding="utf-8")
        self.run_cli("export", str(new), ok=False)
        self.assertFalse(new.exists())

    def test_reject_duplicate_existing_entries(self):
        self.data.write_text(json.dumps([record(), record()]), encoding="utf-8")
        self.run_cli("queue", ok=False)
        self.run_cli("render", ok=False)
