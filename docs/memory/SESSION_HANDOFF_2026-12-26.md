# مکمل سیشن ہینڈ آف / یادداشت (26 دسمبر 2026)

یہ دستاویز 26 دسمبر 2026 کی پوری بات چیت میں کیے گئے کام، ریپوز، لوکل/VPS مقامات، اور آئندہ جہاں سے کام دوبارہ شروع کرنا ہے، اس کا مکمل خلاصہ محفوظ کرتی ہے۔

> **مقام کا نوٹ:** کراس-پروجیکٹ ہونے کی وجہ سے یہ دستاویز `E:\Projects\galaxy-framework-clean\docs\memory\` میں رکھی گئی ہے تاکہ `E:\Projects\Maktaba Ilmia\` میں صرف مکتبہ علمیہ کی فائلیں رہیں۔

---

## 1. `galaxydigilabs.com` — مکمل اور لائیو ✅
- **لوکل فولڈر:** `E:\Projects\Multi-Website Tools Platform\apps\galaxy-digilabs`
- **GitHub ریپو:** https://github.com/galaxlabs/GalaxyDigiLabs (`main` → کمٹس: `67623fa`, `b8892ef`, `8cb7c16`, **`f3cf4ec`**)
- **VPS ہوسٹنگ:** Personal VPS (`~/frontends/galaxy-digilabs`، سروس `galaxy-digilabs-web.service`، پورٹ `127.0.0.1:3412`، `GALAXY_CMS_URL=https://pf.digigalaxy.cloud`)۔ تفصیلات صرف `C:/Users/Abdul Quddos/.agents/AGENTS.md` میں ہیں۔
- **SSL اور Nginx:** Hostinger DNS کو Personal VPS پر منتقل کر دیا گیا، Let's Encrypt سرٹیفکیٹ لگا دیا (`2027-03-26` تک)، اور Chromium کے `net::ERR_SSL_PROTOCOL_ERROR` کو `platform.galaxydigilabs.com` والی TLS/cipher سیٹنگ (`ssl_ecdh_curve secp384r1`) لگا کر حل کر دیا۔ بیک اپ: `/etc/nginx/sites-available/galaxydigilabs.com.bak-ssl-20261226`۔
  - **معلوم غیر فوری nginx warnings:** `nginx -t` کے دوران `sofa.digigalaxy.cloud`، `pf.digigalaxy.cloud` اور `book.digigalaxy.cloud` پر `conflicting server name` اور `videos.digigalaxy.cloud` پر `protocol options redefined` warnings آ رہے ہیں۔ آئندہ SSL/nginx تبدیلیوں میں دھیان رہے۔
- **بیک اینڈ API فکس (`pf.digigalaxy.cloud`):** `gop/api.py` میں پرانے نام (`Galaxy Brand Settings` / `Galaxy Brand Product`) کو `Brand Settings` / `Brand Product` میں بدل کر `500` بگ حل کیا (`HTTP 200`، 9 پروڈکٹس + برانڈنگ لائیو)۔ بیک اپ: `api.py.bak-brand-fix-20261226`۔
  - **باقی تفاصیل:** یہ تبدیلی ابھی VPS پر `gop` ریپو میں **uncommitted** ہے (جہاں پہلے سے 516 dirty فائلیں ہیں)، اور `get_galaxy_brand_settings` میں `tagline` فی الحال **`null`** آ رہا ہے۔
