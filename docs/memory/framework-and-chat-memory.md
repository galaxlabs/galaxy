# یادداشت: فریم ورک اور چیٹ ایپ (ماخذ فولڈر `فریم ورک`)

**تیار کردہ:** 26 دسمبر 2026  
**مقصد:** `فریم ورک` فولڈر میں شامل 4 تفصیلی دستاویزات کا ایک جگہ خلاصہ اور حوالہ محفوظ کرنا، تاکہ انہیں بار بار نہ پڑھنا پڑے اور بعد میں وہ فولڈر ہٹایا جا سکے۔

### ماخذ فائلیں (جو اس یادداشت میں سمو دی گئی ہیں)
1. `Galaxy Framework Master Note (Roadmap, Design, Testing, Phases).md` — 13 نومبر 2026 (14.7 KB)
2. `Galaxy Framework Technical Specification (English).md` — 13 نومبر 2026 (25.0 KB)
3. `Galaxy Framework Technical Specification (Urdu).md` — 13 نومبر 2026 (33.1 KB)
4. `چیٹ ایپ — مکمل منصوبہ.md` — 26 دسمبر 2026 (19.0 KB)

---

## حصہ 1: Galaxy Framework کا خلاصہ

### 1.1 تعریف اور موجودہ حالت
- **تعریف:** میٹاڈیٹا سے چلنے والا، لوکل فرسٹ اور ملٹی ٹیننٹ application engine۔ کرنل میٹاڈیٹا (`DocType` اور فیلڈز) کو ڈیٹا بیس سکیما میں بدلتا ہے، CRUD اور workflow APIs فراہم کرتا ہے، اور ہر لکھائی پر اجازت و آڈٹ نافذ کرتا ہے۔
- **اصل ریپو:** `E:/Projects/galaxy-framework/`
- **موجودہ حالت (نومبر 2026 کے مطابق):**
  - کرنل V1 `core/` میں موجود ہے (تقریباً 480 ٹیسٹ پاس، 2026-11-09 بیس لائن)۔
  - `/health` اینڈ پوائنٹ بنا اور ٹیسٹ شدہ ہے، مگر سرور پر ڈپلائے نہیں ہوا۔
  - `deploy/galaxy-core/` کی فائلیں تیار ہیں، سرور پر ابھی کچھ نصب نہیں ہوا۔
  - **Studio میں صرف property inspector ہے**؛ visual form layout designer، list/report designer، permission matrix editor، اور workflow designer ابھی نہیں بنے۔
  - ابھی نہ بنے: انسٹالر، Windows سپورٹ، parts registry، sync، shared tenancy، مستقل audit، عام صارف کی مکمل اجازتیں، persistent sessions، jobs/events runtime۔
  - **معلوم خامیاں:** `pyproject.toml` میں `pydantic`، `python-multipart` اور `httpx` درج نہیں؛ `QUICK-START.md` (Python 3.14) اور `pyproject.toml` (`>=3.11`) میں تضاد ہے؛ lock file ابھی نہیں۔

### 1.2 طے شدہ اور تجویز کردہ ٹیکنالوجی فیصلے
- **کرنل زبان:** Python 3.11+ (3.12 پر ٹیسٹ شدہ)۔ **Go** صرف اختیاری مددگار (tools/services) کے طور پر، کرنل کا حصہ نہیں۔ *(رجسٹر میں `D-09` ابھی Proposed ہے، مالک کا فیصلہ 2026-11-13)*۔
- **ویب لیئر:** Starlette routes، Jinja2 templates، vanilla JavaScript، Tailwind CSS۔ **کوئی React/Node رن ٹائم شامل نہ کیا جائے۔** اردو اور عربی کے لیے RTL لازمی۔
- **موبائل:** Flutter (`D-19`، منظور شدہ)۔ اسی REST API کو استعمال کرے گی۔
- **ڈیٹا بیس:** PostgreSQL 14+ (16 پر ٹیسٹ شدہ) پہلا اور ڈیفالٹ۔ MySQL/MariaDB صرف conformance ٹیسٹ (`D-03`) کے بعد۔ SQLite صرف آف لائن/سنک موڈ (فیز 3) کے لیے۔
- **ٹیننسی موڈ:**
  - `isolated` (`D-01`، ڈیفالٹ، V1 میں موجود): ایک سائٹ = ایک PostgreSQL ڈیٹا بیس۔
  - `shared` (ابھی نافذ نہیں، فیز 6 تک درکار): ایک ڈیٹا بیس، ہر ٹیننٹ ٹیبل میں `tenant_id NOT NULL` + PostgreSQL RLS + `PermissionService` چیک۔
- **انسٹالر کے اہداف:** Ubuntu 22.04/24.04 (`systemd` + `nginx` + `certbot`) اور Windows 10/11/Server (NSSM یا native service host، ڈیفالٹ `127.0.0.1:8080`)۔ Uninstall ڈیٹا رکھے، `purge` الگ واضح کمانڈ ہو۔

