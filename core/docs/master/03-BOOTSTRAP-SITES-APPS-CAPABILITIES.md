# Bootstrap, Sites, Apps, Packaging and Capabilities

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Zero-database bootstrap

`galaxy start` must detect when no configured site exists and launch a lightweight Bootstrap Runtime bound safely to loopback by default.

Bootstrap must be able to render without a site database and persist only temporary installer state until site provisioning begins.

## Environment choices

Initial guided modes:

```text
Local Development
Single Production Server
Multi-Site Server
Existing Infrastructure
```

Developer Mode remains OFF unless explicitly enabled after installation.

## Site identity

Keep separate:

```text
site_key
hostname/domain
database name
database runtime user
installation/app generation
```

A friendly site name may derive defaults but must not collapse these identities.

## Default managed isolation

The default is one site = one database with a restricted runtime database identity. A Platform Site Registry tracks site provisioning/status outside ordinary site business data.

## App package

A normal Galaxy app is:

```text
standard Python package
+ pyproject.toml
+ app.json
+ modules/metadata/fixtures/public/www as needed
+ optional package.json for frontend build/runtime needs
```

Supported sources can include Galaxy Registry, PyPI, Git, local path and private sources.

## Capability Registry

Apps declare logical capabilities rather than forcing optional libraries into Core.

Examples:

```text
email
sms
whatsapp
s3-storage
node-build
pdf-renderer
ocr
vector-search
redis-queue
realtime
maps
payments
```

A capability resolves to approved Python, Node or infrastructure providers.

## Node rule

Node is not required for Galaxy Core runtime. Apps distinguish:

```text
Python runtime requirement
Node build-time requirement
Node production-runtime requirement
```

## First run after site creation

Offer:

```text
Install Apps
Create an App
Start with Core
```

All three flows use the same AppService, Metadata/Migration services and audit rules.
