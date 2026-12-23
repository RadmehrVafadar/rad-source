import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "preflight.py"


class PreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name, "new project")
        self.repo.mkdir()
        self.body = Path(temp.name, "pr.md")
        self.body.write_text("Reproduction and a control.\n", encoding="utf-8")
        self.env = {key: val for key, val in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test Contributor")
        self.git("config", "user.email", "unit" + "@example.invalid")
        self.stage("file.txt", "original\n")
        self.git("commit", "-qm", "Base")
        self.base = self.git("rev-parse", "HEAD")
        self.stage("file.txt", "corrected\n")

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True, stderr=subprocess.PIPE
        ).strip()

    def stage(self, name, data):
        (self.repo / name).write_text(data, encoding="utf-8", newline="\n")
        self.git("add", "--", name)

    def check(self, *args, expected=0):
        cmd = [
            sys.executable,
            "-B",
            str(SCRIPT),
            "--repo",
            str(self.repo),
            "--base",
            self.base,
            "--body",
            str(self.body),
            *args,
        ]
        result = subprocess.run(cmd, capture_output=True, env=self.env, text=True, check=False)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, out)
        return out

    def test_reviewed_tree_matches_head(self):
        tree = self.git("write-tree")
        self.assertIn(tree, self.check("--staged"))
        self.assertIn("Tree differs", self.check("--staged", "--tree", "", expected=2))
        self.git("commit", "-qm", "Fix behavior")
        self.assertIn(tree, self.check("--tree", tree))
        self.stage("file.txt", "different\n")
        self.assertIn("Tree differs", self.check("--staged", "--tree", tree, expected=2))

    def test_staged_upstream_merge_shows_only_the_proposed_changes(self):
        self.git("commit", "-qm", "Fix behavior")
        self.git("switch", "-qc", "upstream", self.base)
        self.stage("unrelated.txt", "ghp_" + "x" * 32 + "\n")
        self.git("commit", "-qm", "Upstream fixture")
        upstream = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "main")
        self.git("merge", "--no-commit", "--no-ff", upstream)

        self.assertIn("merge parent", self.check("--staged", expected=2))
        self.base = upstream
        self.stage("resolution.txt", "local edit\n")
        tree = self.git("write-tree")
        staged = self.check("--staged", expected=1)
        self.assertIn("inspect merge parents", staged)
        self.assertIn("2 changed files", staged)
        self.assertNotIn("access token", staged)

        self.git("commit", "-qm", "Merge upstream")
        final = self.check("--tree", tree, expected=1)
        self.assertIn("2 changed files", final)
        self.assertNotIn("access token", final)

    def test_title_and_body_are_bound_to_the_same_review(self):
        title = self.body.with_name("title.txt")
        title.write_bytes("Préserver les champs".encode() + b"\r\n")
        draft = self.body.read_bytes()
        args = ("--staged", "--title-file", str(title))
        out = self.check(*args)
        digest = out.split("Draft SHA256 ")[1].splitlines()[0]
        self.assertEqual(len(digest), 64)
        self.assertIn("Body SHA256", out)
        reviewed = (*args, "--draft-sha256", digest)
        title.write_bytes(title.read_bytes().removesuffix(b"\r\n"))
        self.check(*reviewed)

        self.body.write_bytes(draft.replace(b"\n", b"\r\n"))
        self.assertIn("Draft differs", self.check(*reviewed, expected=2))
        self.body.write_bytes(draft)
        title.write_bytes(b"A different title\n")
        self.assertIn("Draft differs", self.check(*reviewed, expected=2))
        self.assertIn("title unchecked", self.check("--staged"))
        self.check("--staged", "--draft-sha256", digest, expected=2)
        self.check(*args, "--draft-sha256", "z" * 64, expected=2)

    def test_title_diagnostics_never_quote_the_input(self):
        title = self.body.with_name("title.txt")
        args = ("--staged", "--title-file", str(title))
        for data in (b" ", b"two\nlines", b"two\rparts", b"NUL\x00", b"title\n\n", b"\xff"):
            title.write_bytes(data)
            self.assertIn("title", self.check(*args, expected=2))
        title.write_text("Authorization: Bearer " + "privateperson", encoding="utf-8")
        out = self.check(*args, expected=1)
        self.assertIn("REVIEW title: authorization header", out)
        self.assertNotIn("privateperson", out)

    def test_text_only_review_has_no_implicit_git_target(self):
        title = self.body.with_name("title.txt")
        title.write_text("Explain a defect", encoding="utf-8")
        args = ["--text-only", "--title-file", str(title)]
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--body", str(self.body), *args],
            cwd=self.body.parent,
            capture_output=True,
            env=self.env,
            text=True,
            check=True,
        )
        self.assertIn("Draft SHA256", result.stdout)
        self.assertIn("No Git changes checked", result.stdout)
        self.check(*args, expected=2)
        self.check(*args, "--tree", self.git("write-tree"), expected=2)

    def test_public_profile_link_is_not_a_home_directory(self):
        self.body.write_text(
            "[Source](https://example.org/users/123/author)\n", encoding="utf-8"
        )
        self.check("--staged")

    def test_personal_paths_and_credentials_are_flagged_without_echo(self):
        for source in [
            "/" + "home/privateperson/file",
            "file:" + "///Users/privateperson/thing",
            "D:" + "\\Users\\privateperson\\file",
            "Authorization: Bearer " + "privateperson",
            "token = " + "ghp_" + "privateperson" * 3,
            "https://example.org/?sig=" + "privateperson",
        ]:
            with self.subTest(source_type=source[:4]):
                self.body.write_text(source, encoding="utf-8")
                out = self.check("--staged", expected=1)
                self.assertNotIn("privateperson", out)
                self.assertIn("REVIEW body", out)

    def test_added_text_that_resembles_a_file_header_is_still_checked(self):
        self.stage("note.txt", "++ b/example?sig=" + "privateperson\n")
        out = self.check("--staged", expected=1)
        self.assertIn("REVIEW patch: signed URL", out)
        self.assertNotIn("privateperson", out)

    def test_sensitive_filename_is_not_echoed(self):
        self.stage(".env.secret", "dummy\n")
        out = self.check("--staged", expected=1)
        self.assertIn("sensitive filename", out)
        self.assertNotIn(".env.secret", out)

    def test_deleted_secret_in_earlier_commit(self):
        self.stage("extra.txt", "ghp_" + "z" * 32 + "\n")
        self.git("commit", "-qm", "First change")
        self.git("rm", "-q", "extra.txt")
        self.git("commit", "-qm", "Remove extra file")
        out = self.check(expected=1)
        self.assertIn("history: access token", out)
        self.assertNotIn("z" * 32, out)

    def test_unstaged_and_excluded_files_are_distinguished(self):
        (self.repo / "file.txt").write_text("work in progress\n", encoding="utf-8")
        (self.repo / "rough.md").write_text("scratch\n", encoding="utf-8")
        out = self.check("--staged", expected=1)
        self.assertIn("unstaged tracked", out)
        self.assertIn("1 untracked", out)

    def test_binary_needs_review(self):
        (self.repo / "demo.bin").write_bytes(bytes(range(255)))
        self.git("add", "demo.bin")
        self.assertIn("binary content", self.check("--staged", expected=1))

    def test_missing_base_and_empty_draft_stop(self):
        self.body.write_text(" ", encoding="utf-8")
        self.check("--staged", expected=2)
        self.base = "--help"
        self.check("--staged", expected=2)
