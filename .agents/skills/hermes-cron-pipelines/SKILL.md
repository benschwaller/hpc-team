---
name: hermes-cron-pipelines
description: 'Designs and reviews reliable unattended Hermes cron pipelines with versioned prompts, deterministic scripts, fresh input snapshots, mutation assertions, completion gates, and heartbeat serialization. Intended for creating or debugging scheduled agent workflows and orchestrator/apply pipelines.'
disable-model-invocation: true
---

# Hermes cron pipelines

Builds unattended agent pipelines that prove their inputs, mutations, and
completion instead of trusting a successful run report. Use a deterministic
preparation and finalization layer around the agent, with an explicit gate
before any downstream apply or publication step.

## Process

### 1. Define the run contract

Identify the input corpus, expected output paths, allowed writes, cycle or
watermark state, and downstream side effects. Split the workflow into a
pre-script that gathers inputs, an agent that reasons over the resulting bundle,
and a finalizer that validates and commits or otherwise records the result.
Define what a legitimate no-input run looks like, and require an explicit report
for it rather than accepting silent inactivity.

### 2. Keep prompts thin and recreate drift

Store canonical prompt text in a versioned setup script. Keep the installed
prompt limited to the job identity, a `read_file` pointer to the versioned skill,
and hard constraints; iterate on the skill file rather than growing the cron
prompt. `hermes cron create` snapshots both the prompt and model, so editing a
skill does not update the job's own prompt or model snapshot.

Have setup compare the installed prompt, schedule, and pre-script with the
canonical definition. On drift, remove and recreate the job instead of assuming
an in-place edit exists; recreation also refreshes a stale model snapshot. Use
`hermes cron list` to find IDs and `hermes cron run <job-id>` for a controlled
run. Keep new jobs paused until their artifacts have been reviewed.

```bash
hermes cron list
hermes cron run <job-id>
hermes cron remove <job-id>
hermes cron create <expr> <prompt> --name <job>
```

Hermes skills are plain Markdown read and written with file tools. Do not put a
`skill_manage` call in a prompt or skill: a nonexistent tool can produce a
successful-looking analysis while changing nothing.

### 3. Make dependencies and failures visible

Use only the Python standard library for unattended pre- and post-scripts when
possible. If a third-party import is unavoidable, check it at startup and exit
non-zero with a message naming both the missing package and `sys.executable`;
the `python3` on a workstation may resolve to a miniconda interpreter rather
than `/usr/bin/python3`. Run `python3 -m py_compile` on the scripts as a syntax
check, and propagate every failed preparation or finalization step. Never let a
failed early step turn into a successful agent run with partial inputs.

### 4. Fast-forward and stamp the inputs

Before building an input bundle, fast-forward a clean checkout with
`git pull --ff-only`. If the tree is dirty, leave it untouched and report or
block the run; do not hide the problem with a rebase, autostash, or reset. Build
the bundle only after the sync decision, and record the source revision and
commit time in the bundle and run manifest:

```bash
git rev-parse HEAD
git reflog --date=iso
```

The agent should reason over the gathered bundle rather than silently
re-deriving its fields from a different checkout. If the agent under-processes,
inspect the bundle's counts and HEAD and use the reflog to distinguish stale
inputs from a reasoning failure before changing the model or prompt.

### 5. Assert the intended mutations

Snapshot the expected paths before the agent runs. Afterward, inspect
`git status --porcelain`, the relevant diffs (including untracked files), and
`git log --stat -- <paths>` after a commit. Assert that every required output
actually changed, that its contents are plausible, and that no forbidden path
changed. A run that consumed input but produced no required artifact must fail
loudly and leave an alarm or failure marker; an exit status or a fresh
recommendation is not evidence of a mutation.

Put these assertions in the deterministic finalizer wherever possible, with an
explicit write allowlist and a failure path that prevents downstream apply.
Verify the actual file operation rather than assuming a requested tool call was
executed.

### 6. Gate completion with corroborating artifacts

For a cycle-based orchestrator/apply pair, require all of the following before
the apply job can act:

- state has a valid `Current Cycle`, `Last Applied`, and `Updated` value;
- a run manifest exists for exactly `Current Cycle`;
- the manifest's `generated` timestamp exactly equals the finalizer-stamped
  `Updated` value;
- `Updated` is newer than the last application and `Current Cycle` exceeds the
  last applied cycle.

A missing or mismatched artifact is a non-zero gate result and must cause an
immediate exit without external writes. Preserve `Last Applied` when producing
new state and advance it only after a successful apply. Do not use wall-clock
freshness as the default completion test; an age limit may be an optional manual
tightening, never a schedule assumption or a substitute for corroboration.

### 7. Serialize catch-up runs with a heartbeat

Have the pre-script atomically write a heartbeat before the agent starts. The
finalizer must clear it in a `finally` path on success, failure, and an
already-finalized run. A downstream gate waits for a fresh heartbeat with a
bounded expiry so simultaneous catch-up fires cannot apply half-written state.
Treat an expired heartbeat as evidence of a crashed run, not as completion; the
artifact checks in step 6 still decide whether anything may apply. Never bypass
the wait merely to force a scheduled run through.

### 8. Exercise the failure paths

Run syntax checks and the repository's tests, then rehearse no-input, late,
simultaneous, missing-manifest, stale-heartbeat, missing-dependency, and
no-op-tool cases. Confirm that each failure is visible in the run report and
that no downstream mutation occurs. Start paused, inspect the bundle, manifest,
state, and changed paths, and only then resume the job. Report any scenario or
model that was not actually tested.

## Constraints

- DO NOT trust a successful agent response or exit status as proof that files
  changed; assert the intended paths and their contents after every run.
- DO NOT reference nonexistent tools such as `skill_manage`; use the actual file
  tools and verify their effects.
- DO NOT assume editing a skill updates a cron prompt or model snapshot; detect
  drift and remove plus recreate the job.
- DO NOT hide a missing dependency, failed pre-script, dirty checkout, or stale
  input bundle behind a successful-looking run.
- DO NOT build an agent bundle before a clean fast-forward, and never discard
  uncommitted work to make the checkout look current.
- DO NOT gate an idempotent downstream job on wall-clock age alone or apply
  output without exact cycle and timestamp corroboration.
- DO NOT run an apply step while a fresh heartbeat is in flight, and never treat
  a stale heartbeat as proof of completion.
- DO NOT publish, push, or otherwise mutate an external repository when a gate,
  validation, or mutation assertion has failed.
