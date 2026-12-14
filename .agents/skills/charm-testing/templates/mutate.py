#!/usr/bin/env python3
"""Run one staged mutation and restore it, with a JUnit XML-backed verdict.

Contents:
  1. Invocation and mutation descriptors
  2. Verdict and safety contract
  3. Implementation

1. Invocation and mutation descriptors

    python3 templates/mutate.py STAGED PRISTINE MUTATION         --build-dir _build/slurmctld --expected-tests 93 [--suite-cmd ...]

STAGED must be inside BUILD_DIR. PRISTINE must be an independent, unmutated copy
outside BUILD_DIR, normally the source-tree counterpart. The two files must be
byte-identical before the run. EXPECTED_TESTS comes from a known-green XML run.

Mutation descriptors:
    delete_line:N         delete line N
    replace_line:N=TEXT   replace line N with TEXT
    replace:OLD=>NEW      replace the first occurrence of OLD with NEW

For replace descriptors, the first => is the delimiter; equals signs in OLD
and NEW are literal. The default command runs the slurm-charms coverage/pytest
invocation. A custom
--suite-cmd must contain {junitxml}; the harness replaces it with a unique path.

2. Verdict and safety contract

Exit 0 means KILLED: valid complete XML contains at least one <failure>, no
<error>, the expected test count, and pytest exited 1.
Exit 1 means SURVIVED: valid complete XML is green with the expected test count
and pytest exited 0.
Exit 2 means BROKEN: collection/test errors, absent or invalid XML, unexpected
counts or exit statuses, command failures, or mutation/restoration failures.
A nonzero process exit by itself is never KILLED.

The mutation, suite run, XML parsing, and restoration occur in one process.
Restoration is attempted in finally even when the suite or parser fails. The
staged and pristine files are checked again afterward. Python cannot restore a
file after an uncatchable operating-system kill, so do not kill the harness.

3. Implementation
"""

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


class HarnessError(Exception):
    """An error that makes a mutation verdict unsafe."""


def _apply(original: bytes, desc: str) -> bytes:
    """Return mutated bytes without touching the filesystem."""
    try:
        text = original.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HarnessError(f"staged file is not UTF-8: {exc}") from exc

    if desc.startswith("delete_line:"):
        try:
            n = int(desc.split(":", 1)[1])
        except ValueError as exc:
            raise HarnessError(f"invalid line number in {desc!r}") from exc
        lines = text.splitlines(True)
        if n < 1 or n > len(lines):
            raise HarnessError(f"line {n} out of range (1-{len(lines)})")
        mutated = "".join(lines[: n - 1] + lines[n:])

    elif desc.startswith("replace_line:"):
        rest = desc.split(":", 1)[1]
        try:
            n_str, replacement = rest.split("=", 1)
            n = int(n_str)
        except ValueError as exc:
            raise HarnessError(f"invalid replace_line descriptor: {desc!r}") from exc
        lines = text.splitlines(True)
        if n < 1 or n > len(lines):
            raise HarnessError(f"line {n} out of range (1-{len(lines)})")
        old_line = lines[n - 1]
        if old_line.endswith("\r\n"):
            ending = "\r\n"
        elif old_line.endswith(("\n", "\r")):
            ending = old_line[-1]
        else:
            ending = ""
        lines[n - 1] = (
            replacement
            if replacement.endswith(("\n", "\r"))
            else replacement + ending
        )
        mutated = "".join(lines)

    elif desc.startswith("replace:"):
        rest = desc.split(":", 1)[1]
        try:
            old, new = rest.split("=>", 1)
        except ValueError as exc:
            raise HarnessError(f"invalid replace descriptor (expected replace:OLD=>NEW): {desc!r}") from exc
        if not old or old not in text:
            raise HarnessError(f"pattern not found: {old!r}")
        mutated = text.replace(old, new, 1)

    else:
        raise HarnessError(f"unknown mutation descriptor: {desc!r}")

    result = mutated.encode("utf-8")
    if result == original:
        raise HarnessError("mutation produced no change")
    return result