- **Vercel:** `galaxy-digilabs` پروجیکٹ حذف کر دیا اور لوکل `.vercel/` ہٹا دیا۔
- **برانڈنگ کٹ:** `E:\Projects\Multi-Website Tools Platform\apps\galaxy-digilabs\branding\` (`BRAND_KIT.md`, `tokens.json`, `palette-preview.html`, `logos/` میں 8 SVGs)۔
- **UI/RTL اپ گریڈ:** Dark/Light تھیم ٹوگل + لائیو `EN` / `اردو` / `عربي` (RTL) سوئچر (`Noto Sans Arabic` فونٹ، ہیڈر نیو + ہوم پیج ہیرو ترجمہ)۔ سائیڈ پینل براؤزر میں **`HTTP 200 OK`**، دونوں ٹوگلز کی بصری تصدیق مکمل۔
- **پروجیکٹ دستاویز:** `docs/STATUS_AND_SESSION_LOG.md`۔

---

## 2. تین نئی پرائیویٹ GitHub ریپوز بنائیں اور پش کیں ✅
1. **`galaxlabs/galaxy-framework`** — https://github.com/galaxlabs/galaxy-framework
   - **صاف لوکل فولڈر:** `E:\Projects\galaxy-framework-clean` (247 فائلیں، 1.91 MB؛ `archive/`، `references/`، `services/`، `.zip`، `servers.local.md` سب نکال دیے گئے)
   - **کمٹس:** `1688785` (صاف V1 بیس لائن)، `3ed99d0` (`docs/memory/` میں `AGENT_START_HERE.md` + یادداشتیں + انوینٹری + ماسٹر پلان)، `a6c38ba` (`core/pyproject.toml` میں `pydantic`, `python-multipart`, `httpx` شامل)، `234de38` (`session-status-2026-12-26.md`)، `03d4c18` (مکمل ہینڈ آف دستاویز)، `fd33c60` (6 درستگیاں لاگو)، **`b4c9757`** (ہینڈ آف کمٹ ریف و اپ ڈیٹس)۔
   - **باقی تصدیق:** `pyproject.toml` فکس کے بعد نئے صاف فولڈر `E:\Projects\galaxy-framework-clean\core` میں `pytest` بیس لائن ابھی دوبارہ نہیں چلائی گئی۔
   - *(پرانا `E:\Projects\galaxy-framework\` حذف نہیں کیا گیا — صرف ریفرنس/آرکائیو ہے۔)*
2. **`galaxlabs/platform-engine`** — https://github.com/galaxlabs/platform-engine
   - **لوکل فولڈر:** `E:\Projects\platform-engine` (لائیو `/opt/platform-engine` = `https://platform.galaxydigilabs.com/` سے صاف نقل، 51 فائلیں، `sites/` اور VPS IP ہٹا کر)
   - **کمٹ:** **`71f20da`** (`main`)۔
