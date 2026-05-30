import json
import sqlite3
from pathlib import Path

from utils import coerce_result_schema

DB_PATH = Path("companies.db")


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                website_name TEXT NOT NULL,
                company_name TEXT,
                address TEXT,
                mobile_number TEXT,
                mail TEXT,
                core_service TEXT,
                target_customer TEXT,
                probable_pain_point TEXT,
                outreach_opener TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def save_company(company: dict) -> int:
    data = coerce_result_schema(company)
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO companies (
                website_name, company_name, address, mobile_number, mail,
                core_service, target_customer, probable_pain_point, outreach_opener
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["website_name"],
                data["company_name"],
                data["address"],
                data["mobile_number"],
                json.dumps(data["mail"]),
                data["core_service"],
                data["target_customer"],
                data["probable_pain_point"],
                data["outreach_opener"],
            ),
        )
        return int(cursor.lastrowid)


def get_all_companies() -> list[dict]:
    init_db()
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM companies ORDER BY created_at DESC, id DESC"
        ).fetchall()
    companies = []
    for row in rows:
        item = dict(row)
        created_at = item.pop("created_at", None)
        try:
            item["mail"] = json.loads(item.get("mail") or "[]")
        except json.JSONDecodeError:
            item["mail"] = []
        enriched = coerce_result_schema(item)
        enriched["created_at"] = created_at or ""
        companies.append(enriched)
    return companies
