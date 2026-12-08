"""The Python tools must write UTF-8 whatever the host's default encoding is.

On Windows a piped stdout used by command-line tools defaults
to the ANSI code page, cp1252 on most Western installs. A tool that prints a
posting title, company, CV line or file name outside that code page then dies
with UnicodeEncodeError before the workflow sees any output: `/rank` could not
list a single Cyrillic, CJK, Devanagari, Polish or Turkish posting.

Each case runs the real CLI in a child process with a legacy stdout forced via
PYTHONIOENCODING, so the Linux CI job reproduces what Windows users hit. The
child must exit cleanly and its bytes must decode as UTF-8.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"

# One name per script family that cp1252 cannot encode.
CYRILLIC = "Яндекс"
CJK = "腾讯"


def run_legacy_stdout(argv, cwd=None):
    """Run a tool the way a Western-locale Windows host pipes it."""
    env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
    return subprocess.run([sys.executable, *map(str, argv)], cwd=cwd, env=env, capture_output=True)


class ToolsWriteUtf8(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)

    def assert_clean_utf8(self, proc, expect_code, *needles, stream="stdout"):
        err = proc.stderr.decode("utf-8", "replace")
        self.assertNotIn("UnicodeEncodeError", err)
        self.assertEqual(proc.returncode, expect_code, err)
        text = getattr(proc, stream).decode("utf-8")
        for needle in needles:
            self.assertIn(needle, text)
        return text

    def write_state(self, seen):
        state = self.tmp / "seen_jobs.json"
        state.write_text(json.dumps({"version": 1, "seen": seen}, ensure_ascii=False), encoding="utf-8")
        return state

    @staticmethod
    def entry(company, title):
        return {
            "title": title, "company": company, "url": "https://example.com/jobs/123456",
            "portal": "example", "status": "new", "first_seen": "2026-09-20",
        }

    def test_job_key_audit_reports_non_latin_entries(self):
        state = self.write_state({f"{CYRILLIC}_Инженер": self.entry(CYRILLIC, "Инженер")})
        proc = run_legacy_stdout([TOOLS / "job_key.py", "--audit", state])
        self.assertNotIn(b"UnicodeEncodeError", proc.stderr)
        self.assertIn(CYRILLIC, proc.stdout.decode("utf-8"))

    def test_verify_pdf_names_a_non_latin_file_in_its_error(self):
        missing = self.tmp / f"main_{CJK}_engineer.pdf"
        proc = run_legacy_stdout([TOOLS / "verify_pdf.py", missing])
        self.assert_clean_utf8(proc, 1, CJK, stream="stderr")

if __name__ == "__main__":
    unittest.main()