def _declared_count(suite: ET.Element, name: str) -> int:
    """Read a required pytest JUnit suite counter."""
    try:
        return int(suite.attrib[name])
    except KeyError as exc:
        raise HarnessError(f"JUnit testsuite lacks {name!r}") from exc
    except ValueError as exc:
        raise HarnessError(f"JUnit testsuite has invalid {name!r}") from exc


def _parse_junit(path: Path, expected_tests: int) -> tuple[int, int, list[str]]:
    """Return (failures, errors, failing node IDs), rejecting unsafe XML."""
    if not path.is_file():
        raise HarnessError("suite did not create JUnit XML")
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise HarnessError(f"cannot parse JUnit XML: {exc}") from exc

    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites":
        suites = list(root.iter("testsuite"))
    else:
        raise HarnessError(f"unexpected JUnit root element: {root.tag!r}")
    if not suites:
        raise HarnessError("JUnit XML contains no testsuite")

    total_tests = total_failures = total_errors = 0
    failing_nodes: list[str] = []
    for suite in suites:
        cases = suite.findall("testcase")
        declared_tests = _declared_count(suite, "tests")
        declared_failures = _declared_count(suite, "failures")
        declared_errors = _declared_count(suite, "errors")
        suite_failures = 0
        suite_errors = 0

        for case in cases:
            failures = case.findall("failure")
            errors = case.findall("error")
            if failures:
                suite_failures += 1
                classname = case.attrib.get("classname", "<unknown>")
                name = case.attrib.get("name", "<unknown>")
                failing_nodes.append(f"{classname}::{name}")
            if errors:
                suite_errors += 1

        if declared_tests != len(cases):
            raise HarnessError(
                "JUnit test count is inconsistent: "
                f"declared {declared_tests}, found {len(cases)} testcases"
            )
        if declared_failures != suite_failures or declared_errors != suite_errors:
            raise HarnessError("JUnit failure/error counters do not match testcases")
        total_tests += declared_tests
        total_failures += suite_failures
        total_errors += suite_errors

    if total_tests == 0:
        raise HarnessError("JUnit XML contains zero tests")
    if total_tests != expected_tests:
        raise HarnessError(
            f"JUnit ran {total_tests} tests; expected {expected_tests} from the green baseline"
        )
    return total_failures, total_errors, failing_nodes


def _verdict(result: subprocess.CompletedProcess, xml_path: Path, expected: int) -> int:
    """Classify a completed suite, raising HarnessError for BROKEN."""
    failures, errors, failing_nodes = _parse_junit(xml_path, expected)
    if errors:
        raise HarnessError(f"JUnit XML reports {errors} collection/test error(s)")

    if failures:
        if result.returncode != 1:
            raise HarnessError(
                f"JUnit XML reports failures but pytest exited {result.returncode}, not 1"
            )
        print(f"VERDICT: KILLED ({failures} real test failure(s))")
        for node in failing_nodes:
            print(f"KILLED_BY: {node}")
        return 0

    if result.returncode != 0:
        raise HarnessError(
            f"pytest exited {result.returncode} with green XML; the run is inconclusive"
        )
    print(f"VERDICT: SURVIVED ({expected} tests, zero failures/errors)")
    return 1


def _suite_command(args: argparse.Namespace, build_dir: Path, xml_path: Path) -> list[str]:
    """Build an argv list with a fresh XML destination."""
    suite_cmd = args.suite_cmd
    if suite_cmd is None:
        suite_cmd = (
            "uv run --frozen --extra dev coverage run "
            f"--source={shlex.quote(str(build_dir / 'src'))} "
            "-m pytest --tb=no -rN -p no:warnings "
            "--junitxml={junitxml} "
            f"{shlex.quote(str(build_dir / 'tests' / 'unit'))}"
        )
    try:
        tokens = shlex.split(suite_cmd)
    except ValueError as exc:
        raise HarnessError(f"cannot parse --suite-cmd: {exc}") from exc
    if not tokens or not any("{junitxml}" in token for token in tokens):
        raise HarnessError("--suite-cmd must contain the {junitxml} placeholder")
    return [token.replace("{junitxml}", str(xml_path)) for token in tokens]


