# Identity and login
Status: Designed (D-13)

- Users belong to one site. A person on two sites is two users.
- Login is pluggable. Today: local password. Later: "sign in with your platform account" using standard OIDC.
- The site user record has two reserved fields, `identity_provider` and `identity_subject`, empty for local users.
- Roles and permissions always live inside the site. A central account only proves who the person is.
- When the central account is added: off by default, enabled per site by its admin, MFA required, short-lived per-site tokens (no shared session), every central login written to the site's audit log.
