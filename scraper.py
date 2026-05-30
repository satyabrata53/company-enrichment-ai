import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urljoin, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from utils import (
    clamp_text,
    coerce_result_schema,
    dedupe_preserve_order,
    normalize_url,
    normalize_whitespace,
    website_name_from_url,
)

LOGGER = logging.getLogger(__name__)

RELEVANT_KEYWORDS = (
    "about",
    "about-us",
    "company",
    "contact",
    "contact-us",
    "services",
    "service",
    "solutions",
    "what-we-do",
    "products",
    "team",
    "our-story",
    "mission",
    "overview",
    "platform",
)

USER_AGENTS = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
]


def _make_headers() -> dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "max-age=0",
    }


BOT_CHALLENGE_RE = re.compile(
    r"cloudflare|cf-browser-verification|cf-chl-|checking your browser|"
    r"just a moment|attention required|ddos-guard|captcha|access denied",
    re.IGNORECASE,
)

EMAIL_RE = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?:\+\d{1,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-])?\d{3,4}[\s.\-]\d{4,5}"
)
ADDRESS_HINT_RE = re.compile(
    r"\b(address|headquarters|head office|registered office|location|visit us)\b",
    re.IGNORECASE,
)
# Street address pattern: number + street name + street type
STREET_RE = re.compile(
    r"\d{1,5}[,.]?\s+[A-Za-z]{2,}(?:[\s,]+[A-Za-z]{2,}){1,5}[,.]?\s+"
    r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Way|Place|Pl|Floor|Suite|Ste)\.?",
    re.IGNORECASE,
)


@dataclass
class PageContent:
    url: str
    title: str
    text: str
    raw_html: str
    footer_text: str = field(default="")


def _looks_like_bot_challenge(html: str) -> bool:
    if not html:
        return False
    snippet = html[:5000]
    return bool(BOT_CHALLENGE_RE.search(snippet))


def _is_html_response(content_type: str) -> bool:
    return (
        "text/html" in content_type
        or "application/xhtml" in content_type
        or not content_type
    )


def _fetch_with_curl_cffi(url: str, timeout: int = 15) -> str:
    """Fallback fetcher using curl_cffi to bypass Cloudflare / bot-protection."""
    try:
        from curl_cffi import requests as cffi_requests
        headers = _make_headers()
        response = cffi_requests.get(
            url,
            impersonate="chrome124",
            headers=headers,
            timeout=timeout,
            allow_redirects=True,
        )
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if not _is_html_response(content_type):
            LOGGER.info("Skipping non-HTML curl_cffi response from %s: %s", url, content_type)
            return ""
        if _looks_like_bot_challenge(response.text):
            LOGGER.warning("curl_cffi still received a bot-protection page for %s.", url)
            return ""
        return response.text
    except ImportError:
        LOGGER.debug("curl_cffi not available; skipping TLS-impersonation fallback.")
        return ""
    except Exception as exc:
        LOGGER.warning("curl_cffi fallback failed for %s: %s", url, exc)
        return ""


def fetch_html(url: str, timeout: int = 15, retries: int = 2) -> str:
    last_error = None
    for attempt in range(retries + 1):
        try:
            response = requests.get(
                url,
                headers=_make_headers(),
                timeout=timeout,
                allow_redirects=True,
            )
            # Bot-protection block — retry immediately with curl_cffi TLS impersonation
            if response.status_code in (403, 429, 503):
                LOGGER.info(
                    "Got %s from %s; retrying with TLS impersonation.",
                    response.status_code, url,
                )
                html = _fetch_with_curl_cffi(url, timeout=timeout)
                if html:
                    return html
                response.raise_for_status()
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if not _is_html_response(content_type):
                LOGGER.info("Skipping non-HTML response from %s: %s", url, content_type)
                return ""
            if _looks_like_bot_challenge(response.text):
                LOGGER.info(
                    "Detected bot-protection challenge from %s; retrying with TLS impersonation.",
                    url,
                )
                html = _fetch_with_curl_cffi(url, timeout=timeout)
                if html:
                    return html
                return ""
            return response.text
        except requests.RequestException as exc:
            last_error = exc
            html = _fetch_with_curl_cffi(url, timeout=timeout)
            if html:
                return html
            LOGGER.warning("Fetch attempt %s failed for %s: %s", attempt + 1, url, exc)
            time.sleep(random.uniform(0.8, 2.0) * (attempt + 1))
    LOGGER.error("Failed to fetch %s: %s", url, last_error)
    return ""


def make_soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, "lxml")
    except Exception:
        return BeautifulSoup(html, "html.parser")


