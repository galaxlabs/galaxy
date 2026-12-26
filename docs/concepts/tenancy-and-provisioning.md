# Tenancy and site provisioning
Status: Designed (D-01, D-10, D-11)

## Model
Default and central model: **every site is its own database**. A shared-database tenant mode and a hybrid mode are optional extras for later (e.g. very many tiny stores). V1 has `database_per_site` today; `shared_tenant` is not implemented.

## Control plane
A central registry (the control plane) knows: sites, their domains and sub-domains, installed apps, and site state (active, disabled, upgrading). It is the only part that creates sites. It is always online; an offline device never talks to it to create sites.

## Domains
We use a reverse proxy that obtains TLS certificates on demand (Caddy or Traefik) instead of generating nginx files per site. Flow: the user adds a domain, the UI shows the DNS record to create, the control plane verifies it, then the proxy starts serving it. Sub-domains under the platform domain (`name.platform.example`) are issued automatically.

## Offline
A device can hold a local site (SQLite) that syncs with the server copy of the same site. The unit of sync is one site.
