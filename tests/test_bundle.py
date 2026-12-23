import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.package_skill import FILES, ROOT, bundle


class BundleTests(unittest.TestCase):
    def test_standalone_offline_install_and_links(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp, "dirty tree")
            source.mkdir()
            for name in FILES:
                (source / name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / name, source / name)
            (source / "changes.json").write_text("unpublished", encoding="utf-8")
            (source / "references" / "private.md").write_text("unpublished", encoding="utf-8")
            (source / "scripts" / "debug.py").write_text("unpublished", encoding="utf-8")
            (source / "PRs.md").write_text("unpublished", encoding="utf-8")
            destination = Path(temp, "release.zip")
            bundle(source, destination)
            data = destination.read_bytes()
            bundle(source, destination)
            self.assertEqual(destination.read_bytes(), data)
            installed = Path(temp, "installed skills")
            with zipfile.ZipFile(destination) as archive:
                self.assertEqual(archive.namelist(), ["rad-source/" + name for name in FILES])
                archive.extractall(installed)
            skill = installed / "rad-source"
            for doc in skill.rglob("*.md"):
                body = doc.read_text(encoding="utf-8")
                for link in re.findall(r"\]\(([^)]+)\)", body):
                    if link.startswith("https://"):
                        continue
                    target = (doc.parent / link.partition("#")[0]).resolve()
                    self.assertTrue(target.is_relative_to(skill.resolve()))
                    self.assertTrue(target.is_file(), link)
            root = Path(temp, "not the skill")
            cmd = [sys.executable, "-B", str(skill / "scripts/tracker.py"), "--root", str(root)]
            subprocess.run([*cmd, "init"], cwd=temp, check=True, capture_output=True)
            self.assertEqual(
                json.loads((root / "changes.json").read_text(encoding="utf-8")), []
            )
            guide = (skill / "references/tracking.md").read_text(encoding="utf-8")
            sample = guide.split("\x60\x60\x60json\n", 1)[1].split("\n\x60\x60\x60", 1)[0]
            subprocess.run(
                [*cmd, "record", "-"],
                input=sample.encode(),
                cwd=temp,
                check=True,
                capture_output=True,
            )
            self.assertIn(
                json.loads(sample)["url"], (root / "PRs.md").read_text(encoding="utf-8")
            )
            subprocess.run(
                [sys.executable, "-B", str(skill / "scripts/preflight.py"), "--help"],
                cwd=temp,
                check=True,
                capture_output=True,
            )

    def test_license_is_required_in_the_portable_skill(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp, "checkout")
            for name in FILES:
                if name != "LICENSE":
                    (source / name).parent.mkdir(exist_ok=True, parents=True)
                    shutil.copyfile(ROOT / name, source / name)
            output = Path(temp, "skill.zip")
            with self.assertRaisesRegex(ValueError, "LICENSE"):
                bundle(source, output)
            self.assertFalse(output.exists())

    def test_no_partial_archive_when_source_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp, "previous.zip")
            archive.write_bytes(b"previous release")
            with self.assertRaises(ValueError):
                bundle(Path(temp), archive)
            self.assertEqual(archive.read_bytes(), b"previous release")
