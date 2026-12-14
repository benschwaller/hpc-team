#!/usr/bin/env python3
"""Repeatable standard-library regression tests for mutate.py.

Run from the hpc-team repository root:
    python3 .agents/skills/charm-testing/templates/test_mutate.py

Contents:
  1. Parser regression tests
  2. Documented current-code example tests
  3. Exact CLI-shape regression with a fake JUnit suite
"""

import importlib.util
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MUTATE_PATH = Path(__file__).with_name("mutate.py")
SPEC = importlib.util.spec_from_file_location("charm_mutation_harness", MUTATE_PATH)
assert SPEC is not None and SPEC.loader is not None
mutate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mutate)

DOCUMENTED_MUTATION = "replace:config_changed = False=>config_changed = True"

# canonical/slurm-charms@3ad6bbd, charms/slurmctld/src/mail.py:121-130.
CURRENT_MAIL_SNIPPET = """    # Determine configuration changes
    config_changed = False
    for config_key, new_value in config_options.items():
        if new_value is None:
            continue

        # Fall back to the value `None` if the key does not exist
        if config.get(section, config_key, fallback=None) != new_value:
            config.set(section, config_key, new_value)
            config_changed = True
"""

EXPECTED_MAIL_SNIPPET = """    # Determine configuration changes
    config_changed = True
    for config_key, new_value in config_options.items():
        if new_value is None:
            continue

        # Fall back to the value `None` if the key does not exist
        if config.get(section, config_key, fallback=None) != new_value:
            config.set(section, config_key, new_value)
            config_changed = True
"""

FAKE_SUITE = r'''import argparse
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--junitxml", required=True)
parser.add_argument("--staged", type=Path, required=True)
parser.add_argument("--pristine", type=Path, required=True)
args = parser.parse_args()

pristine = args.pristine.read_text(encoding="utf-8")
expected = pristine.replace("config_changed = False", "config_changed = True", 1)
if args.staged.read_text(encoding="utf-8") != expected:
    print("documented mutation was not applied exactly", file=sys.stderr)
    sys.exit(9)

Path(args.junitxml).write_text(
    '<testsuite name="fake" tests="1" failures="1" errors="0">'
    '<testcase classname="fake" name="test_mutation">'
    '<failure message="expected mutation failure">failure</failure>'
    '</testcase></testsuite>',
    encoding="utf-8",
)
sys.exit(1)
'''


class ParserRegressionTests(unittest.TestCase):
    """Parser and documentation regressions."""

    def test_equals_signs_are_literal_in_old_and_new(self):
        original = b"mode = 'left=right'\nvalue = 'x=y'\n"
        descriptor = "replace:mode = 'left=right'=>mode = 'new=value'"
        expected = b"mode = 'new=value'\nvalue = 'x=y'\n"
        self.assertEqual(mutate._apply(original, descriptor), expected)

    def test_old_equals_delimiter_is_rejected(self):
        with self.assertRaises(mutate.HarnessError):
            mutate._apply(b"force=True\n", "replace:force=True=force=False")

    def test_documented_mutation_matches_current_mail_snippet(self):
        mutated = mutate._apply(CURRENT_MAIL_SNIPPET.encode(), DOCUMENTED_MUTATION)
        self.assertEqual(mutated, EXPECTED_MAIL_SNIPPET.encode())
        self.assertNotIn(b"config_changed = False", mutated)

    def test_skill_contains_exact_documented_mutation(self):
        skill = MUTATE_PATH.parent.parent / "SKILL.md"
        text = skill.read_text(encoding="utf-8")
        self.assertIn(DOCUMENTED_MUTATION, text)
        self.assertNotIn("replace:force=True=force=False", text)


class CliRegressionTests(unittest.TestCase):
    """Exercise the documented positional and flag shape end to end."""

    def test_documented_cli_shape_with_fake_suite(self):
        with tempfile.TemporaryDirectory(prefix="mutate-cli-regression-") as temp:
            root = Path(temp)
            build_dir = root / "_build" / "slurmctld"
            staged = build_dir / "src" / "mail.py"
            pristine = root / "charms" / "slurmctld" / "src" / "mail.py"
            staged.parent.mkdir(parents=True)
            pristine.parent.mkdir(parents=True)
            (build_dir / "tests" / "unit").mkdir(parents=True)
            staged.write_text(CURRENT_MAIL_SNIPPET, encoding="utf-8")
            pristine.write_text(CURRENT_MAIL_SNIPPET, encoding="utf-8")
            fake_suite = root / "fake_suite.py"
            fake_suite.write_text(FAKE_SUITE, encoding="utf-8")

            suite_cmd = " ".join(
                [
                    shlex.quote(sys.executable),
                    shlex.quote(str(fake_suite)),
                    "--junitxml={junitxml}",
                    "--staged",
                    shlex.quote(str(staged)),
                    "--pristine",
                    shlex.quote(str(pristine)),
                ]
            )
            result = subprocess.run(
                [
                    sys.executable,
                    str(MUTATE_PATH),
                    str(staged),
                    str(pristine),
                    DOCUMENTED_MUTATION,
                    "--build-dir",
                    str(build_dir),
                    "--expected-tests",
                    "1",
                    "--suite-cmd",
                    suite_cmd,
                ],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("VERDICT: KILLED", result.stdout)
            self.assertEqual(staged.read_text(encoding="utf-8"), CURRENT_MAIL_SNIPPET)
            self.assertEqual(pristine.read_text(encoding="utf-8"), CURRENT_MAIL_SNIPPET)


if __name__ == "__main__":
    unittest.main()
