---
name: create-component-terraform-module
description: 'Creates and reviews Terraform component modules that compose multiple Juju charm modules, wire juju_integration and juju_offer resources, and expose composable endpoints under CC008. Use when designing, validating, or restructuring a multi-charm component module with the Terraform Juju provider.'
argument-hint: 'Path to a Terraform component module directory, or leave blank to review the current directory.'
allowed-tools: terraform, tofu
disable-model-invocation: true
---

# Component Terraform Module Standards

Creates or reviews Terraform **component** modules: modules that compose
multiple charm modules and wire `juju_integration` and `juju_offer` resources,
while depending on externally supplied integrations such as a database backend
or cloud NFS shares. A component module "may NOT work out of the box, but may
be dependent on other modules to be fully working" (CC008).

Use `create-charm-terraform-module` for an individual charm module. This skill
covers only the component layer that composes those modules.

A component module marks itself with a `components` output in `outputs.tf`;
that marker drives CC008 classification. The module interface is intentionally
lighter than a product module: no `risk` variable and no `metadata` or `models`
outputs.

## Process

1. **Read the module directory** — Read all `.tf` files and `README.md`.
   Identify the bundled charms, the integrations wired by the module itself,
   and any externally supplied dependencies.
2. **Declare the `components` marker** — Ensure `outputs.tf` contains a
   `components` output naming the application-level components the module
   provides. Do not add the product-only interface merely because the module
   contains integration or offer resources.
3. **Mirror provider-backed input shapes** — For each input wrapping a provider
   resource block, such as a `juju_integration` application block, start by
   mirroring its attribute names, optionality, and nesting. Pass the attributes
   through without reshaping them. Treat unmodelled provider schema attributes,
   such as `offering_controller`, as a checklist for the input object.
4. **Probe before choosing validation ownership** — Inspect provider and child
   module validation, then use offline plans with the real provider where
   possible to learn what is already enforced and how errors surface. Do not
   blindly duplicate those checks. Do deliberately add module-level
   `validation` blocks when they provide clearer module-boundary errors,
   express a composed invariant, or intentionally narrow the component's
   public contract. Document that purpose and cover the rules with tests rather
   than assuming either "the provider always validates" or "the module must
   never validate."
5. **Expose only externally consumable integration endpoints** — Build the
   `provides` and `requires` outputs for consumers composing with the module.
   Omit endpoints wired internally by the module, especially when `limit: 1`
   prevents a second relation. An endpoint may remain in these outputs for
   same-model or other non-CMR composition even when it is not offerable.
6. **Restrict offers to CMR-eligible endpoints** — Maintain a separate
   `offerable_endpoints` subset for `expose_endpoints` and `juju_offer`; do not
   treat every key in `provides` or `requires` as offerable. Check the remote
   implementor's `charmcraft.yaml` and the consumer substrate. Subordinate and
   container-scoped (`scope: container`) endpoints cannot be cross-model
   relation endpoints. Excluding an endpoint from `offerable_endpoints` does
   not require removing it from the non-CMR composition outputs.
7. **Document and test the contract** — Follow the charm-module README
   structure and alphabetical-entry conventions. Run `terraform fmt` and
   `terraform validate`. Add `tofu test` plans for valid in-model and
   cross-model compositions, negative tests with `expect_failures` for each
   intentional module validation, and a test that offering every
   `offerable_endpoints` key succeeds while a documented non-offerable key is
   rejected. Fix failures and rerun the relevant checks.

## Constraints

- DO NOT reshape compliant module code to satisfy a compliance checker whose
  verdict contradicts the CC008 specification. Prove the divergence with a
  reproducible report against a clean checkout, drive the fix upstream, and pin
  the updated checker in CI. Never patch the checker pipeline locally.
- DO NOT count `juju_integration` or `juju_offer` resources as evidence that a
  module is a product. Classification is marker-based: `components`,
  `juju_model`, and `juju_application` distinguish component, product, and
  charm modules.
- DO NOT copy provider-side or child-module validation blindly. Probe first;
  add module-level validation only for a deliberate module UX or composed
  contract reason, and keep tests for both accepted and rejected inputs.
- DO NOT remove an endpoint from `provides` or `requires` solely because it is
  ineligible for CMR. Restrict `offerable_endpoints` instead when the endpoint
  remains useful for non-CMR composition.
- DO NOT expose an endpoint as offerable without checking that its remote
  implementor is a principal charm and that its scope supports CMR.
- DO NOT rely on `limit: 1` relations being extendable. An endpoint already
  wired internally with that limit cannot take a second relation.

## Design example: backend input mirroring `juju_integration`

This flat object preserves the provider application block's attributes while
intentionally adding module-level validation for a clearer backend contract:

```hcl
variable "slurmdbd_backend" {
  description = "MySQL backend for slurmdbd: an in-model application or a cross-model offer."
  type = object({
    name                = optional(string)
    endpoint            = optional(string)
    offer_url           = optional(string)
    offering_controller = optional(string)
  })
  nullable = false

  validation {
    condition     = (var.slurmdbd_backend.name != null) != (var.slurmdbd_backend.offer_url != null)
    error_message = "Set exactly one of `name` (in-model database application) or `offer_url` (cross-model offer)."
  }

  validation {
    condition     = var.slurmdbd_backend.offering_controller == null || var.slurmdbd_backend.offer_url != null
    error_message = "`offering_controller` may only be set together with `offer_url`."
  }
}
```

The validation blocks are a deliberate module-interface choice, not boilerplate
to copy into every wrapper input. Probe provider behavior first, retain checks
that improve the component's composed UX, and test them explicitly. Keep
existing `{ name, endpoint }` usage valid when reshaping an established input.