### 1.3 کرنل کے بنیادی اجزاء اور اصول (Invariants)
1. **`MetaService`:** میٹاڈیٹا (`DocType`، fields) تک واحد دروازہ (`CompiledMetaBundle`)۔
2. **`MigrationService`:** DDL کا واحد مالک۔ خودکار `DROP` ممنوع؛ پروڈکشن میں تبدیلی سے پہلے SQL پلان پیش اور منظوری لازمی۔
3. **`DocumentService`:** ریکارڈ لکھنے کا واحد راستہ (validation، naming، hooks، versioning، audit)۔
4. **`PermissionService`:** اجازت کا واحد فیصلہ کنندہ۔ UI کبھی فیصلہ نہیں کرتا۔ ڈیفالٹ فیصلہ `deny` ہے۔
5. **Storage Adapters (`D-02`):** صرف storage adapter اور `MigrationService` میں SQL ہوگی۔ ہر ایڈاپٹر کو مشترکہ conformance ٹیسٹ پاس کرنا ہوگا۔
6. **Audit Log (`D-06`):** append-only، فی سائٹ hash chain (`previous_hash` + `entry_hash`)۔ ایپ رول صرف `INSERT` اور `SELECT` کر سکے۔ پاس ورڈ، کارڈ نمبر، یا E2EE چیٹ کا متن کبھی ریکارڈ نہ ہو۔ روزانہ بیرونی anchor (`D-15`، بعد میں)۔
7. **Outbox Events (`D-07`):** تبدیلی کے ساتھ ایک ہی ٹرانزیکشن میں ایونٹ۔ پہلے مرحلے میں Celery/Redis نہیں۔
8. **AI اصول (`D-17`):** Digital Agent صرف مسودے (drafts) بنا سکتا ہے؛ ہر عمل کے لیے انسانی منظوری لازمی۔
9. **Secrets & Config:** راز کبھی ریپو یا لاگز میں نہ لکھے جائیں۔ Linux `0600`، Windows ACL صرف `SYSTEM` اور Administrators کے لیے۔ `Developer Mode` اور `Server Scripts` ڈیفالٹ بند رہیں۔

### 1.4 شناخت، صارفین اور اجازت کی 6 تہیں
- **شناخت:** صارف ایک سائٹ سے جڑا ہوتا ہے (`D-13`)۔ پاس ورڈ ہیشنگ Argon2id (اسپیک میں مجوزہ)۔ سرور سائیڈ سیشنز۔
- **صارف کی اقسام:** `System Administrator`، `Site Administrator`، `Staff`، `Portal user`، `Guest`، `Service account`، `Digital agent`۔
- **بلٹ ان کردار:** `Administrator`، `All`، `Guest`، `Portal User`۔
- **اجازت کی 6 تہیں (ترتیب سے):**
  1. DocType سطح (`read`, `create`, `write`, `delete`, `submit`, `cancel`, `amend`, `export`, `print`, `share`, `report`, `import`)
  2. Field سطح (`read`, `write`, `hidden` — hidden فیلڈ API payload سے بھی نکالے جائیں)
  3. Record سطح (محفوظ اظہار کی زبان میں قطار پر شرط، مثلاً `owner = current_user`)
  4. Action سطح (بٹن، بلک/رو ایکشنز)
  5. Workflow gating (اسٹیٹ ٹرانزیشن پر کردار اور شرط)
  6. Portal scope (صارف صرف اپنی پارٹی سے منسلک ریکارڈز دیکھے)
- **اصول:** `deny` ہمیشہ `allow` کو رد کرتا ہے۔ `Administrator` تہہ 1–5 بائی پاس کر سکتا ہے مگر audit کو کبھی نہیں۔

### 1.5 پرزوں کی رجسٹری (`D-16`) اور ایپ معاہدہ (`D-12`)
- **اقسام (`kinds`):** `kernel_part`، `app`، `doctype_pack`، `widget`، `storage_adapter`، `connector`، `skill`۔
- **مینیفیسٹ:** `parts/<kind>/<id>/manifest.toml`، SemVer ورژننگ، SPDX لائسنس (clean-room اصول: copyleft کوڈ نقل نہیں کرنا)۔
- **سرٹیفکیشن:** پرزہ تبھی `certified` ہوگا جب اس کے مطلوبہ ٹیسٹس **100%** پاس ہوں۔
- **متعلقہ الگ رجسٹریاں:** Agent Registry (شناخت، تعلیم، سرٹیفیکیشن — agent factory کی ملکیت) اور Knowledge Registry (الگ اسٹور)۔
- **App Install Contract (`D-12`):** مینیفیسٹ میں ملکیتی DocTypes، درکار صلاحیتیں، انحصار، لائسنس۔ disable کرنے پر ڈیٹا محفوظ رہے۔

