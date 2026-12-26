# Galaxy Framework Documentation

How the framework works, written the way the Frappe and Django docs are: concepts first, then guides, then reference.
**This is a living document.** Every page carries a status so nobody mistakes a design for working code:

| Status | Meaning |
|---|---|
| `Designed` | Decided on paper (see `decisions/register.md`), not built yet |
| `In V1` | Exists in `core/` today |
| `Prototype` | Exists in `services/platform-engine` only |
| `Built` | Implemented, tested, merged into the kernel |

Rule: when code lands, the page status changes in the same change. A page that describes behavior the code does not have is a bug.

## Contents
- [Introduction](introduction.md)
- [Direction, scope and resources](vision/direction-scope-and-resources.md)
- [Owner project inventory](vision/owner-project-inventory.md)
- Concepts: [Sites and apps](concepts/sites-and-apps.md) · [Tenancy and site provisioning](concepts/tenancy-and-provisioning.md) · [Storage adapters](concepts/storage-adapters.md) · [Audit](concepts/audit.md) · [Identity and login](concepts/identity.md) · [App install contract](concepts/app-install-contract.md)
- Guides: [How a new site is created](guides/new-site-flow.md)
- [Decision register](decisions/register.md)
- [Glossary](glossary.md)

Design source (Urdu): the Claude Doc "Galaxy Framework - requirements table and decision register".
