"""Addresses are built from names with accents and two surnames."""

from sellbird.integrations.email_finder import build_email, generate_patterns


def test_accents_are_folded_not_dropped():
    assert build_email("{f}.{l}", "José", "Gómez", "empresaa.example.com") == "jose.gomez@empresaa.example.com"
    assert build_email("{f}.{l}", "Ángela", "Muñoz", "empresaa.example.com") == "angela.munoz@empresaa.example.com"
    assert build_email("{fi}{l}", "Ñusta", "Peña", "empresaa.example.com") == "npena@empresaa.example.com"


def test_two_surnames_use_the_first_one():
    assert build_email("{f}.{l}", "Carlos", "Gómez Pérez", "empresaa.example.com") == "carlos.gomez@empresaa.example.com"
    assert "carlos.gomez@empresaa.example.com" in generate_patterns("Carlos", "Gómez Pérez", "empresaa.example.com")


def test_particle_surnames_and_english_names_are_unchanged():
    assert build_email("{f}.{l}", "Pieter", "Van de Wal", "empresaa.example.com") == "pieter.vandewal@empresaa.example.com"
    assert build_email("{f}.{l}", "Maren", "Pryor", "empresaa.example.com") == "maren.pryor@empresaa.example.com"
