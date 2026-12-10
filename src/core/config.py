"""Configuración de mercados (YAML) y credenciales (solo variables de entorno)."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

WORKSPACES_DIR = Path(__file__).resolve().parents[2] / "workspaces"


class ConfigError(RuntimeError):
    pass


class Location(BaseModel):
    city: str
    zones: list[str] = Field(default_factory=list)


class Market(BaseModel):
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    country_name: str
    calling_code: str = Field(pattern=r"^\+\d{1,3}$")
    timezone: str
    business_hours: str = Field(pattern=r"^\d{2}:\d{2}-\d{2}:\d{2}$")
    search_terms: list[str] = Field(min_length=1)
    locations: list[Location] = Field(min_length=1)

    @field_validator("search_terms")
    @classmethod
    def _strip_terms(cls, v: list[str]) -> list[str]:
        return [t.strip() for t in v if t.strip()]


class MarketsConfig(BaseModel):
    markets: dict[str, Market]


def load_markets(workspace: str, base: Path | None = None) -> MarketsConfig:
    if not workspace.isidentifier():
        raise ConfigError("Nombre de workspace inválido")
    path = (base or WORKSPACES_DIR) / workspace / "markets.yaml"
    if not path.is_file():
        raise ConfigError(f"No existe {path}")
    return MarketsConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Falta la variable de entorno {name}")
    return value


def optional_env(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None
