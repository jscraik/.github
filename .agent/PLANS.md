# Plans

<!-- AGENT-FIRST-PLANS:START -->
## Plan contract

Maintain explicit task dependencies. Run the maintainer checks in [AGENTS.md](../AGENTS.md).

## Shared community templates

Validate with `python3 scripts/verify-community.py` from the repository root.

```yaml
tasks:
  - id: T1
    title: Compare the Skills SDK template with PR Shepherd and inventory overrides
    depends_on: []
  - id: T2
    title: Align the shared template, forms and contributor routes
    depends_on: [T1]
  - id: T3
    title: Verify the structure, negative cases and scope of inheritance
    depends_on: [T2]
  - id: T4
    title: Review local extensions against their own validators before adoption
    depends_on: [T3]
```

<!-- AGENT-FIRST-PLANS:END -->
