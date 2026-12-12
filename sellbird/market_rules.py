"""What each market's cold-contact rule asks of an email, in plain words.

The code only *checks and reminds*. The words that go under an email
(``compliance.postal_address``, ``source_notice``, ``opt_out_line``) are the
operator's, and a market never writes them. These are working notes, not legal
advice: have them checked by a lawyer in each country.
"""

from __future__ import annotations

# rule -> what an email must carry: a postal address, a line saying where the
# address came from, and whether the law turns on consent.
REQUIRES = {
    "habeas_data": {"postal": False, "source": True, "consent": False},
    "lfpdppp": {"postal": False, "source": True, "consent": False},
    "ley_29733": {"postal": False, "source": True, "consent": False},
    "ley_19628": {"postal": False, "source": True, "consent": False},
    "ley_25326": {"postal": False, "source": True, "consent": False},
    "gdpr_lssi": {"postal": False, "source": True, "consent": False},
    "can_spam": {"postal": True, "source": False, "consent": False},
    "casl": {"postal": True, "source": False, "consent": True},
}

# Rules whose notice asks for the data controller and the policy link under the email.
DATA_POLICY_RULES = {"habeas_data"}

# Suggested wording the operator can copy into compliance.* (never applied for them).
SUGGESTED = {
    "es": {"source_notice": "Encontré tu correo en el sitio web de tu empresa.",
           "opt_out_line": "¿No te interesa? Respóndeme y no te escribo más.",
           "data_policy_line": "Responsable: [tu empresa]. Política de tratamiento de datos: https://tu-sitio.com/datos"},
    "en": {"source_notice": "I found your address on your company's website.",
           "opt_out_line": "Not interested? Just let me know and I won't email you again.",
           "data_policy_line": "Controller: [your company]. Data policy: https://your-site.com/data"},
}


def _spanish(config) -> bool:
    return str(getattr(getattr(config, "writer", None), "language", "") or "").lower().startswith("es")


def market_notice(config) -> str:
    """A reminder when the chosen market's rule needs something the config lacks, or ""."""
    icp = getattr(config, "icp", None)
    country = str(getattr(icp, "country_code", "") or "").lower()
    if not country:
        return ""
    try:
        from sellbird.markets import get_market
        market = get_market(country)
    except Exception:
        return ""
    need = REQUIRES.get(market.rule)
    if not need:
        return ""
    from sellbird.config import compliance_of
    compliance = compliance_of(config)
    es = _spanish(config)
    missing = []
    if need["postal"] and not compliance.postal_address.strip():
        missing.append("una dirección postal (compliance.postal_address)" if es
                       else "a postal address (compliance.postal_address)")
    if need["source"] and not compliance.source_notice.strip():
        missing.append("una línea que diga de dónde salió el correo (compliance.source_notice)" if es
                       else "a line saying where the address came from (compliance.source_notice)")
    if market.rule in DATA_POLICY_RULES and not compliance.data_policy_line.strip():
        missing.append("quién es el responsable de los datos y el enlace a tu política de tratamiento (compliance.data_policy_line)" if es
                       else "who is responsible for the data and a link to your data policy (compliance.data_policy_line)")
    parts = []
    if missing:
        parts.append(
            (f"Mercado {market.name} ({market.rule}): tus correos salen sin " if es
             else f"Market {market.name} ({market.rule}): your emails go out without ")
            + (" ni " if es else " or ").join(missing) + ".")
    if need["consent"]:
        parts.append("CASL exige consentimiento para correo comercial; revisa con tu abogado antes de enviar."
                     if es else "CASL requires consent for commercial email; check with your lawyer before sending.")
    return " ".join(parts)


def suggested_lines(config) -> dict:
    return SUGGESTED["es" if _spanish(config) else "en"]


def market_needs_postal(config) -> bool:
    """True unless the chosen market's rule says a postal address isn't required.

    No market chosen (or an unknown one) keeps the old behaviour: ask for one.
    """
    icp = getattr(config, "icp", None)
    country = str(getattr(icp, "country_code", "") or "").lower()
    if not country:
        return True
    try:
        from sellbird.markets import get_market
        need = REQUIRES.get(get_market(country).rule)
    except Exception:
        return True
    return True if need is None else bool(need["postal"])
