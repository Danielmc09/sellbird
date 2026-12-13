"""The sector match tolerates how Google Maps writes a category, and a market brings its job titles."""
from sellbird.fit import sector_matches
from sellbird.markets import get_market


class _Icp:
    industries = ["inmobiliaria"]
    keyword_variants = {"inmobiliaria": ["finca raiz", "agencia inmobiliaria"]}


def test_maps_categories_match_the_profile():
    for text in ("Agencia inmobiliaria", "Inmobiliaria", "INMOBILIARIA Norte", "Finca Raíz"):
        assert sector_matches(text, _Icp()), text
    for text in ("", "Restaurante", "Real estate agency", "Inmobiliarias"):
        assert not sector_matches(text, _Icp()), text


def test_colombia_brings_who_decides():
    titles = get_market("co").verticals["real_estate"].titles
    assert "Gerente" in titles and "Propietario" in titles and "Representante legal" in titles
