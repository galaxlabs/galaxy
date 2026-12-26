# Cloud, Deployment, Network Safety, Sync and Disaster Recovery

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Deployment principle

Galaxy orchestrates proven infrastructure; it does not reimplement PostgreSQL, Nginx, Traefik or ACME/TLS protocols.

## Environment and reachability detector

Galaxy detects and reports machine/network facts such as hostname, OS, local/private addresses, discoverable public address, container/cloud hints, proxy presence and relevant port bindings.

Classification can include:

```text
LOCAL_ONLY
PRIVATE_LAN
PUBLIC_SERVER
PUBLIC_BEHIND_NAT
MANAGED_PROXY
UNKNOWN
```

A public IP **does not mean public-ready**. Domain DNS and actual reachability must be verified separately.

## Domain/proxy/TLS providers

Provider-based services:

```text
DomainService
ProxyService -> Traefik | Nginx | external/cloud provider
CertificateService -> ACME/Traefik | Certbot | external/manual/cloud provider
```

Traefik is the recommended dynamic multi-site proxy; Nginx remains supported.

## Firewall/network safety

Galaxy never blindly opens router/firewall/security-group ports without explicit authorized approval.

Typical public web exposure:

```text
80  HTTP -> redirect
443 HTTPS
```

Keep private by default:

```text
PostgreSQL 5432
MySQL/MariaDB 3306
Redis/internal worker ports
admin/debug services
```

## Local/cloud synchronization

Provide separate modes rather than pretending they are one feature:

```text
Backup Sync
One-way record/data sync
Bidirectional/offline document sync
Advanced DB replication (separate infrastructure capability)
```

Document sync uses stable IDs, revision/change metadata, permissions and conflict policies.

## Backups and DR

Backups include database plus required site/config/file metadata, are encrypted/protected, and must be periodically restore-tested. Recovery procedures define RPO/RTO targets, migration recovery and operator runbooks.