3. **`galaxlabs/turath_library`** — https://github.com/galaxlabs/turath_library
   - **VPS مقام:** `~/dev-b/apps/turath_library` (`turath.digigalaxy.cloud`، 8 DocTypes + `api.py` + services + tests + `www/`)
   - **لوکل کاپی:** ابھی `E:\Projects\` میں لوکل کلون موجود نہیں (صرف VPS + GitHub پر)۔
   - **کمٹ:** **`e5543e0`** (`develop`)۔

---

## 3. طے شدہ پالیسی: ایجنٹ آٹو فکس اور `Open Guide Hub` لوپ
- **منظور شدہ فیصلہ (02):** ایجنٹس کو **Staging** ماحول پر خودکار فکس + ٹیسٹ + ڈپلائے + فکس نوٹ بنانے کی اجازت ہوگی، جبکہ **Production** ڈپلائے پر ہمیشہ **انسانی منظوری (approval gate)** لازمی رہے گی۔
- **`Open Guide Hub` کی صورتحال (03):**
  - `hub.openguidehub.org` (`galaxy-agency-hub.service`)، `openguidehub.dev`، اور `ogh.digigalaxy.cloud` لائیو ہیں۔
  - GitHub پر `galaxlabs/ogh` (Public) اور `galaxlabs/gop` (Private) موجود ہیں؛ VPS پر `~/dev-b/apps/open_guide_hub` کاپی بغیر `.git` ہے۔
  - **باقی کام:** اشاعت کی API کلید ابھی بننا باقی ہے (پبلشنگ ابھی `dry-run` پر ہے)۔

---

## 4. تمام پروجیکٹس کے فولڈرز کی حالت اور صفائی ✅
- **`E:\Projects\Maktaba Ilmia\`** (صرف مکتبہ علمیہ / عالمی ڈیجیٹل درسگاہ):
  - `MASTER_PLAN.md` (Google Drive سے ڈاؤن لوڈ)
  - `proposals/` (6 زبانوں کے پروپوزلز: اردو، انگریزی، عربی، فارسی، ہندی، بنگالی)
  - `references/` (`طب یونانی علمی اطلس - مکمل منصوبہ.md` + `subject_prompts/` کی 17 موضوعاتی پرامپٹ فائلیں)
  - `STATUS_CHECKLIST_FRAPPE.md`، `WORKER_INSTRUCTIONS_PHASE1_FRAPPE.md`
  - `library-platform/` (پرانا Django کوڈ، GitHub `galaxlabs/library-platform`، آخری کمٹ `e1e144f`؛ غیر کمٹ شدہ تبدیلیاں موجود ہیں — صرف حوالے کے لیے)
  - *(نوٹ: پرانی کراس-پروجیکٹ فائلیں یہاں سے `E:\Projects\galaxy-framework-clean\docs\memory\` میں منتقل/rename کر دی گئی ہیں: `REFERENCE_MEMORY_FRAMEWORK_AND_CHAT.md` → `framework-and-chat-memory.md`، `INVENTORY_LOCAL_AND_VPS.md` → `inventory-local-and-vps.md`، `SESSION_STATUS_2026-12-26.md` → `session-status-2026-12-26.md`۔ پرانا `فریم ورک` فولڈر ابھی یہاں محفوظ ہے — مالک جب چاہیں حذف کر سکتے ہیں۔)*
- **`E:\Projects\Madical platform\`** (میڈیکل / طب پروجیکٹ):
  - اصل ڈھانچہ (براہِ راست روٹ میں، الگ `clinic_assistant_design/` ذیلی فولڈر نہیں): `docs/`، `AGENTS.md`، `README.md`، `Road Map.txt` (سیکشن 23 شامل کیا)، اور `طب یونانی علمی اطلس - مکمل منصوبہ.md`۔
  - *(پرانا `E:\Projects\clinic-assistant-platform-final\` ابھی محفوظ ہے؛ مالک خود اسے حذف/آرکائیو کریں گے۔)*
- **تقابل کا حتمی نتیجہ:** `gogal-studio` (Go) چیٹ ایپ (`Go + Flutter + Gogal Studio + libsignal/OpenMLS`) کے لیے الگ رہے گا؛ `galaxy-legacy` (ERPNext v16 beta) اور `galaxlabs/galaxy` (جون 2026) صرف آرکائیو ہیں۔

---

## 5. ہم بالکل کہاں رکے ہوئے ہیں؟ (Next Pending Decisions)
1. **مکتبہ علمیہ / عالمی ڈیجیٹل درسگاہ (`E:\Projects\Maktaba Ilmia\`):**
   - **تضاد کی تصدیق درکار:** پرانی `STATUS_CHECKLIST_FRAPPE.md` کے حصہ 1 میں ابھی تک پرانا `HOLD` نوٹ درج ہے (*"پہلے Digital Books Place مکمل ہوگا"*) — نئی ہدایت (26 دسمبر 2026) کے مطابق کام شروع کرنے سے پہلے اسے باضابطہ اپ ڈیٹ کر دیں۔
   - **پہلے مرحلے کا دائرہ:** کیا **نحو (3–5 کتب)** سے شروع کریں (پرانی چیک لسٹ کے مطابق)، یا **2–3 فیکلٹیز** سے (نئے `MASTER_PLAN.md` کے مطابق)؟
   - **باقی کھلے عملی سوالات (`STATUS_CHECKLIST_FRAPPE.md` حصہ 5):** Qdrant کی منظوری، جوابات و 30 سوالات جانچنے والا عالم، AI فراہم کنندہ اور ماہانہ خرچ کی حد، اور Firebase پروجیکٹ (نیا یا Digital Books Place والا)۔
   - تجویز کردہ آرکیٹیکچر: **Hybrid راستہ** (Frappe + `turath_library` بنیاد + الگ صاف Python AI/RAG/Qdrant سروس)۔
2. **`galaxy-framework-clean` (`galaxlabs/galaxy-framework`):**
   - `pyproject.toml` درست ہو چکا (`a6c38ba`)؛ اگلا کام `platform-engine` کی صلاحیتیں (`sessions` → `audit` → `events` → `jobs` → `registry`) V1 اصولوں کے پیچھے ضم کرنا ہے۔
3. **`galaxydigilabs.com` (اختیاری بہتری):**
   - باقی صفحات کا اردو/عربی ترجمہ، `gop/api.py` کی پرانی ڈپلیکیٹ `get_public_products` (لائن 571) صاف کرنا، `Brand Settings` کا `tagline` سیٹ کرنا، `founder@galaxydigilabs.com` کی تصدیق (`lib/site.ts` میں `verified: false` ہے)، اور حقیقی پروڈکٹ اسکرین شاٹس شامل کرنا۔
4. **بڑی غیر کمٹ شدہ ریپوز اور غیر محفوظ پروجیکٹس (صفائی باقی):**
   - **Dirty ریپوز:** VPS پر `gop` (516 dirty، بشمول حالیہ `Brand Settings` فکس)، `erpmax` (115 dirty)؛ لوکل پر `book-marketplace-platform` (190 dirty)۔
   - **بغیر `.git` پروجیکٹس:** لوکل پر `door-app`، `chatsphere`؛ VPS پر `door_app`، `book_market`، `galaxy_website`، اور `open_guide_hub` (GitHub پر `galaxlabs/ogh` اور `galaxlabs/gop` الگ موجود ہیں)۔
   - **VPS پر `.git` ہے مگر remote نہیں:** `digital_library`، `galaxy`، `ftms`، `sofa_galaxy`، `solvix`، `tpms`۔

---

## 6. جائزہ میں سامنے آنے والی اضافی کمیاں اور لائیو تصدیق (26 دسمبر 2026)
- **لائیو تصدیق:** `https://galaxydigilabs.com/` → **`HTTP 200`** (87,309 bytes)؛ بعد ازاں 6 صفحات (`/`, `/products`, `/work`, `/contact`, `/products/galaxy-engine`, `/products/galaxy-studio`) `HTTP 200` اور `H1=True`، **18 پروجیکٹس (`9×2` گرڈ)**، آفیشل برانڈ لوگو، `Jameel Noori Nastaleeq` / `Almarai` RTL فونٹس، اور `CURRENT_STATUS.md` پش ہو گیا (`galaxlabs/GalaxyDigiLabs`, کمٹ **`673624e`**)۔ *(اضافی تصدیق باقی: `SANHA` کا NDA چیک اور `founder@galaxydigilabs.com` ای میل انکوائری فلو ٹیسٹ۔)*
- **فکس ضائع ہونے کا خطرہ (`gop/api.py`):** `Brand Settings` / `Brand Product` فکس ابھی uncommitted ہے اور `gop` میں 516 dirty فائلیں ہیں — کسی بھی `git reset`/`checkout` یا اپ ڈیٹ سے یہ لائیو فکس ضائع ہو سکتا ہے۔
- **مانیٹرنگ اور رول بیک کی کمی:** `galaxy-digilabs-web.service` کے لیے خودکار health alert یا rollback اسکرپٹ ابھی موجود نہیں۔
- **دستاویزی کمٹ ریف درست کیا گیا:** پہلے `fd33c60` درج تھا، اصل آخری کمٹ `b4c9757` (اور اس اپ ڈیٹ کے بعد نیا کمٹ)۔
- **تجویز کردہ فوری ترتیب:**
  1. `gop/api.py` کا `Brand Settings` فکس محفوظ کمٹ کریں، `tagline` بھریں اور ڈپلیکیٹ فنکشن صاف کریں۔
  2. `E:\Projects\galaxy-framework-clean\core` میں `pytest` بیس لائن چلا کر سبز رزلٹ درج کریں۔
  3. `Maktaba Ilmia/STATUS_CHECKLIST_FRAPPE.md` سے پرانا `HOLD` ہٹا کر پہلے مرحلے کا دائرہ طے کریں۔
