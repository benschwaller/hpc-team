# CI and tofu-test gotchas for charm/component Terraform modules

Supporting notes for `create-charm-terraform-module`. Sources are field
observations from the `charmed-hpc-terraform` CC008 migration
(2026-W49 synthesis).

## terraform-docs must never see the lockfile

`terraform-docs` reads `.terraform.lock.hcl` when present (`--lockfile`
defaults to true) and renders the **lock-resolved** provider versions in the
Providers table instead of the declared constraints. A contributor who ran
`tofu init` inside a module directory has a lock file; CI on a fresh checkout
does not — so regenerated READMEs drift per contributor machine.

Always pass `--lockfile=false` to every terraform-docs invocation (generation
and drift check), and enforce freshness with `--output-check`, which exits
non-zero with "README.md is out of date" without mutating the file. Do not
hand-roll generate/backup/diff/restore logic.

```bash
terraform-docs markdown table --lockfile=false --output-check .
```

## mock_provider placeholders satisfy types, not semantic validators

In `tofu test` suites, `mock_provider` placeholders are type-correct but
semantically meaningless. When a module composes child modules or feeds
mocked values into provider-side parsers (CIDR validation, ARM resource-ID
parsing, indexing computed lists), the plan fails inside the child module or
the provider — and the error message does not point at the mock.

Budget for `override_data` / `override_resource` blocks (labelless, with
`target = ...`) supplying realistic values for exactly the attributes parsed
or validated downstream: valid CIDRs, well-formed ARM IDs, populated computed
lists. Two override constraints:

- only **computed** fields may be overridden — overriding a config-set field
  errors with "Non-computed field is not allowed to be overridden";
- nested **blocks** must be overridden with an object, not a tuple ("Blocks
  can be overridden only by objects").

## CC008 module classification is marker-based

As of the marker-based classification fix in `operator-workflows`
(`terraform_spec.py` / `terraform_check.py`), an `outputs.tf` containing
`components` marks the module a component, `juju_model` marks a product,
`juju_application` marks a charm — resource presence (including
`juju_integration` / `juju_offer`) does not influence classification. A
module that wires integrations between bundled charms while depending on
externally supplied inputs (for example a MySQL backend) is a component, not
a product.
