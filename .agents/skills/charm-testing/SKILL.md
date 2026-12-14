---
name: charm-testing
description: 'Provides a unit-testing workflow for Charmed HPC charms in sandboxed agent terminals, including pytest and ops.testing guidance, conftest.py import rules, JUnit XML collection, and safe mutation testing. Intended for writing, running, reviewing, or mutation-verifying charm unit tests.'
disable-model-invocation: true
---

# Charm testing

Unit testing Charmed HPC charms, especially `slurm-charms`, from a sandboxed,
network-blocked agent terminal. This skill covers planning, running,
mutation-verifying, and diagnosing unit tests.

## Process

### 1. Run unit tests without `just unit`

`just unit` and `repository.py unit` both call `charmcraft fetch-libs`, which
needs network access and a snap refresh. Neither works in the observed agent
sandbox.

Sync changed files into the pre-staged `_build/<charm>/` tree and invoke pytest
directly. Read `unit_test_cli` in `repository.py` to confirm the current command
rather than assuming it is unchanged:

```bash
cp charms/slurmctld/src/<file>.py _build/slurmctld/src/
cp charms/slurmctld/tests/unit/<file>.py _build/slurmctld/tests/unit/

# The staged source must match the source tree; only __pycache__ may differ.
diff -r charms/slurmctld/src _build/slurmctld/src

PYTHONPATH=_build/slurmctld/src:_build/slurmctld/lib COVERAGE_FILE=_build/slurmctld/.coverage UV_CACHE_DIR=/tmp/uvcache uv run --frozen --extra dev coverage run --source _build/slurmctld/src   -m pytest --tb=short -p no:warnings _build/slurmctld/tests/unit
```

`UV_CACHE_DIR=/tmp/uvcache` redirects uv's cache to a writable path.
`-p no:warnings` avoids one observed pytest/pyfakefs crash in the warnings
summary, but does not prevent the failure-summary crash described next.

**Sources:** `2026-09-16-2306-ben-just-unit-needs-network-run-pytest-against-build`

### 2. Collect failing-run results through JUnit XML

In the observed pytest 9.1.1 + pyfakefs environment, a failing run can crash
while rendering `FAILED` lines (`bestrelpath` raising `ValueError` on identical
path strings). Progress dots may be the only terminal output. Disable the
warnings, traceback, and short-summary rendering paths and collect XML instead:

```bash
pytest --tb=no -rN -p no:warnings --junitxml=/tmp/results.xml ...
```

Parse `<testcase>` elements and distinguish `<failure>` children from `<error>`
children. A terminal-rendering crash can leave complete, useful XML, so neither
the terminal traceback nor a nonzero exit alone identifies collection failure.

First run a known-green suite and record its XML test count. Confirm that the
same invocation reports every expected test; an empty or partial XML document is
not a green result. Keep that count for mutation campaigns in step 8.

**Sources:** `2026-09-18-1945-ben-pytest-crashes-rendering-failures-collect-via-junitxml`

### 3. Review an agent's test plan adversarially

Review the justifications, not merely the tests. Require the agent to read the
integration suite before planning, then ask:

- Which of these does the integration suite already cover?
- Which of these could only fail if someone deleted the line?

Expect a substantial part of a first-draft plan to disappear under those
questions. Reject any justification that restates the implementation. Require
each proposed test to name a production failure and explain why integration does
not already cover it.

**Sources:** `2026-09-16-2310-ben-agent-coverage-plans-need-adversarial-review`

### 4. Prioritize tests by source comments, not coverage percentage

Grep the source for the authors' own warnings:

```text
corrupt, unrecoverable, "must only", "will result in"
```

Also look for quoted error strings in docstrings and comments explaining why a
guard exists. These mark places where the team already paid for the lesson.
Test those guards before modules that merely have worse coverage numbers.

Check whether the destructive scenario is testable at integration. Cluster-name
clobbering and reboot config loss are not safe integration experiments: a
failing integration test for those is itself the disaster, so pin them with unit
tests.

**Sources:** `2026-09-16-2311-ben-source-comments-flag-irreversible-failures`

### 5. Keep test helpers out of `conftest.py` imports

Never use `import conftest` or `from conftest import ...`. pytest loads conftest
files specially by path; the bare module name is ambiguous in repositories with
multiple test roots and can bind the wrong file or load a second module object.

Reserve `conftest.py` for fixtures and boundary patches. Define a helper that
needs the charm harness `manager` in the test module beside its other builders:
the manager exists only inside the `with mock_charm(...)` block, so the helper
cannot be exposed as an ordinary fixture.

**Sources:** `2026-10-12-2200-ben-conftest-imports-flagged-in-review`

### 6. Check recovery paths for dead-code shapes

A recovery path that calls an idempotent initialiser is usually dead code. When
a helper handles both first-run setup and error recovery, check whether its
`if exists(): return` guard makes recovery unreachable. Two consecutive log
lines that disagree, such as "reinitializing" followed by "skipping
initialization", are a warning sign.

Verify that recovery paths raise the module's custom error type. A stdlib
exception escaping through `except <CustomError>` reaches the operator as an
uncaught charm exception instead of a `BlockedStatus`.

**Sources:** `2026-09-16-2312-ben-mail-damaged-config-recovery-was-dead-code`

### 7. Build `ops.testing` states by running the lifecycle

`ops.testing` is a Juju simulator with invariants, not a state-injection tool.
When it rejects a scenario, build the state by firing the real event sequence.