def clean_text_from_html(html: str) -> tuple[str, str, str]:
    """Returns (title, main_text, footer_text)."""
    soup = make_soup(html)
    title = normalize_whitespace(soup.title.get_text(" ")) if soup.title else ""

    # Extract footer text BEFORE removing it — addresses often live here
    footer_parts = []
    for footer in soup.select("footer, [role='contentinfo'], [id*='footer' i], [class*='footer' i]"):
        footer_parts.append(normalize_whitespace(footer.get_text(" ")))

    for selector in (
        "script",
        "style",
        "head",
        "noscript",
        "svg",
        "nav",
        "footer",
        "form",
        "[role='navigation']",
        "[role='contentinfo']",
        "[aria-label*='cookie' i]",
        "[class*='cookie' i]",
        "[id*='cookie' i]",
        "[class*='banner' i]",
    ):
        for tag in soup.select(selector):
            tag.decompose()
    text = normalize_whitespace(soup.get_text(" "))
    return title, text, " ".join(footer_parts)


def canonicalize_internal_link(base_url: str, href: str) -> str:
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
        return ""
    absolute = urljoin(base_url, href)
    parsed_base = urlparse(base_url)
    parsed = urlparse(absolute)
    if parsed.netloc.replace("www.", "") != parsed_base.netloc.replace("www.", ""):
        return ""
    clean = parsed._replace(fragment="", query="")
    return urlunparse(clean).rstrip("/")


def extract_internal_links(base_url: str, html: str) -> list[str]:
    soup = make_soup(html)
    links = [
        canonicalize_internal_link(base_url, tag.get("href", ""))
        for tag in soup.find_all("a", href=True)
    ]
    return dedupe_preserve_order(link for link in links if link)


def link_score(url: str) -> int:
    path = urlparse(url).path.lower().strip("/")
    if not path:
        return 0
    path_tokens = re.split(r"[-_/]+", path)
    score = 0
    for keyword in RELEVANT_KEYWORDS:
        keyword_tokens = keyword.split("-")
        if keyword in path:
            score += 10
        if any(token in path_tokens for token in keyword_tokens):
            score += 4
    if score > 0 and len(path_tokens) <= 2:
        score += 2
    return score


def select_relevant_links(home_url: str, links: Iterable[str], max_pages: int = 3) -> list[str]:
    scored = sorted(
        ((link_score(link), link) for link in links if normalize_url(link) != home_url),
        key=lambda item: (-item[0], len(urlparse(item[1]).path), item[1]),
    )
    return [link for score, link in scored if score > 0][:max_pages]


def scrape_page(url: str) -> PageContent | None:
    html = fetch_html(url)
    if not html:
        return None
    title, text, footer_text = clean_text_from_html(html)
    return PageContent(url=url, title=title, text=text, raw_html=html, footer_text=footer_text)


COMMON_PATHS = (
    "about", "about-us", "about/company", "company", "who-we-are",
    "contact", "contact-us", "services", "solutions", "what-we-do",
    "our-story", "mission", "team", "overview",
)


def try_common_pages(home_url: str, max_pages: int = 3) -> list[PageContent]:
    """Try well-known paths when JS-heavy sites yield no discoverable links."""
    parsed = urlparse(home_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    found = []
    for path in COMMON_PATHS:
        if len(found) >= max_pages:
            break
        url = f"{base}/{path}"
        page = scrape_page(url)
        if page and page.text and len(page.text) > 200:
            found.append(page)
    return found


def scrape_company_site(url: str) -> list[PageContent]:
    home_url = normalize_url(url)
    if not home_url:
        return []
    homepage = scrape_page(home_url)
    if not homepage:
        return []
    links = extract_internal_links(home_url, homepage.raw_html)
    selected = select_relevant_links(home_url, links)
    pages = [homepage]

    if selected:
        for link in selected:
            page = scrape_page(link)
            if page and page.text:
                pages.append(page)
    else:
        # No links found — JS-rendered SPA. Try common paths directly.
        LOGGER.info("No links discovered on %s; trying common page paths.", home_url)
        pages.extend(try_common_pages(home_url))

    return pages[:4]


def extract_emails(text: str) -> list[str]:
    return dedupe_preserve_order(EMAIL_RE.findall(text))


def extract_phones(text: str) -> list[str]:
    candidates = PHONE_RE.findall(text)
    cleaned = []
    for candidate in candidates:
        digits = re.sub(r"\D", "", candidate)
        if 10 <= len(digits) <= 15:
            cleaned.append(normalize_whitespace(candidate))
    return dedupe_preserve_order(cleaned)


def extract_contact_from_jsonld(html: str) -> dict:
    """Parse schema.org JSON-LD blocks for address, phone, email."""
    result = {"address": "", "phone": "", "emails": []}
    soup = make_soup(html)
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "{}")
            if isinstance(data, list):
                data = data[0] if data else {}
            # Flatten @graph if present
            if "@graph" in data:
                for node in data["@graph"]:
                    _merge_jsonld_contact(node, result)
            else:
                _merge_jsonld_contact(data, result)
        except Exception:
            continue
    return result


