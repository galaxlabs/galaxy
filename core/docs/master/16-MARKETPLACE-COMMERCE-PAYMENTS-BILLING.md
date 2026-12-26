# Marketplace, Commerce, Payments, Billing and Platform Packs

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Optional platform packs

Galaxy can build marketplace, commerce, booking, chat/social, ESG/compliance and other vertical platforms from reusable packs. These are applications/capabilities, not kernel assumptions.

## Marketplace building blocks

Typical application DocTypes may include seller/buyer profiles, listings/categories, orders/items, commission rules, reviews/ratings, disputes/evidence, payout/refund requests and verification records.

## Escrow/payment boundary

Galaxy can model hold/release/dispute workflows, but actual custody/payment movement belongs to regulated/payment-provider adapters. Galaxy does not pretend an internal ledger entry is legal escrow custody.

## Wallet/payment adapters

Provider-neutral payment/wallet metadata references Managed Secrets and explicit capabilities. Webhooks use signature verification, idempotency and audit/outbox processing.

## Subscription/plans/quotas

Cloud/application packs may define plans, entitlements, quotas, usage and trials. Quotas must be enforced server-side at service boundaries.

## Planet/product worlds

A marketplace or SaaS application may present itself as a “Planet,” but technical tenancy/site identity remains explicit as defined elsewhere.
