"""Protección anti-SSRF: toda URL de terceros se valida antes de usarse."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https"})
ALLOWED_PORTS = frozenset({None, 80, 443})

Resolver = Callable[[str], list[str]]


class SecuritySSRFError(ValueError):
    """La URL apunta a un destino no permitido (esquema, puerto o red privada)."""


def _system_resolver(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise SecuritySSRFError(f"No se pudo resolver el host: {exc}") from exc
    return [str(i[4][0]) for i in infos]


def _is_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # `not is_global` cubre loopback, privadas (10/8, 172.16/12, 192.168/16),
    # link-local (169.254/16, metadata cloud), CGNAT, reservadas y multicast.
    return (not ip.is_global) or ip.is_multicast


def validate_public_url(url: str, resolver: Resolver | None = None) -> str:
    """Devuelve la URL si es segura; lanza `SecuritySSRFError` si no.

    Nota: Nimbleway descarga la página desde su infraestructura, no desde la
    nuestra. Aun así validamos para no enviar a un tercero URLs internas y
    para que el mismo control proteja cualquier fetch directo futuro.
    """
    parts = urlsplit((url or "").strip())
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise SecuritySSRFError(f"Esquema no permitido: {parts.scheme or '(vacío)'!r}")
    host = parts.hostname
    if not host:
        raise SecuritySSRFError("URL sin host")
    if parts.username or parts.password:
        raise SecuritySSRFError("URL con credenciales embebidas")
    try:
        port = parts.port
    except ValueError as exc:
        raise SecuritySSRFError("Puerto inválido") from exc
    if port not in ALLOWED_PORTS:
        raise SecuritySSRFError(f"Puerto no permitido: {port}")

    try:
        addrs = [str(ipaddress.ip_address(host))]  # host es una IP literal
    except ValueError:
        addrs = (resolver or _system_resolver)(host)
    if not addrs:
        raise SecuritySSRFError("El host no resuelve a ninguna dirección")
    for addr in addrs:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError as exc:
            raise SecuritySSRFError("Dirección resuelta inválida") from exc
        if _is_blocked(ip):
            raise SecuritySSRFError("El host resuelve a una red privada o reservada")
    return url.strip()
