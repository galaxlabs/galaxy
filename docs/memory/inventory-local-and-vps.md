# مکمل انوینٹری دستاویز — لوکل ڈرائیوز اور VPS (حالت اور گِٹ ریپوز)

**تاریخِ جائزہ:** 26 دسمبر 2026  
**سرور کی رسائی اور تفصیلات:** صرف [AGENTS.md](file:///C:/Users/Abdul%20Quddos/.agents/AGENTS.md) سے دیکھیں (اس فائل میں IP، پورٹ یا چابی نہیں لکھی گئی)۔  
**نوٹ:** یہ جائزہ مکمل طور پر read-only کمانڈز سے لیا گیا ہے۔ کسی فائل یا سروس میں کوئی تبدیلی نہیں کی گئی۔

---

## 1. لوکل ڈرائیوز کا خلاصہ

| ڈرائیو | استعمال شدہ (GB) | خالی (GB) | بنیادی مواد |
|---|---:|---:|---|
| `C:\` | 241.5 | 30.0 | سسٹم (کم سے کم استعمال کریں) |
| `D:\` | 59.6 | 52.7 | `Projects`، `Creator Assets Library`، `Blender Project`، `Blend_Vault`، `Tools`، `OpenCode-Backups`، آرٹ/ویڈیو اثاثے |
| `E:\` | 48.5 | 63.8 | **`Projects`** (تمام کوڈ ریپوز)، `library`، `agents`، `claude-memory`، `opencode`، `cursor`، `_archive`، `Tools` |
| `F:\` | 6.3 | 106.0 | `Learning Data for Chat GPT` (تمام پرانی چیٹس اور منصوبے، بشمول `Digital Library/طب یونانی علمی اطلس`) |
| `G:\` | 45.0 | 67.3 | انسٹالرز، `Utility`، `Fonts`، `Telegram`، مختلف سافٹ ویئر |
| `H:\` | 64.2 | 48.1 | `AI_Local_LLM`، `Models`، `dev`، `build-cache`، `ChatExport_2026-12-22`، `ٹیلیگرام ایکسپورٹ` |
| `I:\` | 39.5 | 58.4 | `Books`، `یوٹیوب چینل`، `Tilawat`، `books_master_catalog_v2.json`، `pf_digigalaxy_cloud` DB backup |

---

## 2. لوکل کوڈ اور پروجیکٹس (`E:\Projects`)

### الف) گِٹ ریپو موجود ہے (`HasGit = True`)

| فولڈر | برانچ | حالت | Remote Origin |
|---|---|---|---|
| `appointment-book` | `develop` | `dirty (21)` | *(کوئی remote نہیں)* |
| `book-marketplace-platform` | `deploy/store-design` | `dirty (190)` | `https://github.com/galaxlabs/bookmarket-frontend.git` |
| `byzantine-damascus-630-634` | `main` | *(مکمل)* | *(کوئی remote نہیں)* |
| `cozy-kitchen` | `main` | *(مکمل)* | `https://github.com/galaxlabs/cozy-kitchen.git` |
| `deepseek-harness` | `master` | `dirty (8427)` | `https://github.com/deepseek-ai/deepseek-harness.git` |
| `digital-library` | `restore/api-modules` | `dirty (44)` | `https://github.com/galaxlabs/digital_library.git` |
| `digital_library-backend` | `main` | `clean` | `https://github.com/galaxlabs/digital_library.git` |
| `fable-orchestrator` | `main` | `dirty (2)` | `https://github.com/codejunkie99/fable-orchestrator...` |
| `galaxy-agency` | `master` | `dirty (1)` | `https://github.com/galaxlabs/galaxy-agency.git` |
| `galaxy-trip-scanner-manager` | `main` | `dirty (4)` | `https://github.com/galaxlabs/galaxy-trip-scanner-manager...` |
| `Multi-Website Tools Platform` | `main` | `dirty (30)` | `https://github.com/galaxlabs/uksofa.git` |
| `odysseus` | `dev` | `clean` | `https://github.com/odysseus-dev/odysseus.git` |
| `starvanguard` | `master` | `dirty (1)` | `https://github.com/galaxlabs/starvanguard.git` |
| `TPMS` | `main` | `dirty (4)` | `https://github.com/galaxlabs/TPMS.git` |
| `Transport-Hub` | `main` | `clean` | `https://github.com/galaxlabs/Transport-Hub.git` |
| `uksofa` | `main` | `dirty (3)` | `https://github.com/galaxlabs/uksofa.git` |
| `universal-ai-cartoon-studio` | `main` | `dirty (36)` | `https://github.com/galaxlabs/universal-ai-cartoon-studio...` |

### ب) گِٹ ریپو **نہیں** ہے (`HasGit = False`) — توجہ طلب

| فولڈر | نوعیت / نوٹ |
|---|---|
| **`Maktaba Ilmia`** | موجودہ پروجیکٹ فولڈر (اندر `library-platform/` کا اپنا الگ گِٹ ریپو `galaxlabs/library-platform` ہے، آخری کمٹ `e1e144f`؛ مگر نیا ماسٹر پلان، پروپوزلز اور ریفرنس ابھی گِٹ میں نہیں) |
| **`galaxy-framework-clean`** | Python کرنل V1 (~480 ٹیسٹس، صرف صاف `core/`, `docs/`, `deploy/`) — **پرائیویٹ ریپو `https://github.com/galaxlabs/galaxy-framework`** (`main`، کمٹ `1688785`، 247 فائلیں، 1.91 MB؛ اصل `galaxy-framework` بغیر چھیڑے محفوظ رکھا گیا ہے) |
| **`clinic-assistant-platform-final`** | میڈیکل/کلینک پروجیکٹ (`backend/`, `frontend/`, `docs/`, `AGENTS.md`) — **بغیر `.git`!** |
| **`door-app`** | دروازہ ایپ — **بغیر `.git`!** |
| **`chatsphere`** | چیٹ پروجیکٹ فولڈر — **بغیر `.git`!** |
| **`frappe-code` / `frappe-code-go` / `frappe-code-shared` / `frappe-code-vscode`** | Frappe/Gogal کوڈ تجربات |
| **`galaxy-website` / `galaxy-whatsapp-platform` / `galaxy-smart-contracts`** | دیگر Galaxy پروجیکٹس |
| **`btm-project` / `attendance-module` / `erpmax` / `ftms-platform` / `zatca` / `office-mail-agent` / `zara-ai-laptop-agent` / `youtube-tools` / `world-atlas-audit` / `Sanha` / `Daftara App`** | مختلف بزنس اور ٹولز پروجیکٹس |

*(مزید: `E:\library\clinic-assistant-platform\` میں کلینک اسسٹنٹ کی ریسرچ یادداشتیں اور `E:\library\_ref\` میں ریفرنس کوڈ موجود ہے۔)*

### ج) `D:\Projects` کے اہم فولڈرز
- `00_ADMIN` (`ROLLBACK_GUIDE_URDU.md`)
- `05_Tools\blender-mcp`
- `06_Studio_Systems\Universal_AI_Cartoon_Studio`

---

## 3. Personal VPS (فعال سرور) کی انوینٹری

**وسائل:** OS: Ubuntu / Linux `6.8.0-147-generic` | Disk: `67G / 193G` (35% استعمال شدہ، `127G` خالی) | RAM: `11Gi / 15Gi` استعمال شدہ (`4.5Gi` دستیاب)

### الف) Frappe Bench: `/home/dg/dev-b`
- **سائٹس (`sites/`):**
  - `bm.digigalaxy.cloud`، `bmtest.localhost`، `book.digigalaxy.cloud`
  - `doors.digigalaxy.cloud`
  - `erpmax.galaxylabs.online`، `ftms.galaxylabs.online`
  - `ogh.digigalaxy.cloud`، **`openguidehub.dev`**
  - `pf.digigalaxy.cloud`، `target.digigalaxy.cloud`، `tpms.digigalaxy.cloud`
  - **`turath.digigalaxy.cloud`**

- **ایپس (`dev-b/apps/`) اور گِٹ کی حالت:**

| ایپ | گِٹ | برانچ | حالت | Remote Origin |
|---|---|---|---|---|
| `appointment_book` | ہاں | `develop` | `dirty (1)` | `https://github.com/galaxlabs/appointment_book.git` |
| **`book_market`** | **نہیں** | — | — | — |
| `book_marketplace` | ہاں | `feat/book-list-columns` | `dirty (11)` | `https://github.com/galaxlabs/book_marketplace.git` |
| `digital_library` | ہاں | `demo` | `clean` | *(کوئی remote نہیں!)* |
| **`door_app`** | **نہیں** | — | — | — |
| `erpmax` | ہاں | `vps-work` | `dirty (115)` | `git@github.com:Digi-Galaxy/erpmax.git` |
| `erpnext` | ہاں | `version-15` | `clean` | *(upstream)* |
| `expense_management` | ہاں | `develop` | `clean` | `https://github.com/galaxlabs/expense_management.git` |
| `frappe` | ہاں | `version-15` | `dirty (3)` | *(upstream)* |
| `ftms` | ہاں | `master` | `dirty (34)` | *(کوئی remote نہیں!)* |
| `galaxy` | ہاں | `master` | `dirty (3)` | *(کوئی remote نہیں!)* |
| **`galaxy_website`** | **نہیں** | — | — | — |
| `gop` | ہاں | `p0/restore-content-pipeline` | `dirty (516)` | `https://github.com/galaxlabs/gop.git` |
| `open_guide_hub` | **نہیں (VPS پر)** | — | — | *(GitHub پر `galaxlabs/ogh` (Public) اور `galaxlabs/gop` (Private) موجود ہیں؛ VPS پر `~/dev-b/apps/open_guide_hub` بغیر `.git` ہے اور `openguidehub.dev` پر نصب ہے۔)* |
| `sofa_galaxy` | ہاں | `main` | `dirty (15)` | *(کوئی remote نہیں!)* |
| `solvix` | ہاں | `develop` | `clean` | *(کوئی remote نہیں!)* |
| `tpms` | ہاں | `develop` | `dirty (4)` | *(کوئی remote نہیں!)* |
| **`turath_library`** | ہاں | `develop` | `clean` | `https://github.com/galaxlabs/turath_library.git` *(Private، کمٹ `e5543e0`؛ 8 DocTypes: `Master Book`, `Library Source`, `External Source Link`, `Normalized Subject`, `Subject Mapping`, `Book Subject`, `Book Suggestion`, `Takedown Request`؛ `turath.digigalaxy.cloud` پر نصب)* |

### ب) VPS ہوم ڈائریکٹری کی گِٹ ریپوز
| فولڈر | برانچ | حالت | Remote Origin |
|---|---|---|---|
| `galaxy-agency` | `master` | `clean` | `https://github.com/galaxlabs/galaxy-agency.git` |
| `kitab-bazaar-web` | `deploy/store-design` | `dirty (2)` | `https://github.com/galaxlabs/bookmarket-frontend.git` |
| `backup_erpmax` | `develop` | `dirty (31)` | *(کوئی remote نہیں)* |

### ج) چلنے والی سروسز (Systemd) اور Docker
- **Systemd سروسز:**
  - `galaxy-agency-hub.service` (`/home/dg/galaxy-agency` — queue, approvals, Telegram bot)
  - `galaxy-relay.service` (`/opt/galaxy-relay/relay.py`)
  - `kitab-panel.service` & `kitab-store.service` (`/home/dg/kitab-bazaar-web`, ports `3006` / `3005`)
  - `platform-engine-web.service` & `platform-engine-worker.service` (`/opt/platform-engine`, `platform.galaxydigilabs.com` — **HTTP 200**؛ صاف سورس لوکل `E:\Projects\platform-engine` میں لا کر **پرائیویٹ ریپو `https://github.com/galaxlabs/platform-engine`** پر کمٹ `71f20da` پش کر دیا گیا ہے، `sites/` اور VPS IP ہٹا کر)
  - `celtcoksa-main.service` (`/home/dg/frontends/celtcoksa-main`, port `3411`)
  - `trip-scanner-api.service` (`/home/dg/frontends/trip-scanner`)
  - `tailscaled.service`
- **Nginx سائٹس (فعال):** `hub.openguidehub.org`، `pf.digigalaxy.cloud`، `platform.galaxydigilabs.com`، `videos.digigalaxy.cloud`
- **Docker کنٹینرز:** `evolution-api`، `evolution-postgres`، `libretranslate`، `meilisearch`، `galaxy-research-gateway`، اور `gop-isolated-test-*` (6 کنٹینرز: http, worker, bootstrap, queue, cache, db)۔
- **`~/frontends/`:** `celtcoksa-main`، `driver`، `rideksa-landing`، `tms-web`، `transport-hub`، `trip-scanner`۔
- **بیک اپ / اسٹیج فولڈرز:** `~/pro-b/` (جولائی 2026 کے DB/files بیک اپس)، `~/backups/`، `~/restore-backups-20261115/`، `~/restore-dev-20260703/`، `~/stage1`–`stage6`۔

---

## 4. Open Guide Hub کی موجودہ حقیقت (Galaxy Agency فولڈر سے)
- **لائیو ڈومینز:**
  - `https://hub.openguidehub.org` (Galaxy Agency Hub — queue، approvals، Telegram bot `@uni81_bot`، `galaxy-agency-hub.service` فعال)
  - `openguidehub.dev` اور `ogh.digigalaxy.cloud` (`dev-b` بینچ پر)
  - **GitHub ریپوز:** `https://github.com/galaxlabs/ogh` (Public) اور `https://github.com/galaxlabs/gop` (Private) موجود ہیں۔
  - **`open_guide_hub` ایپ** `~/dev-b/apps/open_guide_hub` میں ہے (20+ ماڈیولز، مگر اس کاپی پر `.git` نہیں ہے) اور `openguidehub.dev` سائٹ پر نصب ہے۔
- **معلوم خلا (15 دسمبر 2026 کی رپورٹ کے مطابق):**
  - Open Guide Hub پر `GO Content Article` کا schema پڑھا جا چکا ہے اور dry-run کام کرتا ہے، مگر **API صارف (اشاعت کی کلید)** ابھی بننا باقی تھا (`P1` اشاعت ابھی dry-run پر ہے)۔
  - `repo-articles-links.md` میں 60 شائع شدہ مضامین کی فہرست پہلے سے موجود ہے۔

---

## 5. سب سے اہم خطرات اور فوری اصلاح کے نکات (Audit Findings)
1. **گِٹ سے باہر نازک پروجیکٹس (ڈیٹا ضائع ہونے کا خطرہ):**
   - لوکل پر: `galaxy-framework`، `clinic-assistant-platform-final`، `door-app`، `Maktaba Ilmia` (روٹ دستاویزات)۔
   - VPS پر: `open_guide_hub`، `door_app`، `book_market`، `galaxy_website`۔
2. **گِٹ ہے مگر Remote نہیں (صرف ایک جگہ محفوظ):**
   - VPS پر: `digital_library`، `turath_library`، `galaxy`، `ftms`، `sofa_galaxy`، `solvix`، `tpms`۔
3. **بہت زیادہ غیر کمٹ شدہ (dirty) تبدیلیاں:**
   - VPS پر `gop` (`516` dirty!)، `erpmax` (`115` dirty!)
   - لوکل پر `book-marketplace-platform` (`190` dirty!)، `digital-library` (`44` dirty!)
4. **چیزوں کی صفائی:** `E:\Projects\Maktaba Ilmia\library-platform` ابھی `galaxlabs/library-platform` پر ہے؛ جبکہ VPS پر `turath_library` نام کی ایک نئی Frappe ایپ (21 دسمبر 2026) بھی موجود ہے — کام شروع کرنے سے پہلے دیکھنا ہوگا کہ ان دونوں میں کیا فرق ہے۔