def _restore(staged: Path, pristine: Path, original: bytes) -> None:
    """Restore staged bytes and verify both sides of the pristine contract."""
    staged.write_bytes(original)
    if staged.read_bytes() != original:
        raise HarnessError(f"restore verification failed for {staged}")
    if pristine.read_bytes() != original:
        raise HarnessError(f"independent pristine file changed during the run: {pristine}")


def _run(args: argparse.Namespace) -> int:
    build_dir = args.build_dir.resolve()
    staged = args.staged.resolve()
    pristine = args.pristine.resolve()
    repo_root = build_dir.parent.parent

    if not build_dir.is_dir():
        raise HarnessError(f"build directory not found: {build_dir}")
    if not staged.is_file() or build_dir not in staged.parents:
        raise HarnessError("STAGED must be an existing file inside BUILD_DIR")
    if not pristine.is_file() or build_dir == pristine or build_dir in pristine.parents:
        raise HarnessError("PRISTINE must be an existing file outside BUILD_DIR")
    if staged.samefile(pristine):
        raise HarnessError("STAGED and PRISTINE must be independent files, not links to one inode")
    if args.expected_tests < 1:
        raise HarnessError("--expected-tests must be positive")

    original = pristine.read_bytes()
    if staged.read_bytes() != original:
        raise HarnessError("staged and independent pristine files differ before mutation")
    mutated = _apply(original, args.mutation)

    result = None
    exit_code = 2
    try:
        staged.write_bytes(mutated)
        if staged.read_bytes() != mutated:
            raise HarnessError("mutation verification failed")

        with tempfile.TemporaryDirectory(prefix="charm-mutation-") as temp_dir:
            xml_path = Path(temp_dir) / "results.xml"
            command = _suite_command(args, build_dir, xml_path)
            env = os.environ.copy()
            env["PYTHONPATH"] = os.pathsep.join(
                [str(build_dir / "src"), str(build_dir / "lib")]
            )
            env["COVERAGE_FILE"] = str(build_dir / ".coverage")
            env["UV_CACHE_DIR"] = "/tmp/uvcache"
            result = subprocess.run(
                command,
                cwd=repo_root,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if staged.read_bytes() != mutated:
                raise HarnessError("staged file changed during the suite; mutation was not stable")
            exit_code = _verdict(result, xml_path, args.expected_tests)
    except Exception as exc:
        print(f"HARNESS BROKEN: {exc}", file=sys.stderr)
        exit_code = 2
    finally:
        try:
            _restore(staged, pristine, original)
        except Exception as exc:
            print(f"HARNESS BROKEN: restoration failed: {exc}", file=sys.stderr)
            exit_code = 2

    if exit_code == 2 and result is not None:
        if result.stdout:
            print("--- suite stdout ---", file=sys.stderr)
            print(result.stdout, file=sys.stderr)
        if result.stderr:
            print("--- suite stderr ---", file=sys.stderr)
            print(result.stderr, file=sys.stderr)
    return exit_code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("staged", type=Path, help="file to mutate inside the build tree")
    parser.add_argument("pristine", type=Path, help="independent unmutated source copy")
    parser.add_argument("mutation", help="mutation descriptor")
    parser.add_argument("--build-dir", type=Path, required=True, help="for example _build/slurmctld")
    parser.add_argument("--expected-tests", type=int, required=True, help="known-green XML test count")
    parser.add_argument("--suite-cmd", help="custom command containing {junitxml}")
    args = parser.parse_args()
    try:
        return _run(args)
    except Exception as exc:
        print(f"HARNESS BROKEN: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("HARNESS BROKEN: interrupted", file=sys.stderr)
        sys.exit(2)
