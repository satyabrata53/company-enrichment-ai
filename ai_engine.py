import json
import logging
import os
import re

from groq import Groq

from utils import coerce_result_schema

LOGGER = logging.getLogger(__name__)

INSIGHT_KEYS = (
    "core_service",
    "target_customer",
    "probable_pain_point",
    "outreach_opener",
)


def _empty_insights() -> dict:
    return {key: "N/A" for key in INSIGHT_KEYS}


def _trim_context(context: str, max_chars: int = 4000) -> str:
    """Trim context to stay well under token limits for the free Groq tier."""
    if len(context) <= max_chars:
        return context
    return context[:max_chars].rsplit(" ", 1)[0] + "..."


def generate_business_insights(context: str, base_data: dict) -> dict:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        LOGGER.warning("GROQ_API_KEY is not configured; returning N/A insights.")
        return _empty_insights()

    # Trim context to stay within the free Groq token limit (6k TPM)
    trimmed_context = _trim_context(context, max_chars=4000)

    prompt = f"""Use only the provided website information. Never invent facts or contact details.
If a field cannot be confidently inferred, return "N/A".
Respond with ONLY a valid JSON object containing exactly these 4 keys:
core_service, target_customer, probable_pain_point, outreach_opener

Known data: {json.dumps(base_data, ensure_ascii=False)}

Website content:
{trimmed_context}""".strip()

    try:
        client = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a B2B analyst. Extract company insights as a compact JSON object. "
                        "Keep each field under 120 characters. Output only JSON, no extra text."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=500,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        parsed = json.loads(content)
        return {key: str(parsed.get(key) or "N/A").strip() for key in INSIGHT_KEYS}
    except json.JSONDecodeError as exc:
        LOGGER.warning("Groq returned invalid JSON: %s", exc)
        return _empty_insights()
    except Exception as exc:
        LOGGER.exception("Groq insight generation failed: %s", exc)
        return _empty_insights()


def enrich_company(url: str) -> dict:
    from scraper import build_business_context, extract_basic_company_data, scrape_company_site

    pages = scrape_company_site(url)
    base_data = extract_basic_company_data(url, pages) if pages else coerce_result_schema({})
    context = build_business_context(pages)
    insights = generate_business_insights(context, base_data) if context else _empty_insights()
    return coerce_result_schema({**base_data, **insights})
