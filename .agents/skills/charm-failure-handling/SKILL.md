---
name: charm-failure-handling
description: 'Audits and repairs Charmed HPC event handlers so failures recover safely and operator status describes the resulting state. Use when reviewing or modifying charm recovery, event deferral, per-device storage setup, refresh and StopCharm control flow, damaged-config repair, service exception handling, or auth and JWT key rotation.'
disable-model-invocation: true
---

# Charm failure handling

Audits charm event handlers as recovery workflows: identify partial state,
choose the event that retries the work, contain the actual exception types,
and leave the operator with an accurate outcome. Use this for existing charm
handlers and their libraries, not as a general charm-testing guide.

## Process

### 1. Map event recovery and partial state

List the event observers, handler decorators, and every external mutation in
the handler. For each failure point, record what has already changed, what
remains undone, which event can run the handler again, and what status the
operator should see.

Distinguish these recovery mechanisms:

- **Same-event retry:** call `event.defer()` for a transient failure when the
  event must be retried, then pin the failure status with `StopCharm`.
- **Later-event recovery:** make the handler idempotent when a relation,
  config, or storage event naturally invokes it again. A blocked status alone
  does not schedule another attempt.
- **Operator intervention:** use an actionable blocked message for permanent
  invalid input or an impossible state; do not defer blindly in a retry loop.

Juju fires `storage_attached` once per device. If each attachment invokes the
same setup handler, an insufficient-device blocked state can be transient:
the final device re-enters the handler and allows recovery. Validate at the
setup boundary, report required and actual counts, and rely on that re-entry
instead of adding a redundant waiting state.

### 2. Preserve branch status through refresh

Read the implementation of any `refresh(hook=...)` decorator before changing
an early-return branch. In charmed-hpc-libs, a normal return runs the status
hook afterward; that hook overwrites a direct `self.unit.status` assignment.
The decorator skips the hook only when the handler raises `StopCharm(status)`.

Use `raise StopCharm(status)` when that branch's specific status must survive.
Call `event.defer()` first when the same event must also be retried. A normal
bare return is appropriate only when the refreshed status is desired. Never
treat `logger.warning()` or `logger.info()` as an operator-visible status.
Check whether an existing blocked status is preserved deliberately rather
than relying on a status hook's incidental fallback.

### 3. Make repair guards idempotent

Exercise the recovery path mentally with an existing damaged file, then trace
every guard and parser read. A recovery call into an initializer beginning
with `if path.exists(): return` is dead code: repair requires the file to
exist, while first-run initialization uses that guard to avoid clobbering it.

Separate those contracts. Preserve no-clobber behavior for installation, and
use an explicit repair path or narrowly scoped `force` option only after
damage is detected. Rebuild parsers from clean state after rewriting so stale
sections do not survive, and include malformed-input parser errors in the
failure audit. Replaying the same event must converge without duplicating
configuration or skipping the remaining repair steps.

### 4. Audit exception hierarchies at actual call sites

Read the exception classes and the implementation behind each call. Sibling
subclasses of a common base do not catch one another, and stdlib exceptions
such as `configparser.Error` do not become a module's custom error merely
because the module documents one.

In Slurm charms, `SlurmManager.reconfigure()` translates `SystemdError` to
`SlurmOpsError`, but direct `manager.service.*()` calls bypass that wrapper.
Audit them with:

`git grep -n -E 'service\.(start|stop|enable|disable|restart|reload)\(' -- '*.py'`

Inspect every enclosing `try`/`except`, including install, relation,
disconnect, HA, and secret handlers. Translate expected library failures at
the library boundary or catch the precise expected types at the charm
boundary. Do not paper over the audit with `except Exception`. After a fix,
repeat the search and account for every remaining direct call; partial
coverage is not a completed repair.

### 5. Make key rotation safe to replay

Model disk state and daemon memory separately. A rotation handler commonly
writes the new auth/JWT key before reloading or restarting the service. If
that service operation fails, the new key is on disk while the daemon still
uses the old key.

Keep the Juju secret as the source of truth and never generate another key on
a retry. Catch the expected service exception, defer the event, and raise
`StopCharm` with an actionable blocked status. On re-entry, retrieve the intended secret content again without rotating it,
rewrite it if necessary, and always complete the required reload/restart. Never skip that operation merely because the key file exists
or already matches the secret. Validate that the running service accepted the
new key, and never log key material.

### 6. Write status for the operator outcome

Before assigning a blocked message, state the failed goal, the unit's
resulting end state, and the required operator action. Share a message across
exception types only when those outcomes and remediation match. Differentiate
messages when, for example, a package was never installed versus installed
but left running unconfigured.

An `error_message[type(e)]` mapping is only a formatting convenience. If one
`try` block contains operations with different outcomes but the same
exception type, split the block or choose a message accurate for every call.
Put detailed exception context in logs and point the operator to
`juju debug-log`. Include actionable values such as required and actual
storage-device counts rather than exposing only an exception class or generic
setup failure.

### 7. Validate recovery behavior and repeat the audit

Use the team's `charm-testing` skill for pytest invocation, `ops.testing`
lifecycle construction, and mutation testing. This skill defines the behavior
to cover; it does not duplicate those test mechanics.

Cover the observed failure modes: insufficient devices followed by the final
attachment, an early branch under `refresh`, damaged existing configuration,
a sibling exception from a direct service call, and a restart/reload failure
after a key write. Exercise both the initial failure and a repeated event to
prove recovery is reachable and idempotent. Check that the final status names
the operator outcome. Run the relevant tests, fix failures, rerun them, and
repeat the static call-site audit. Report any unexercised controller behavior
or remaining unguarded call sites explicitly.

## Constraints

- DO NOT treat a blocked status, log message, or application `active` as proof
  that an event will retry or a workload has recovered.
- DO NOT use a bare return to preserve branch-specific status under
  `refresh(hook=...)`; raise `StopCharm(status)` and defer first when retry is
  required.
- DO NOT route repair through a no-clobber initializer without proving that
  its guards permit an existing damaged file to be replaced safely.
- DO NOT assume a custom base exception catches sibling classes or stdlib
  errors, and do not assume a manager wrapper covers direct service calls.
- DO NOT let a key-rotation reload/restart failure escape the hook, and do not
  skip the operation on retry because disk state already looks current.
- DO NOT catch `Exception` broadly, defer permanent operator errors blindly,
  or log secret contents.
- DO NOT choose status messages from exception taxonomy alone; use the failed
  goal, resulting unit state, and operator action.
- DO NOT duplicate `charm-testing` command templates or claim a failure-handling
  fix is complete while the call-site audit still has unaddressed matches.

## Evaluation prompts

**Core task (should activate):**
- "Audit `slurmdbd` secret rotation so a failed restart is retried safely."
  Expected behavior: trace key writes and direct service calls, handle
  `SystemdError`, defer and raise `StopCharm`, preserve the same secret on
  retry, and delegate test mechanics to `charm-testing`.

**Edge case (should activate):**
- "Review Lustre setup while devices attach one at a time and packages are not
  installed yet." Expected behavior: account for per-device re-entry, use
  descriptive blocked statuses, and preserve early-branch status with
  `StopCharm` rather than adding a redundant waiting state.

**Near miss (select `charm-testing` instead):**
- "Run this charm's unit tests and construct an `ops.testing` secret rotation
  state." No failure-handling audit is requested; use the testing workflow
  without changing production recovery code.
