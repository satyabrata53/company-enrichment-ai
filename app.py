import logging
import os

from flask import Flask, jsonify, render_template, request
from dotenv import load_dotenv

from database import get_all_companies, init_db, save_company
from utils import DEFAULT_RESULT, normalize_url

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

app = Flask(__name__)
app.json.sort_keys = False
init_db()


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


@app.post("/enrich")
def enrich():
    payload = request.get_json(silent=True) or {}
    url = normalize_url(payload.get("url", ""))
    website_name = str(payload.get("website_name", "") or "").strip()
    if not url:
        return jsonify({"error": "A valid url is required."}), 400

    try:
        from scraper import (
            build_business_context,
            extract_basic_company_data,
            scrape_company_site,
        )
        from ai_engine import generate_business_insights, _empty_insights
        from utils import coerce_result_schema

        pages = scrape_company_site(url)
        if not pages:
            return jsonify({
                "error": (
                    "Could not retrieve any pages from that URL. "
                    "The site may be blocking automated access, "
                    "require JavaScript to render, or be unreachable. "
                    "Try a different company URL."
                )
            }), 422

        base_data = extract_basic_company_data(url, pages)
        context = build_business_context(pages)
        insights = generate_business_insights(context, base_data) if context else _empty_insights()
        result = coerce_result_schema({**base_data, **insights})
        if website_name:
            result["website_name"] = website_name

        save_company(result)
        return jsonify(result)

    except Exception as exc:
        logging.exception("Unhandled error during enrichment: %s", exc)
        return jsonify({"error": "Enrichment failed unexpectedly. Please try again."}), 500


@app.get("/results")
def results():
    try:
        companies = get_all_companies()
        strict_results = [
            {key: company.get(key, DEFAULT_RESULT[key]) for key in DEFAULT_RESULT}
            for company in companies
        ]
        return jsonify(strict_results)
    except Exception as exc:
        logging.exception("Failed to load results: %s", exc)
        return jsonify({"error": "Could not load results."}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
