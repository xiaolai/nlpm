import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class FeedbackValidation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("auditor/scripts", "auditor/feedback", "skills/nlpm"):
            shutil.copytree(ROOT / name, self.root / name)
        shutil.copy2(ROOT / "auditor/findings.jsonl",
                     self.root / "auditor/findings.jsonl")
        self.log = self.root / "auditor/feedback/log.json"
        self.data = json.loads(self.log.read_text())

    def check(self, valid, diagnostic=""):
        for optimize in ("0", "1"):
            env = dict(os.environ, PYTHONOPTIMIZE=optimize)
            r = subprocess.run(
                ["bash", "auditor/scripts/validate-feedback.sh"],
                cwd=self.root, env=env,
                capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0 if valid else 1,
                             r.stdout + r.stderr)
            self.assertIn(diagnostic, r.stdout + r.stderr)

    def save(self):
        self.log.write_text(json.dumps(self.data))

    def test_real_feedback(self):
        self.check(True)

    def test_unknown_rule(self):
        self.data["rule_stats"]["R99"] = {"total_hits": 1}
        self.save()
        self.check(False, "invalid rule: R99")

    def test_malformed_json(self):
        self.log.write_text("not json")
        self.check(False, "ERROR:")

    def test_negative_count(self):
        self.data["rule_stats"]["R01"]["total_hits"] = -1
        self.save()
        self.check(False, "invalid count")

    def test_invalid_count_types(self):
        for value in (True, 1.5, "1", None):
            with self.subTest(value=value):
                self.data["rule_stats"]["R01"]["total_hits"] = value
                self.save()
                self.check(False, "invalid count")

    def test_inconsistent_pr_counts(self):
        self.data["metadata"]["total_prs_submitted"] = 3
        self.data["metadata"]["total_prs_merged"] = 5
        self.save()
        self.check(False, "inconsistent PR counts")

    def test_missing_metadata(self):
        del self.data["metadata"]
        self.save()
        self.check(False, "ERROR:")

    def test_invalid_events(self):
        self.data["events"] = {}
        self.save()
        self.check(False, "invalid events")

    def test_unknown_numeric_rule_with_history(self):
        with (self.root / "auditor/findings.jsonl").open("a") as f:
            f.write(chr(10) + json.dumps({"rule_id": "R99"}) + chr(10))
        self.data["rule_stats"]["R99"] = {"total_hits": 1}
        self.save()
        self.check(False, "invalid rule: R99")

    def test_duplicate_json_key(self):
        self.log.write_text('{"events": [],' + self.log.read_text()[1:])
        self.check(False, "duplicate JSON key")

    def test_nonstandard_json_constant(self):
        self.data["rule_stats"]["R01"]["verify_rate"] = float("nan")
        self.save()
        self.check(False, "invalid JSON constant")

    def test_missing_rule_catalog(self):
        (self.root / "skills/nlpm/rules/SKILL.md").unlink()
        self.check(False, "empty rule catalog")

if __name__ == "__main__":
    unittest.main()
