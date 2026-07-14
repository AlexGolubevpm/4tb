import html
import re

# Код вида ABC-123 / ABCD00123: 2-6 букв, опциональный дефис, 2-5 цифр.
CODE_RE = re.compile(r"\b([A-Za-z]{2,6})-?(\d{2,5})\b")


def extract_dvd_code(text: str | None) -> str | None:
    """Достаёт и нормализует DVD-код из строки: 'abc00123 Title' -> 'ABC-123'."""
    if not text:
        return None
    m = CODE_RE.search(text)
    if not m:
        return None
    letters, digits = m.group(1).upper(), m.group(2)
    # 'ABP00123' -> цифровая часть без ведущих нулей, но минимум 2 знака
    digits = digits.lstrip("0") or "0"
    if len(digits) < 2:
        digits = digits.zfill(2)
    return f"{letters}-{digits}"


def clean_text(value: str | None) -> str | None:
    """Разэкранирует HTML-сущности и схлопывает пробелы."""
    if not value:
        return None
    return re.sub(r"\s+", " ", html.unescape(value)).strip() or None
