"""SQLite en modo WAL: persistencia e idempotencia de leads."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from src.core.models import Lead
from src.core.status import LeadStatus

# Dominios que no identifican a un negocio (redes, portales, agregadores):
# no sirven como clave de deduplicación secundaria.
SHARED_DOMAINS = frozenset(
    {
        "facebook.com", "instagram.com", "linktr.ee", "wa.me", "wixsite.com",
        "google.com", "fincaraiz.com.co", "metrocuadrado.com", "ciencuadras.com",
        "mercadolibre.com.co", "youtube.com", "tiktok.com", "linkedin.com",
    }
)  # fmt: skip

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id TEXT NOT NULL,
    place_id TEXT NOT NULL,
    name TEXT NOT NULL,
    address TEXT, city TEXT, zone TEXT,
    country_code TEXT NOT NULL,
    website_url TEXT,
    normalized_domain TEXT,
    emails_json TEXT NOT NULL DEFAULT '[]',
    phone_raw TEXT,
    primary_phone_e164 TEXT,
    phone_type TEXT NOT NULL,
    primary_whatsapp_candidate TEXT,
    landline_e164 TEXT,
    instagram_url TEXT,
    has_whatsapp_widget INTEGER NOT NULL DEFAULT 0,
    uses_external_portals_only INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    enrichment_status TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    UNIQUE (workspace_id, place_id)
);
CREATE INDEX IF NOT EXISTS idx_leads_domain ON leads (workspace_id, normalized_domain);
CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads (workspace_id, primary_phone_e164);
"""


def normalize_domain(url: str | None) -> str | None:
    if not url:
        return None
    host = (urlsplit(url if "//" in url else f"//{url}").hostname or "").lower()
    host = host.removeprefix("www.")
    return host or None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class LeadStore:
    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def count(self, workspace_id: str, status: LeadStatus | None = None) -> int:
        sql, args = "SELECT COUNT(*) FROM leads WHERE workspace_id=?", [workspace_id]
        if status:
            sql += " AND status=?"
            args.append(status.value)
        return int(self.conn.execute(sql, args).fetchone()[0])

    def find_existing(self, lead: Lead) -> int | None:
        """id del lead existente: por place_id, luego dominio, luego teléfono."""
        ws = lead.workspace_id
        row = self.conn.execute(
            "SELECT id FROM leads WHERE workspace_id=? AND place_id=?", (ws, lead.place_id)
        ).fetchone()
        if row:
            return int(row["id"])
        if lead.normalized_domain and lead.normalized_domain not in SHARED_DOMAINS:
            row = self.conn.execute(
                "SELECT id FROM leads WHERE workspace_id=? AND normalized_domain=?",
                (ws, lead.normalized_domain),
            ).fetchone()
            if row:
                return int(row["id"])
        if lead.primary_phone_e164:
            row = self.conn.execute(
                "SELECT id FROM leads WHERE workspace_id=? AND primary_phone_e164=?",
                (ws, lead.primary_phone_e164),
            ).fetchone()
            if row:
                return int(row["id"])
        return None

    def upsert(self, lead: Lead) -> bool:
        """Inserta o, si ya existe, solo refresca `last_seen_at`.

        Nunca toca `status` ni el resto de campos de un lead existente.
        Devuelve True si se insertó uno nuevo.
        """
        now = _now()
        with self.conn:
            existing = self.find_existing(lead)
            if existing is not None:
                self.conn.execute("UPDATE leads SET last_seen_at=? WHERE id=?", (now, existing))
                return False
            self.conn.execute(
                """INSERT INTO leads (workspace_id, place_id, name, address, city, zone,
                country_code, website_url, normalized_domain, emails_json, phone_raw,
                primary_phone_e164, phone_type, primary_whatsapp_candidate, landline_e164,
                instagram_url, has_whatsapp_widget, uses_external_portals_only, status,
                enrichment_status, first_seen_at, last_seen_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    lead.workspace_id, lead.place_id, lead.name, lead.address, lead.city,
                    lead.zone, lead.country_code, lead.website_url, lead.normalized_domain,
                    json.dumps(lead.emails), lead.phone_raw, lead.primary_phone_e164,
                    lead.phone_type.value, lead.primary_whatsapp_candidate, lead.landline_e164,
                    lead.instagram_url, int(lead.has_whatsapp_widget),
                    int(lead.uses_external_portals_only), lead.status.value,
                    lead.enrichment_status.value, now, now,
                ),
            )  # fmt: skip
            return True

    def get(self, workspace_id: str, place_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM leads WHERE workspace_id=? AND place_id=?", (workspace_id, place_id)
        ).fetchone()

    def set_status(self, workspace_id: str, place_id: str, status: LeadStatus) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE leads SET status=? WHERE workspace_id=? AND place_id=?",
                (status.value, workspace_id, place_id),
            )
