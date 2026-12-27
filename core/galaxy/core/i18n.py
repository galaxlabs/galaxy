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