- `secret-remove` requires a superseded revision: rotate first, advance the
  tracked revision, then remove the old one.
- `secret-changed` cannot be fired for an owned secret; call
  `get_secret(label=...).get_content(refresh=True)` directly.
- A departing local unit is inexpressible. Call the handler directly with a stub
  event and document why only after confirming the limitation.
- Peer `relation_changed` requires `remote_unit=N`; set `planned_units`
  explicitly when counting observed peers.
- Conditions passed to `@block_unless` or `@wait_unless` bind at decoration
  time: satisfy them with real state. Conditions called in the handler body are
  patchable.

**Sources:** `2026-09-16-2313-ben-ops-testing-enforces-juju-invariants`

### 8. Run mutation campaigns atomically

Never apply a mutation in one tool invocation and run the suite in another. The
staged file can silently revert, producing a false `SURVIVED` verdict that
condemns good tests. Mutate only the staged `_build` copy, never the source tree.

Use [templates/mutate.py](templates/mutate.py) as an executable template. It
uses only the Python standard library. Supply the source-tree counterpart as an
independent pristine file and the test count recorded from the known-green run:

```bash
python3 .agents/skills/charm-testing/templates/mutate.py   _build/slurmctld/src/mail.py   charms/slurmctld/src/mail.py   'replace:config_changed = False=>config_changed = True'   --build-dir _build/slurmctld   --expected-tests 93
```

Use `replace:OLD=>NEW` for textual replacements. The first `=>` is the
delimiter, so equals signs are valid in both OLD and NEW. The example above
mutates the `config_changed = False` initialization at `mail.py:122` in
`canonical/slurm-charms@3ad6bbd`.

After changing the harness, run [templates/test_mutate.py](templates/test_mutate.py)
with `python3 .agents/skills/charm-testing/templates/test_mutate.py`. The
standard-library suite covers descriptor parsing and the exact CLI example with
a fake JUnit suite.

The harness verifies that both files are byte-identical before applying the
mutation and that the mutation remains applied after the suite. It restores the
staged file in `finally`, then verifies the restoration and confirms that the
independent pristine file did not change. A failed check invalidates the verdict.

The default suite command mirrors step 1 and adds a unique JUnit XML path. A
custom `--suite-cmd` must contain the `{junitxml}` placeholder, for example:

```bash
--suite-cmd 'pytest --tb=no -rN -p no:warnings --junitxml={junitxml} _build/slurmctld/tests/unit'
```

Interpret the process exit and printed verdict together:

| Verdict | Harness exit | Required evidence |
|---|---:|---|
| `KILLED` | 0 | Complete XML with the expected test count, at least one real `<failure>`, no `<error>`, and pytest exit 1 |
| `SURVIVED` | 1 | Complete XML with the expected test count, no failures or errors, and pytest exit 0 |
| `BROKEN` | 2 | Collection or test error, missing/malformed/empty/unexpected-count XML, an inconsistent exit, or any command, mutation, pristine-check, or restoration failure |

Never infer `KILLED` from a nonzero process exit alone. In particular, pytest
collection errors and command failures are `BROKEN`. A nonzero exit with green
XML is also `BROKEN`: the known pyfakefs renderer crash can explain it, but the
safe response is to fix or rerun the environment rather than risk a false
`SURVIVED`. Discard every verdict from a non-atomic run.

**Sources:** `2026-09-18-1944-ben-mutation-campaigns-need-atomic-harness`,
`2026-09-18-1945-ben-pytest-crashes-rendering-failures-collect-via-junitxml`

### 9. Analyze surviving mutations before condemning tests

Before declaring a test decorative on a surviving mutation, check whether the
mutated branch is reachable. Decorator gates (`wait_unless` and `block_unless`),
callers, and upstream conditions can shadow an inner guard so completely that no
test can or should reach it.

In that case the source branch is redundant defense-in-depth, not evidence of a
decorative test. Report the survivor as such and leave the test alone. Deleting
or rewriting the test to reach unreachable code would test a state Juju cannot
produce.

**Sources:** `2026-09-18-1946-ben-surviving-mutation-can-be-unreachable-guard`

## Constraints

- DO NOT run `just unit` or `repository.py unit` in a network-blocked terminal;
  they can hang on `charmcraft fetch-libs` or snap refresh.
- DO NOT run tests against a stale staged tree; sync changed files and diff the
  source and staged directories first.
- DO NOT rely on pytest terminal output for expected failures under pyfakefs;
  collect `--junitxml` with `--tb=no -rN -p no:warnings` and parse the XML.
- DO NOT accept a first-draft test plan without adversarial review and a check
  of the integration suite.
- DO NOT prioritize test work by coverage percentage alone; look for author
  warnings and irreversible failure modes first.
- DO NOT import from `conftest.py`; keep manager-scoped helpers in the test
  module and reserve conftest files for fixtures and boundary patches.
- DO NOT write a recovery path that calls an idempotent initialiser without
  verifying that its guard does not make recovery unreachable.
- DO NOT fabricate end states in `ops.testing`; fire the real event sequence.
- DO NOT mutate source files or split apply/run/restore across tool invocations.
- DO NOT issue a mutation verdict without an independent pristine comparison,
  the expected test count, valid JUnit XML, and verified restoration.
- DO NOT call every nonzero pytest exit `KILLED`, or call a run `SURVIVED` when
  its XML or process status is inconclusive.
- DO NOT delete a test whose mutation survived without checking whether the
  mutated branch is reachable.