### 1.6 فیزز اور روڈ میپ
| فیز | مقصد | حالت |
|---|---|---|
| 0. بنیاد | کرنل V1، PostgreSQL، ~480 ٹیسٹس، `/health` | مکمل (لوکل) |
| 1. Core + Studio + Installer | visual layout/permission/workflow designer + Linux/Windows installer | **فعال ترجیح** |
| 2. Control Plane & Isolation | سائٹ سازی، ایک DB فی سائٹ، audit hash chain | ڈیزائن شدہ |
| 3. Apps & Sync | install contract، SQLite لوکل اسٹور، server-authoritative sync | ڈیزائن شدہ |
| 4. Industrial Base | hierarchies، UOM، batch/serial traceability، change approval | خیال |
| 5. AI Assist & Anchor | AI صرف مسودے (`D-17`)، بلاک چین اینکر (`D-15`) | خیال |
| 6. Platforms | Commerce، Marketplace، CMS (`shared` mode) — سوشل بعد میں | جزوی ڈیزائن شدہ |
| 7. Mobile | Flutter (`D-19`) ایک ہی REST API پر | منظور شدہ ہدف |

### 1.7 سرور اور حفاظتی اصول (Galaxy `AGENTS.md` سے)
- مالک کی **ہر قدم کی واضح اجازت** کے بغیر کسی سرور، SSH، nginx، DNS یا سروس کو ہاتھ نہ لگائیں۔
- سرور پر صرف Galaxy وسائل (`/opt/galaxy-core`، `galaxy-core-*`، `galaxy.galaxydigilabs.com`، `galaxy_core` DB) چھوئے جائیں۔
- `/opt/platform-engine`، **Frappe/Bench**، اور دوسری سائٹس کو کبھی نہ چھوئیں۔
- مشترکہ ریپو میں IP، پاس ورڈ، چابی یا ٹوکن کبھی نہ لکھیں۔

### 1.8 کھلے فیصلے (Galaxy)
- `D-09` (Python کرنل، Go مددگار)، `D-14` (scope)، `D-15` (بلاک چین)، `D-16` (parts registry)، `D-17` (AI مسودے)، `D-18` (Linux/systemd ڈپلائے) کو رجسٹر میں حتمی منظور کرنا۔
- Windows انسٹالر پیکجنگ (MSI/EXE، Python bundled یا نہیں)۔
- ڈیفالٹ ٹیننسی موڈ (`isolated` بمقابلہ `shared`)۔
- parts registry کا نام اور Agent Registry سے اس کا تعلق۔
- پہلی انڈسٹریل ایپ (CMMS بمقابلہ MES)، compliance targets، اور کیا سرور پر PostgreSQL انسٹال منظور ہے۔

---

## حصہ 2: چیٹ ایپ (Chat App) کا مکمل منصوبہ

- **تاریخ:** 26 دسمبر 2026
- **مقصد:** WhatsApp اور Telegram کا متبادل جو روزمرہ چیٹ اور کاروباری لین دین، بوٹس، AI ایجنٹس، نو-کوڈ فلو/ٹیمپلیٹس، اور جعلی پیغام روکنے کے نظام کو یکجا کرے۔
- **بنیادی ٹیکنالوجی فیصلہ:**
  - **سرور:** Go (لاکھوں کنکشن، ایک فائل deploy)
  - **ایپ:** Flutter (Android، iOS، desktop، web)
  - **ایڈمن پینل اور فلو بلڈر:** Gogal Studio (Go، Fiber، PostgreSQL)
  - **باقی اسٹیک:** PostgreSQL (بعد میں پیغامات کے لیے ScyllaDB)، NATS + Redis، MinIO، Temporal (فلوز)، Centrifugo (ابتدائی WebSocket گیٹ وے)، **`libsignal` + `OpenMLS`** (شروع سے ہر چیٹ میں E2EE)، LiveKit (وائس/ویڈیو کال)، TypeScript & Python Bot SDK۔
