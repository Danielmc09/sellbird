"""The mailbox connection test: plain-language reasons, no email sent, no secrets echoed."""

import asyncio
import socket

import aiosmtplib

from sellbird import mail_test
from sellbird.mail_presets import PRESETS


def _public(monkeypatch):
    monkeypatch.setattr(mail_test.socket, "getaddrinfo",
                        lambda host, port: [(socket.AF_INET, 0, 0, "", ("93.184.216.34", 0))])


def test_presets_are_complete():
    ids = [p["id"] for p in PRESETS]
    assert "gmail" in ids and "other" in ids
    for p in PRESETS:
        if p["id"] != "other":
            assert p["smtp_host"] and p["imap_host"] and p["help"]


def test_private_and_bad_hosts_are_refused(monkeypatch):
    monkeypatch.setattr(mail_test.socket, "getaddrinfo",
                        lambda host, port: [(socket.AF_INET, 0, 0, "", ("10.0.0.5", 0))])
    assert "private network" in mail_test._public_host("mail.example.com")
    assert "doesn't look right" in mail_test._public_host("a b")
    res = asyncio.run(mail_test.test_connection(smtp_host="mail.example.com", smtp_port=587,
                                                username="a@example.com", password="x"))
    assert not res["ok"] and "private network" in res["smtp"]["problem"]


def test_missing_credentials_are_asked_for(monkeypatch):
    _public(monkeypatch)
    res = asyncio.run(mail_test.test_connection(smtp_host="mail.example.com", smtp_port=587,
                                                username="", password=""))
    assert not res["ok"] and "Enter the email address" in res["smtp"]["problem"]


def test_success_and_failure_reasons(monkeypatch):
    _public(monkeypatch)

    async def good(*a, **k):
        return {"ok": True}

    monkeypatch.setattr(mail_test, "_smtp", good)
    monkeypatch.setattr(mail_test, "_imap_blocking", lambda *a: {"ok": True})
    res = asyncio.run(mail_test.test_connection(smtp_host="mail.example.com", smtp_port=587,
                                                username="a@example.com", password="secret"))
    assert res["ok"] and "secret" not in str(res)

    monkeypatch.setattr(mail_test, "_imap_blocking",
                        lambda *a: {"ok": False, "problem": "IMAP login was refused"})
    res = asyncio.run(mail_test.test_connection(smtp_host="mail.example.com", smtp_port=587,
                                                username="a@example.com", password="secret"))
    assert not res["ok"] and res["smtp"]["ok"] and not res["imap"]["ok"]


def test_smtp_reasons_name_the_fix():
    assert "app password" in mail_test.smtp_reason(aiosmtplib.SMTPAuthenticationError(535, "bad"))
    assert "port" in mail_test.smtp_reason(aiosmtplib.SMTPConnectTimeoutError("slow"))
    assert "Couldn't connect" in mail_test.smtp_reason(ConnectionRefusedError())


def test_zoho_presets_use_the_right_servers():
    by_id = {p["id"]: p for p in PRESETS}
    assert (by_id["zoho"]["smtp_host"], by_id["zoho"]["imap_host"]) == ("smtp.zoho.com", "imap.zoho.com")
    assert (by_id["zoho_pro"]["smtp_host"], by_id["zoho_pro"]["imap_host"]) == ("smtppro.zoho.com", "imappro.zoho.com")
    assert by_id["zoho_eu"]["smtp_host"].endswith(".zoho.eu") and by_id["zoho_in"]["imap_host"].endswith(".zoho.in")
    assert all(by_id[k]["smtp_port"] == 587 and by_id[k]["imap_port"] == 993 for k in by_id if k.startswith("zoho"))


def test_zoho_relay_refusal_is_explained():
    err = aiosmtplib.SMTPSenderRefused(553, "553 Relaying disallowed", "a@example.com")
    assert "aliases" in mail_test.smtp_reason(err)