def _merge_jsonld_contact(data: dict, result: dict) -> None:
    """Extract address/phone/email from a single JSON-LD node."""
    # Address
    if not result["address"]:
        addr = data.get("address") or data.get("location") or {}
        if isinstance(addr, str) and len(addr) > 10:
            result["address"] = addr
        elif isinstance(addr, dict):
            parts = filter(None, [
                addr.get("streetAddress", ""),
                addr.get("addressLocality", ""),
                addr.get("addressRegion", ""),
                addr.get("postalCode", ""),
                addr.get("addressCountry", ""),
            ])
            combined = ", ".join(parts)
            if combined:
                result["address"] = combined

    # Phone
    if not result["phone"]:
        phone = data.get("telephone") or data.get("phone") or ""
        if phone:
            result["phone"] = str(phone).strip()

    # Email
    email = data.get("email") or ""
    if email and "@" in str(email):
        result["emails"].append(str(email).strip())


def extract_contact_from_links(html: str) -> tuple[list[str], list[str]]:
    """Extract emails and phone numbers from mailto: and tel: href links."""
    soup = make_soup(html)
    emails, phones = [], []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("mailto:"):
            addr = href[7:].split("?")[0].strip()
            if addr and "@" in addr:
                emails.append(addr)
        elif href.startswith("tel:"):
            number = re.sub(r"[^\d+\-\s().]", "", href[4:]).strip()
            digits = re.sub(r"\D", "", number)
            if 7 <= len(digits) <= 15:
                phones.append(number)
    return dedupe_preserve_order(emails), dedupe_preserve_order(phones)


def extract_address(text: str) -> str:
    """Extract an address from plain text using keyword hints or street patterns."""
    sentences = re.split(r"(?<=[.!?])\s+|\s{2,}", text)
    # Pass 1: keyword-hinted sentences
    for sentence in sentences:
        sentence = normalize_whitespace(sentence)
        if ADDRESS_HINT_RE.search(sentence) and 15 <= len(sentence) <= 280:
            return sentence
    # Pass 2: street address pattern (number + street type)
    for sentence in sentences:
        sentence = normalize_whitespace(sentence)
        if STREET_RE.search(sentence) and 10 <= len(sentence) <= 200:
            return sentence
    return ""


def extract_company_name(pages: list[PageContent], url: str) -> str:
    if pages:
        title = pages[0].title
        if title:
            title = re.split(r"\s+[-|]\s+", title)[0].strip()
            if title:
                return title
    hostname = website_name_from_url(url)
    return hostname.split(".")[0].replace("-", " ").title() if hostname else ""


def build_business_context(pages: list[PageContent], max_chars: int = 12000) -> str:
    blocks = []
    for page in pages:
        if page.text:
            blocks.append(f"URL: {page.url}\nTITLE: {page.title}\nCONTENT: {page.text}")
    return clamp_text("\n\n".join(blocks), max_chars=max_chars)


def extract_basic_company_data(url: str, pages: list[PageContent]) -> dict:
    combined_text = " ".join(page.text for page in pages)
    combined_footer = " ".join(page.footer_text for page in pages)
    all_html = " ".join(page.raw_html for page in pages[:2])  # limit HTML scan to first 2 pages

    # 1. JSON-LD structured data (most reliable source)
    jsonld = extract_contact_from_jsonld(all_html)

    # 2. mailto: / tel: links directly from HTML
    link_emails, link_phones = extract_contact_from_links(all_html)

    # 3. Regex extraction from visible text + footer text
    full_text = combined_text + " " + combined_footer
    text_emails = extract_emails(full_text)
    text_phones = extract_phones(full_text)

    # Merge: JSON-LD > links > text regex
    all_emails = dedupe_preserve_order(jsonld["emails"] + link_emails + text_emails)
    phone = jsonld["phone"] or (link_phones[0] if link_phones else "") or (text_phones[0] if text_phones else "")

    # Address: JSON-LD first, then footer text, then full text
    address = (
        jsonld["address"]
        or extract_address(combined_footer)
        or extract_address(combined_text)
    )

    result = coerce_result_schema(
        {
            "website_name": website_name_from_url(url),
            "company_name": extract_company_name(pages, url),
            "address": address,
            "mobile_number": phone,
            "mail": all_emails,
        }
    )
    return result
