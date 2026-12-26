# Sites and apps
Status: In V1 (database-per-site), Designed (control plane)

## Site vs website (do not confuse)
- **Site** = one database + the apps installed on it + its users and permissions. Same meaning as in Frappe.
- **Website** = content produced by a CMS app *inside* a site. One site can host many websites.

## Apps
An app is a package of DocTypes, logic and UI. Installing it on a site is governed by the [install contract](app-install-contract.md).

## Logical vs physical
Logically each site is fully separate (own database, own users). Physically one server process can serve many sites and picks the site from the request host name, as Odoo does with multiple databases. A heavy or sensitive site can be moved to its own workers or server later without changing app code.
