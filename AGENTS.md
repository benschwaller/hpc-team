# AGENTS.md

Guidance for AI agents working in this repository.

## Repository

- `terraform/` — OpenTofu plans for Charmed HPC infrastructure. Check with
  `just validate` (the justfile lists all recipes).
- `scripts/gen-contrib` — generates per-repository CONTRIBUTING.md files.
- `scripts/bulk-ops/` — the bulk repository operations tool. Load the
  `run-bulk-ops` skill to run a campaign with it, or the
  `develop-bulk-ops` skill to change the tool itself.
- `.agents/skills/` — the team's agentic skills, usable from any project;
  see the README there for the full catalog.

## Conventions

- Every new source file gets the Apache-2.0 license header
  ("Copyright <year> Canonical Ltd.").
- Follow the conventional commit subjects configured in `.commitlintrc.yaml`.

<!-- BEGIN hpc-braindump:docs-authoring-conventions -->
## Documentation authoring

- Use "go to" rather than "see" before links and cross-references.
- Use "for each" instead of standalone "per"; keep compounds such as
  "per-command" and "per-domain".
- Match admonition severity to risk: `note` for neutral context, `warning` for
  unsupported workflows or possible silent loss.
- When no charm config option exists, present manual edits as temporary
  stopgaps in `warning`. Explain current read-modify-write behavior without
  promising persistence; replace it with config instructions when available.
<!-- END hpc-braindump:docs-authoring-conventions -->
