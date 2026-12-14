---
name: write-skill
description: 'Creates, revises, and reviews Zed agent SKILL.md files and supporting resources for project-local and shared Charmed HPC workflows. Intended for writing skills, improving discovery metadata or instructions, adding resources, and validating structure and behavior.'
argument-hint: 'Optional: the skill topic or target repository.'
disable-model-invocation: true
---

# Write a skill

Create a focused, discoverable skill that a fresh agent can execute without the
originating conversation. Start with observed failures and evaluations, then
write the minimum instructions that close those gaps.

## Process

### 1. Establish the need and evaluations

Identify a reusable pattern from real work, not an imagined requirement. Note
what an agent did wrong or what context it repeatedly needed without the skill.

Before writing extensive instructions, draft at least three representative
scenarios: a normal task, an edge or failure case, and a nearby request that
should not select the skill. Record observable expected behavior using
[references/authoring-checklist.md](references/authoring-checklist.md). When
practical, run the scenarios without the skill to establish a baseline.

### 2. Choose the destination and check overlap

- Put a workflow specific to a target repository in that repository's
  `.agents/skills/<skill-name>/SKILL.md`.
- Put a reusable Charmed HPC team workflow in hpc-team's
  `.agents/skills/<skill-name>/`, with its supporting resources beside the
  `SKILL.md`.
- Inspect existing skills in the target collection before creating a new one.
  Default to patching an existing skill; create a new one only for a genuinely
  disjoint topic.
- When a change is prepared as a patch from another repository, build it in a
  disposable checkout against the recorded hpc-team commit; never mutate a
  cached checkout or publish as a side effect of drafting.

### 3. Design discovery metadata

Choose a directory name of 1–64 lowercase letters, numbers, and single hyphens,
matching `^[a-z0-9]+(-[a-z0-9]+)*$`. Use the same value for frontmatter `name`.
Use a consistent naming pattern across the skill collection; gerunds such as
`writing-documentation` are clear, but action-oriented names are acceptable.

Write `description` in third person, in 1–1024 characters. State both what the
skill does and when to use it, with concrete keywords the agent can match. Keep
it distinct from existing descriptions. Do not use vague text such as "helps
with development" or first/second-person text such as "I can help you".

Add `argument-hint` only when the skill accepts arguments. For a new hpc-team
skill, set `disable-model-invocation: true` until a human promotes the skill.
Do not hide a project-local skill that the user wants agents to discover.

### 4. Write the minimum complete instructions

Copy [assets/SKILL.md](assets/SKILL.md) and replace every placeholder. Assume a
competent agent: include only non-obvious project context, commands, paths,
gotchas, and decision points. Keep one workflow per skill and keep the main
`SKILL.md` under 500 lines.

Match specificity to fragility:

- Use heuristics when many approaches are valid.
- Use a parameterized template when a preferred pattern has variants.
- Use exact commands and guardrails when a sequence is fragile or destructive.

Provide one default approach rather than a menu of equivalent options. Write
ordered, imperative steps with a validation and failure path. Use consistent
terminology, forward slashes in paths, and no time-sensitive instructions.

### 5. Use progressive disclosure

Move detailed references, templates, and scripts out of the main instructions
when they are not always needed. Link every required resource directly from
`SKILL.md`, one level deep; avoid chains of references. Use descriptive filenames
and add a table of contents to reference files longer than 100 lines.

Document script dependencies and error handling. Say explicitly whether to run a
script or read it as reference. Prefer deterministic scripts for operations that
must be repeated exactly.

### 6. Validate, observe, and iterate

Run the structural and quality review in
[references/authoring-checklist.md](references/authoring-checklist.md). When
`skills-ref` is available, validate standalone skill directories with:

```bash
skills-ref validate <skill-dir>
```

For an hpc-team change, apply it to a clean checkout and run the target
repository's available skill checks. Validate every touched `SKILL.md`, including
its frontmatter and linked resources; do not treat a successful patch application
as behavioral evaluation.

For a project-local skill, start a new agent thread and confirm Zed discovers
it. Run the evaluation scenarios with fresh agents using each model the skill is
intended to support. Observe activation, reference navigation, and task behavior;
compare against the baseline where available. Fix failures and repeat the checks
until they pass. Report any evaluations or models not actually tested.

## Constraints

- DO NOT create a broad "helpful agent" skill or combine unrelated workflows.
- DO NOT duplicate an existing skill when a focused patch would fix it.
- DO NOT add explanations the agent already knows or resources it never needs.
- DO NOT claim discovery, validation, or evaluation succeeded without running it.
- DO NOT include secrets, transient session details, or unverified commands.
- DO NOT push skill changes to external repositories from this repo.
