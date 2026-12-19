"""Spanish job titles: the feminine form satisfies the masculine ICP title.

Every title here is generic; no real person or business appears.
"""

import pytest

from sellbird.collectors import people


@pytest.mark.parametrize("title, target", [
    ("Propietaria", "Propietario"),
    ("Dueña", "Dueño"),
    ("Directora", "Director"),
    ("Directora comercial", "Director comercial"),
    ("Fundadora", "Fundador"),
    ("Administradora", "Administrador"),
    ("Gerente General", "Gerente general"),
])
def test_feminine_spanish_title_matches_masculine_target(title, target):
    assert people.title_matches(title, [target])


def test_feminine_form_does_not_widen_to_other_roles():
    assert not people.title_matches("Asesora comercial", ["Propietario", "Dueño", "Director"])
    assert not people.title_matches("Subdirectora", ["Director"])
