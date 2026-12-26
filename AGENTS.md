# Working rules
Study -> Understand -> Compare -> Propose -> Wait for approval -> Implement only the approved scope.
- Build in `core/`; `archive/` and `references/` are reference only.
- Respect the kernel invariants listed in PROJECT-MAP.md.
- Never copy code from reference repos (clean-room pattern cards).
- Developer Mode and Server Scripts stay OFF by default.

## Servers and deployment (rules for every agent)
- The owner uses several VPS servers over SSH (Hostinger and others) and Tailscale. Details are in `docs/infrastructure/servers.local.md` (local only, not pushed).
- Never connect to a server, read SSH config or keys, install packages, change nginx/DNS, or start/stop services without the owner's explicit approval for that specific step. Approval for one step is not approval for the next.
- The agent sandbox usually cannot reach the servers at all; ask the owner to run read-only commands and paste the results.
- Touch only what belongs to this project on a server: `/opt/galaxy-core`, `galaxy-core-*` services, the `galaxy.galaxydigilabs.com` nginx file, the `galaxy_core` database. Never touch `/opt/platform-engine`, Frappe/Bench, or other sites on the same machine.
- Never write passwords, keys, key paths, tokens or database secrets into any file in this repository.
- Do not copy host IPs, ports or usernames into pushed files.
