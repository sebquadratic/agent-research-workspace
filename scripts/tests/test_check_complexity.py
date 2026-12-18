import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKER = REPO_ROOT / "scripts" / "check_complexity.py"
PROJECTION = REPO_ROOT / "harness" / "projection.py"


class ComplexityRatchetTests(unittest.TestCase):
    def run_checker(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CHECKER)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_baseline_keys_do_not_include_line_numbers(self):
        baseline = (REPO_ROOT / "complexity-baseline.json").read_text(encoding="utf-8")
        self.assertNotIn("117:4:", baseline)
        self.assertIn("harness/projection.py:Projector.replay_snapshot", baseline)

    def test_comment_only_edit_does_not_break_ratchet(self):
        original = PROJECTION.read_text(encoding="utf-8")
        try:
            PROJECTION.write_text("# ratchet comment 1\n# ratchet comment 2\n" + original, encoding="utf-8")
            result = self.run_checker()
        finally:
            PROJECTION.write_text(original, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"status": "pass"', result.stdout)
        self.assertEqual(PROJECTION.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
