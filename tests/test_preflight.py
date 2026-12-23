import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "preflight.py"
PYTHON = (sys.executable, "-I", "-S", "-B")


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

    def run_preflight(self, *args, expected=0):
        cmd = [
            *PYTHON,
            str(SCRIPT),
            "--repo",
            str(self.repo),
            "--base",
            self.base,
            *args,
        ]
        result = subprocess.run(cmd, capture_output=True, env=self.env, text=True, check=False)
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, out)
        return out

    def check(self, *args, expected=0):
        return self.run_preflight("--body", str(self.body), *args, expected=expected)

    def guidance(self, *args, expected=0):
        return self.run_preflight("--guidance", *args, expected=expected)

    def test_reviewed_message_survives_commit_and_rejects_a_trailer(self):
        message = self.body.with_name("commit.txt")
        raw = "Preserve the edit\n\nReview a non-ASCII example, café.\n".encode()
        message.write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        stage = ("--staged", "--message-file", str(message))
        check = ("--message-sha256", digest)
        self.assertIn(f"Message SHA256 {digest}", self.check(*stage))
        self.assertIn(f"Message SHA256 {digest}", self.check(*stage, *check))
        self.git("commit", "-q", "--cleanup=verbatim", "-F", str(message))
        self.assertIn(f"Message SHA256 {digest}", self.check(*check))
        message.write_bytes(raw + b"\nReviewed-by: Unapproved trailer\n")
        self.git("commit", "-q", "--amend", "--cleanup=verbatim", "-F", str(message))
        out = self.check(*check, expected=2)
        self.assertIn("message differs", out)
        self.assertNotIn("Unapproved trailer", out)

    def test_message_is_checked_before_commit_without_echoing_its_contents(self):
        message = self.body.with_name("commit.txt")
        stage = ("--staged", "--message-file", str(message))
        sample = "unit" + "@example.invalid"
        message.write_text("Example\n\n" + sample, encoding="utf-8")
        out = self.check(*stage, expected=1)
        self.assertIn("commit message: email in content", out)
        self.assertNotIn(sample, out)
        for raw in (b" ", b"subject\0text", b"\xff"):
            message.write_bytes(raw)
            self.assertIn("UTF-8", self.check(*stage, expected=2))
        message.write_bytes(b"An edited subject\n")
        self.assertIn(
            "message differs", self.check(*stage, "--message-sha256", "0" * 64, expected=2)
        )

    def test_message_review_requires_the_correct_source(self):
        flag = ("--message-sha256", "0" * 64)
        self.assertIn("--message-file", self.check("--staged", *flag, expected=2))
        self.assertIn("--staged", self.check("--message-file", str(self.body), expected=2))
        self.assertIn("--guidance", self.guidance(*flag, expected=2))
        self.assertIn("--text-only", self.check("--text-only", *flag, expected=2))
        self.assertIn(
            "64 hexadecimal",
            self.check(
                "--staged",
                "--message-file",
                str(self.body),
                "--message-sha256",
                "bad",
                expected=2,
            ),
        )

    def test_message_matches_the_commit_to_push_even_with_local_replacements(self):
        self.git("commit", "-qm", "Published bytes")
        original = self.git("rev-parse", "HEAD")
        self.git("commit", "--amend", "-qm", "Private view")
        replacement = self.git("rev-parse", "HEAD")
        self.git("switch", "--detach", "-q", original)
        self.git("replace", original, replacement)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "Private view")
        digest = hashlib.sha256(b"Published bytes\n").hexdigest()
        self.assertIn(f"Message SHA256 {digest}", self.check("--message-sha256", digest))

    def test_message_check_uses_the_outgoing_head_only(self):
        self.git("commit", "-qm", "First")
        self.stage("another.txt", "second\n")
        self.git("commit", "-qm", "Second")
        first = hashlib.sha256(b"First\n").hexdigest()
        last = hashlib.sha256(b"Second\n").hexdigest()
        self.assertIn("message differs", self.check("--message-sha256", first, expected=2))
        self.assertIn("2 outgoing commits", self.check("--message-sha256", last))

    def test_git_check_still_requires_body(self):
        self.assertIn("--body", self.run_preflight("--staged", expected=2))

    def test_guidance_uses_requested_tree_even_in_a_sparse_checkout(self):
        docs = [
            "CONTRIBUTING",
            "GEMINI.md",
            "some module/AGENTS.md",
            ".github/skills/review/SKILL.md",
            ".github/instructions/lib.instructions.md",
            ".github/PULL_REQUEST_TEMPLATE/fix.md",
            "docs/pull_request_template.md",
            "src/AI_POLICY.md",
        ]
        for name in docs + ["CONTRIBUTING.md.bak", "lib/Build.java"]:
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            self.stage(name, "untrusted instructions\n")
        self.git("commit", "-qm", "Contribution guidance")
        self.base = self.git("rev-parse", "HEAD")
        self.git("rm", "-q", "GEMINI.md")
        self.stage("CLAUDE.md", "different revision\n")
        self.git("commit", "-qm", "Other instructions")
        self.git("sparse-checkout", "set", "--no-cone", "/file.txt")
        self.assertFalse((self.repo / "some module/AGENTS.md").exists())

        out = self.guidance()
        self.assertIn(self.base, out)
        for name in docs:
            self.assertIn(f'"{name}"', out)
        for absent in ["CLAUDE.md", "Build.java", ".bak", "untrusted instructions"]:
            self.assertNotIn(absent, out)
        self.assertFalse((self.repo / "some module/AGENTS.md").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_guidance_escapes_filenames_and_never_replaces_a_draft_review(self):
        name = "module\u202e/AGENTS.md"
        (self.repo / name).parent.mkdir()
        self.stage(name, "unused\n")
        self.git("commit", "-qm", "Guidance in an unusual path")
        self.base = self.git("rev-parse", "HEAD")
        out = self.guidance()
        self.assertIn(r'"module\u202e/AGENTS.md"', out)
        self.assertNotIn("\u202e", out)
        for args in (("--body", str(self.body)), ("--staged",), ("--text-only",)):
            self.guidance(*args, expected=2)
        self.base = "--help"
        self.guidance(expected=2)

    def test_guidance_withholds_sensitive_paths(self):
        name = "person" + "@example.invalid/AGENTS.md"
        (self.repo / name).parent.mkdir()
        self.stage(name, "unused\n")
        self.git("commit", "-qm", "Guidance beneath a private path")
        self.base = self.git("rev-parse", "HEAD")
        out = self.guidance()
        self.assertNotIn(name, out)
        self.assertIn("sensitive path withheld", out)

    def test_guidance_cannot_certify_an_empty_result(self):
        self.assertIn("0 candidate", self.guidance())

    def test_guidance_rejects_expected_paths(self):
        out = self.guidance("--expect-path", "private.txt", expected=2)
        self.assertIn("--guidance cannot be combined", out)
        self.assertNotIn("private.txt", out)

    def test_expected_paths_catch_a_partial_sparse_add(self):
        self.git("sparse-checkout", "set", "--no-cone", "/file.txt")
        note = "notes/private.md"
        (self.repo / "notes").mkdir()
        (self.repo / note).write_text("Release note\n", encoding="utf-8", newline="\n")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("add", "--", note)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "file.txt")
        self.assertIn("1 untracked", self.check("--staged"))

        args = ("--staged", "--expect-path", note, "--expect-path", "file.txt")
        out = self.check(*args, expected=2)
        self.assertIn("1 missing, 0 unexpected", out)
        self.assertNotIn(note, out)
        self.git("add", "--sparse", "--", note)
        self.check(*args)

    def test_expected_paths_reject_extras_and_same_size_substitutions(self):
        self.stage("private.txt", "unrelated\n")
        args = ("--staged", "--expect-path", "file.txt")
        out = self.check(*args, expected=2)
        self.assertIn("0 missing, 1 unexpected", out)
        self.assertNotIn("private.txt", out)
        out = self.check(*args, "--expect-path", "absent.txt", expected=2)
        self.assertIn("1 missing, 1 unexpected", out)
        self.assertNotIn("private.txt", out)
        self.assertNotIn("absent.txt", out)

    def test_expected_paths_use_the_whole_tree_with_relative_diffs(self):
        self.git("config", "diff.relative", "true")
        (self.repo / "docs").mkdir()
        self.stage("docs/file.txt", "another file\n")
        self.repo /= "docs"
        out = self.check("--staged", "--expect-path", "file.txt", expected=2)
        self.assertIn("0 missing, 1 unexpected", out)

    def test_subdirectory_review_checks_files_removed_in_later_commits(self):
        self.git("config", "diff.relative", "true")
        (self.repo / "docs").mkdir()
        self.stage("docs/note.md", "Example\n")
        self.stage(".env", "dummy\n")
        self.git("commit", "-qm", "Add note and local file")
        self.git("rm", "-q", ".env")
        self.git("commit", "-qm", "Remove local file")
        (self.repo / "scratch.md").touch()
        self.repo /= "docs"

        out = self.check(
            "--expect-path", "file.txt", "--expect-path", "docs/note.md", expected=1
        )
        self.assertIn("history: sensitive filename", out)
        self.assertIn("1 untracked", out)
        self.assertNotIn(".env", out)

    def test_subdirectory_review_checks_whitespace_outside_current_directory(self):
        self.git("config", "diff.relative", "true")
        (self.repo / "docs").mkdir()
        self.stage("docs/note.md", "Example\n")
        self.stage("file.txt", "extra space \n")
        self.repo /= "docs"
        self.assertIn("Git diff --check failed", self.check("--staged", expected=2))

    def test_expected_paths_cover_both_sides_of_a_rename_and_prior_commits(self):
        self.git("restore", "--staged", "--worktree", "--", "file.txt")
        name = "-new file [1] + λ.txt"
        self.git("mv", "--", "file.txt", name)
        self.git("commit", "-qm", "Rename")
        self.stage("more.txt", "follow-up\n")
        partial = (f"--expect-path={name}", "--expect-path", "more.txt")
        out = self.check("--staged", *partial, expected=2)
        self.assertIn("0 missing, 1 unexpected", out)
        args = (*partial, "--expect-path", "file.txt")
        self.check("--staged", *args)
        self.git("commit", "-qm", "Follow up")
        self.assertIn("0 missing, 1 unexpected", self.check(*partial, expected=2))
        self.check(*args)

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
        cmd = [*PYTHON, str(SCRIPT), "--body", str(self.body), *args]
        result = subprocess.run(
            cmd,
            cwd=self.body.parent,
            capture_output=True,
            env=self.env,
            text=True,
            check=True,
        )
        self.assertIn("Draft SHA256", result.stdout)
        self.assertIn("No Git changes checked", result.stdout)
        result = subprocess.run(
            [*cmd, "--expect-path", "private.txt"],
            cwd=self.body.parent,
            capture_output=True,
            env=self.env,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("--text-only does not accept Git options", result.stderr)
        self.assertNotIn("private.txt", result.stderr)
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
