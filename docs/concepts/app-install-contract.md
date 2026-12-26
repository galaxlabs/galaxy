# App install contract
Status: Designed (D-12); capability grants Prototype in platform-engine

Every app ships a manifest declaring: DocTypes it owns, data it reads from other apps, capabilities it needs (storage, network, background jobs, files), and tables/prefix it owns.
Installing on a site shows the admin this contract in plain language; the admin approves. An admin can later switch an app on or off. An app can read another app's data only if its approved manifest says so. Architecture tests enforce import boundaries and table ownership.
