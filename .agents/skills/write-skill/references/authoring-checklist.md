# Skill authoring checklist

Use this checklist to design evaluations before authoring and to review the
finished skill. It distills the official
[Anthropic skill authoring best practices](https://docs.anthropic.com/en/docs/agents-and-tools/agent-skills/best-practices)
and the [Agent Skills specification](https://agentskills.io/specification),
adapted to Charmed HPC's Zed conventions.

## Evaluation plan

Create at least three scenarios before writing extensive instructions:

1. **Core task:** a representative request that should activate the skill.
2. **Edge or failure case:** missing input, a failed check, or a variant that
   requires the skill's decision guidance.
3. **Near miss:** a related request that should not activate the skill, or
   should select a different existing skill.

For each scenario, record:

- The user query and any required input files.
- Whether activation is expected.
- Observable expected behavior, including files changed and checks run.
- Failure behavior and any operations the agent must not perform.

When practical, run the scenarios without the skill to establish a baseline.
Then run them in fresh agent sessions with the skill loaded, using every model
the skill is intended to support. Observe whether the agent:

- Activates the skill when expected and avoids it on near misses.
- Finds the referenced files without unexpected exploration.
- Applies the workflow and constraints correctly.
- Runs validation and handles failures as instructed.

Revise the metadata or instructions based on observed failures, then rerun the
scenarios. Do not treat structural validation as a substitute for behavioral
evaluation.

## Structural review

- `SKILL.md` starts and closes YAML frontmatter correctly.
- `name` matches the parent directory and
  `^[a-z0-9]+(-[a-z0-9]+)*$`, with 1–64 characters.
- `description` has 1–1024 characters, uses third person, and states both the
  task and triggers with concrete keywords.
- Optional frontmatter fields are supported by the target client and necessary.
- The main `SKILL.md` is under 500 lines.
- Referenced files exist and are linked directly from `SKILL.md`, one level
  deep, using forward slashes.
- Reference files longer than 100 lines have a table of contents.
- Script dependencies, error handling, and run-versus-read intent are explicit.
- `skills-ref validate <skill-dir>` passes when `skills-ref` is available.
- An hpc-team change applies cleanly to a clean checkout and passes the target
  repository's available skill checks.
- New hpc-team skills set `disable-model-invocation: true` until human promotion.

## Quality review

- The skill addresses an observed, reusable gap rather than an imagined one.
- It covers one workflow and does not duplicate an existing skill.
- Every paragraph provides context the agent does not already have.
- Instructions use consistent terminology and avoid time-sensitive details.
- The level of specificity matches the task's fragility.
- One default approach is provided instead of unnecessary alternatives.
- Examples are concrete where output style or structure matters.
- Critical operations have validation and a fix-and-recheck feedback loop.
- Evaluation results, including untested models or scenarios, are reported
  honestly.
