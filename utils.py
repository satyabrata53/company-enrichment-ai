import re
from typing import Iterable
from urllib.parse import urlparse


DEFAULT_RESULT = {
    "website_name": "",
    "company_name": "",
    "address": "",
    "mobile_number": "",
    "mail": [],
    "core_service": "",
    "target_customer": "",
    "probable_pain_point": "",
    "outreach_opener": "",
}


def normalize_url(url: str) -> str:
    """Return a URL with a scheme and without surrounding whitespace."""
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = f"https://{cleaned}"
    return cleaned


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def website_name_from_url(url: str) -> str:
    hostname = urlparse(url).netloc.replace("www.", "")
    return hostname.split(":")[0]


def dedupe_preserve_order(values: Iterable[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        normalized = value.strip()
        key = normalized.lower()
        if normalized and key not in seen:
            seen.add(key)
            result.append(normalized)
    return result


def clamp_text(text: str, max_chars: int = 12000) -> str:
    text = normalize_whitespace(text)
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0]


def coerce_result_schema(data: dict | None) -> dict:
    result = DEFAULT_RESULT.copy()
    if isinstance(data, dict):
        for key in result:
            if key in data and data[key] is not None:
                result[key] = data[key]
    if not isinstance(result["mail"], list):
        result["mail"] = [result["mail"]] if result["mail"] else []
    result["mail"] = dedupe_preserve_order(str(item) for item in result["mail"])
    for key, value in list(result.items()):
        if key != "mail":
            result[key] = str(value) if value not in (None, []) else ""
    return result
