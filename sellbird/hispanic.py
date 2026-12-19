"""Hispanic naming, in one place.

A name like "Carlos Gómez Pérez" is one given name and two surnames; the first
surname ("Gómez") is the one a company mailbox normally uses. "Ana María Rojas"
is two given names and one surname. Telling them apart needs a list of common
surnames: when the word before the last one is a common surname, both are
surnames. Names are compared with accents folded and in lower case.
"""

from __future__ import annotations

import unicodedata

# Common surnames across Colombia, Mexico, Peru, Chile, Argentina and Spain.
# Not exhaustive on purpose: an unknown surname falls back to the old rule
# (the last word is the surname), which is right for single-surname names.
COMMON_SURNAMES = frozenset("""
garcia gomez rodriguez martinez lopez gonzalez perez sanchez ramirez torres diaz vargas
castro rojas moreno jimenez ruiz hernandez morales ortiz gutierrez chavez ramos castillo
romero alvarez mendoza suarez herrera medina aguilar vasquez cruz reyes flores fernandez
santos guerrero rios silva soto navarro cardenas munoz restrepo ospina bernal salazar
zapata arango cortes cuevas acosta pineda duque franco gil giraldo henao londono mejia
molina montoya osorio patino quintero ramirez rincon roa sierra tamayo uribe valencia
velasquez villa zuluaga agudelo alzate betancur bedoya correa echeverri escobar gallego
jaramillo lozano marin naranjo nieto orozco pardo pena penaloza posada prieto robledo
rubio serrano toro trujillo valdes vega vera villegas ayala bravo campos delgado dominguez
espinosa fuentes ibarra leon lugo mora paredes pacheco quiroga reyna salinas sandoval
solis tapia vidal zambrano barrera becerra camacho carrillo cespedes contreras duran
estrada galindo gaviria guzman higuera lara linares maldonado marquez mesa nino
ochoa olarte palacios parra pinzon rangel ricaudo rueda sarmiento tellez valero zea
""".split())


def fold(text: str) -> str:
    """Lower-case, accents dropped ("Gómez" -> "gomez", "Muñoz" -> "munoz")."""
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in nfd if not unicodedata.combining(c)).lower()


def is_common_surname(word: str) -> bool:
    return fold(word).strip(".,") in COMMON_SURNAMES


def first_surname(last: str) -> str:
    """The surname an address uses: "Gómez Pérez" -> "Gómez".

    A surname that starts with a particle ("de la Cruz", "Van de Wal") stays
    whole, and so does a single word.
    """
    words = (last or "").split()
    if len(words) >= 2 and is_common_surname(words[0]):
        return words[0]
    return last or ""


# Second words of compound given names ("Ana María", "Juan Carlos", "José Luis"):
# in a three-word name these are not a surname.
SECOND_GIVEN = frozenset("""
maria jose juan luis carlos pablo andres alejandro fernando camila paula cristina
eduardo antonio miguel angel jesus manuel felipe david francisco javier ricardo
patricia fernanda isabel lucia sofia carolina alberto esteban daniel sebastian
""".split())


def split_registry_name(name: str) -> tuple[str, str] | None:
    """(first, surnames) for a registry-style name of three or four words
    ("Carlos Gomez Perez" -> Carlos, "Gomez Perez"; "Ana Maria Rojas" -> Ana, "Rojas").
    None when it does not fit; the caller decides what to do then."""
    words = (name or "").split()
    if len(words) == 3:
        if fold(words[1]) in SECOND_GIVEN:
            return words[0], words[2]
        return words[0], " ".join(words[1:])
    if len(words) == 4:
        return words[0], " ".join(words[2:])
    return None
