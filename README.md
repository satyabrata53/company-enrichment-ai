# Company Intelligence & Enrichment Platform

AI-powered company enrichment app built with Flask, SQLite, BeautifulSoup, Requests, and Groq.

live link - https://company-enrichment-ai-haaz.onrender.com/

## Features

- Accepts company website URLs.
- Scrapes the homepage plus the most relevant internal pages.
- Scores About, Contact, Services, Solutions, Company, and Products pages.
- Extracts website name, company name, email, phone, and address with conservative regex and heuristics.
- Sends cleaned, size-limited business context to Groq for strict JSON insights.
- Stores every result in SQLite.
- Provides a Flask API, single-page frontend, Colab notebook, and Render deployment files.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Set `GROQ_API_KEY` in your environment or `.env`. The app still runs without it, but insight fields return `N/A`.

## Run Locally

```bash
python app.py
```

Open `http://localhost:5000`.

## API

### POST `/enrich`

Request:

```json
{
  "url": "https://example.com"
}
```

Response:

```json
{
  "website_name": "",
  "company_name": "",
  "address": "",
  "mobile_number": "",
  "mail": [],
  "core_service": "",
  "target_customer": "",
  "probable_pain_point": "",
  "outreach_opener": ""
}
```

### GET `/results`

Returns all stored enriched companies.

## Render Deployment

1. Push this repository to GitHub.
2. Create a new Render Web Service from the repo.
3. Use `render.yaml` or set:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
4. Add environment variables:
   - `GROQ_API_KEY`
   - `GROQ_MODEL=llama-3.1-8b-instant`
5. Deploy.

## Project Structure

```text
.
├── app.py
├── scraper.py
├── ai_engine.py
├── database.py
├── utils.py
├── requirements.txt
├── runtime.txt
├── .env.example
├── Procfile
├── render.yaml
├── templates/
│   └── index.html
├── static/
│   ├── style.css
│   └── script.js
├── colab/
│   └── company_enrichment.ipynb
└── README.md
```
