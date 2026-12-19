"""Try a mailbox's settings before saving them: log in to SMTP and to IMAP,
send nothing, and say in plain words what went wrong. The password is used for
the login only; it is never returned or logged.
"""

from __future__ import annotations

import asyncio
import imaplib
import ipaddress
import socket
import ssl

import aiosmtplib

TIMEOUT = 15


def _public_host(host: str) -> str:
    """"" when ``host`` resolves only to public addresses, else the reason."""
    host = (host or "").strip()
    if not host or any(c in host for c in " /\\@"):
        return "That server name doesn't look right."
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return f"Can't find a server called {host}. Check the spelling."
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            return "That server is on a private network, which Sellbird won't connect to."
    return ""


def smtp_reason(error: Exception) -> str:
    text = str(error).lower()
    if isinstance(error, aiosmtplib.SMTPAuthenticationError) or "authentication" in text or "535" in text:
        return ("The server refused the login. Use an app password (not your normal one) "
                "and check the username is the full email address.")
    if "553" in text and "relay" in text:
        return ("The server doesn't let this login send from that address. Send from the same address "
                "you log in with, or one of its aliases.")
    if isinstance(error, (aiosmtplib.SMTPConnectTimeoutError, asyncio.TimeoutError, TimeoutError)):
        return "The server didn't answer in time. Check the host and port; some networks block mail ports."
    if isinstance(error, (aiosmtplib.SMTPConnectError, ConnectionError, OSError)):
        return "Couldn't connect. Check the host and port (587 for most, 465 for SSL)."
    return f"The server said no: {str(error)[:160]}"


async def _smtp(host, port, user, password) -> dict:
    try:
        client = aiosmtplib.SMTP(hostname=host, port=port, timeout=TIMEOUT,
                                 use_tls=(port == 465), start_tls=(port != 465) and None)
        await client.connect()
        await client.login(user, password)
        await client.quit()
        return {"ok": True}
    except Exception as e:  # any failure is a reason to show, never a crash
        return {"ok": False, "problem": smtp_reason(e)}


def _imap_blocking(host, port, user, password) -> dict:
    try:
        conn = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT)
        try:
            conn.login(user, password)
            conn.logout()
        except imaplib.IMAP4.error as e:
            from sellbird.integrations.smtp_mail import imap_problem
            return {"ok": False, "problem": imap_problem(user, e)}
        return {"ok": True}
    except (OSError, imaplib.IMAP4.error) as e:
        return {"ok": False, "problem": f"Couldn't reach the IMAP server: {str(e)[:120]}"}


async def test_connection(*, smtp_host: str, smtp_port: int, username: str, password: str,
                          imap_host: str = "", imap_port: int = 993) -> dict:
    """{"ok": bool, "smtp": {...}, "imap": {...}}; IMAP is how replies are read."""
    imap_host = imap_host or smtp_host
    for host in {smtp_host, imap_host}:
        why = _public_host(host)
        if why:
            bad = {"ok": False, "problem": why}
            return {"ok": False, "smtp": bad, "imap": bad}
    if not username or not password:
        bad = {"ok": False, "problem": "Enter the email address and the password first."}
        return {"ok": False, "smtp": bad, "imap": bad}
    smtp = await _smtp(smtp_host, int(smtp_port or 587), username, password)
    imap = await asyncio.to_thread(_imap_blocking, imap_host, int(imap_port or 993), username, password)
    return {"ok": smtp["ok"] and imap["ok"], "smtp": smtp, "imap": imap}