- **7 بنیادی خصوصیات:**
  1. **روزمرہ چیٹ:** 1:1، گروپ (ٹاپکس کے ساتھ)، چینل، وائس نوٹ، فائلیں (2GB+)، اردو/عربی/انگریزی RTL، آف لائن قطار۔
  2. **کاروباری اکاؤنٹ اور بوٹ:** مشترکہ inbox، بوٹ سے انسان کو handoff، لیبلز (نیا/جاری/مکمل)، opt-in براڈکاسٹ، تصدیق شدہ بیج۔
  3. **جعلی پیغام/لنک سے تحفظ اور لین دین:** ڈیجیٹل دستخط شدہ کارڈ (آرڈر، انوائس، رسید)، فون پر ہی لنک ڈومین چیک (پیغام سرور کو نہیں جاتا)، آگے کے پیغام کا نشان۔ بعد میں JazzCash/Easypaisa/Raast۔
  4. **نو-کوڈ فلو اور ٹیمپلیٹس:** دکان، کلینک، اسکول/مدرسہ، کتاب فروش، پراپرٹی ڈیلر، ریسٹورنٹ کے لیے تیار ٹیمپلیٹس، شیڈولڈ کام۔
  5. **ویب سائٹ/دکان/ERP کنیکٹرز:** WordPress، WooCommerce، Shopify، mini store، ERPNext (دستخط شدہ انوائس کارڈز)، webhooks، REST API، MCP۔
  6. **والٹ اور ایجنٹ:** ٹیگ شدہ والٹ (ایجنٹ اسی سے جواب دے)، معلومات جمع کرنے والا ایجنٹ (روزانہ خلاصہ/آڈیو)، MCP سرور۔
  7. **اپنا AI ماڈل (`LLM Gateway`):** OpenAI، Anthropic، Google، OpenRouter، Ollama۔ تین طریقے: کریڈٹ، اپنی API key (Vault/KMS میں خفیہ)، یا اپنا سرور۔ بیرونی ماڈل کو پیغام جانے پر صاف اطلاع اور صارف کی اجازت۔
- **ڈویلپر پورٹل اور حدود:** BotFather جیسا پورٹل (`developers.yourapp.com`)۔ نجی گروپ 1,000 ارکان (E2EE/MLS)، بڑا گروپ 200,000 (غیر خفیہ)، چینل لامحدود (غیر خفیہ)۔
- **انفراسٹرکچر مرحلے:** ابتدا میں موجودہ VPS (Hostinger KVM 4، 16GB، Docker Compose)؛ لانچ پر 2–3 سرور؛ لاکھوں صارفین پر Kubernetes (DOKS)۔
- **دوسرے منصوبوں سے تعلق:**
  - **Door App:** ضم نہیں ہوگی، Bot API کے ذریعے الگ سرور والی جڑی mini-app رہے گی۔
  - **Islamic Library (مکتبہ علمیہ) اور Book Marketplace:** الگ ایپس رہیں گی؛ صرف ان کے چینل اور بوٹ چیٹ ایپ پر ہوں گے۔
- **باقی فیصلے (چیٹ ایپ):** نام/ڈومین، پہلا ملک و کاروبار، کمائی کا ماڈل، Door App روڈ میپ کا Frappe پر اپ ڈیٹ، پہلی ٹیم، اور ادائیگی کا پہلا گیٹ وے۔

---

## حصہ 3: مکتبہ علمیہ (`Maktaba Ilmia`) کے ساتھ تعلق اور اہم نکات

1. **بیک اینڈ کا انتخاب (موازنہ):**
   - `MASTER_PLAN.md` (26 دسمبر 2026) اور `WORKER_INSTRUCTIONS_PHASE1_FRAPPE.md` → **Frappe + Qdrant + Gemini 2.5 Flash/Pro**
   - پرانا `library-platform` → **Django + Next.js** (صرف حوالے کے لیے)
   - `Galaxy Framework` → ابھی خود فیز 1 (Studio/Builder/Installer) میں ہے؛ جب تیار ہو تو مکتبہ علمیہ کو اس پر منتقل کرنے پر غور ہو سکتا ہے، فی الحال الگ۔
   - `Chat App` → **Go + Flutter** کا الگ مواصلاتی ایکوسسٹم؛ مکتبہ علمیہ اس پر صرف چینل/بوٹ کے ذریعے جڑے گا۔
2. **مشترکہ اصول جو تمام دستاویزات میں یکساں ہیں:**
   - **AI کی حد:** انسانی تصدیق کے بغیر کوئی حتمی/مذہبی/حساس فیصلہ نہیں (`D-17` Galaxy میں صرف مسودے؛ Master Plan میں 70% عالم + 30% AI)۔
   - **موبائل اور زبان:** Flutter (`D-19`) اور اردو/عربی/انگریزی کی مکمل RTL سپورٹ۔
   - **سیکیورٹی اور سرور:** گِٹ میں کوئی راز نہیں؛ سرور پر ہر قدم مالک کی واضح اجازت سے؛ Frappe/Bench اور Galaxy Core ہمیشہ الگ رہیں گے۔
3. **چیٹ ایپ کے حوالے سے نوٹ:** Galaxy Framework کے دستاویزات میں چیٹ (E2EE) کو `D-05` میں مؤخر لکھا گیا ہے، جبکہ `چیٹ ایپ — مکمل منصوبہ.md` (26 دسمبر 2026) ایک الگ مکمل Go+Flutter پروڈکٹ پلان ہے جو Galaxy سے آزادانہ ترتیب دیا گیا ہے۔
