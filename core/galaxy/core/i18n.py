"""Pure-core i18n & Urdu/RTL translation catalog (PUB-12)."""

from __future__ import annotations

RTL_LOCALES = frozenset({"ur", "ar", "fa", "he"})

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "ur": {
        "Home": "ہوم",
        "Save": "محفوظ کریں",
        "Cancel": "منسوخ کریں",
        "Submit": "جمع کریں",
        "Amend": "ترمیم کریں",
        "Delete": "حذف کریں",
        "Edit": "تبدیل کریں",
        "New": "نیا",
        "Search": "تلاش کریں",
        "Comments": "تبصرے",
        "Post": "ارسال کریں",
        "Upload": "اپلوڈ کریں",
        "Menu": "مینو",
        "Actions": "اعمال",
        "Reload": "دوبارہ لوڈ کریں",
        "Print": "پرنٹ",
        "Export": "ایکسپورٹ",
        "Import": "امپورٹ",
        "List": "فہرست",
        "Report": "رپورٹ",
        "Kanban": "کانبان",
        "Calendar": "کیلنڈر",
        "Settings": "ترتیبات",
        "Permissions": "اجازتیں",
        "Form": "فارم",
        "Fields": "فیلڈز",
        "Draft": "مسودہ",
        "Submitted": "جمع شدہ",
        "Cancelled": "منسوخ شدہ",
        "No results found": "کوئی نتیجہ نہیں ملا",
        "Sign out": "سائن آؤٹ",
        "Workspace": "ورک اسپیس",
        "Records": "ریکارڈز",
        "DocTypes": "ڈاک ٹائپس",
        "Setup Wizard": "سیٹ اپ وزرڈ",
        "Studio": "اسٹوڈیو",
        "Apps & Modules": "ایپس اور ماڈیولز",
        "New DocType": "نیا ڈاک ٹائپ",
        "Users & Roles": "صارفین اور کردار",
        "Workflows": "ورک فلو",
        "Print Formats": "پرنٹ فارمیٹس",
        "Query Reports": "کوئری رپورٹس",
        "Developer": "ڈیولپر",
        "Code Export": "کوڈ ایکسپورٹ",
        "OpenAPI 3.1": "اوپن اے پی آئی 3.1",
        "Parts Registry": "پارٹس رجسٹری",
        "Ops & Audit": "آپریشنز اور آڈٹ",
        "Console": "کنسول",
        "GitHub Repo": "گٹ ہب ریپو",
        "Dashboard": "ڈیش بورڈ",
        "System overview": "سسٹم کا جائزہ",
        "Runtime status": "رن ٹائم صورتحال",
        "Browse records": "ریکارڈز دیکھیں",
        "Applications": "ایپلیکیشنز",
        "Modules": "ماڈیولز",
        "Migrations": "مائیگریشنز",
        "Users": "صارفین",
        "Quick access": "فوری رسائی",
        "Shortcuts": "شارٹ کٹس",
        "Notifications": "اطلاعات",
        "No new notifications": "کوئی نئی اطلاع نہیں",
        "Dark mode": "ڈارک موڈ",
        "Light mode": "لائٹ موڈ",
        "Toggle theme": "تھیم تبدیل کریں",
        "Toggle sidebar": "سائیڈ بار دکھائیں/چھپائیں",
        "Search or jump to...": "تلاش کریں یا صفحہ کھولیں...",
        "Close": "بند کریں",
        "Back": "واپس",
        "Next": "اگلا",
        "Previous": "پچھلا",
        "Confirm": "تصدیق کریں",
        "Create": "بنائیں",
        "Update": "اپ ڈیٹ کریں",
        "Save draft": "مسودہ محفوظ کریں",
        "Preview changes": "تبدیلیاں دیکھیں",
        "Activate": "فعال کریں",
        "Open records": "ریکارڈز کھولیں",
        "View all": "سب دیکھیں",
    },
}


def is_rtl(locale: str) -> bool:
    code = (locale or "en").split("-", 1)[0].strip().lower()
    return code in RTL_LOCALES


def translate(text: str, locale: str = "en") -> str:
    """Return localized UI string for ``locale`` or the original English key."""
    code = (locale or "en").split("-", 1)[0].strip().lower()
    if code == "en":
        return text
    return _TRANSLATIONS.get(code, {}).get(text, text)
