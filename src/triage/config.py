"""Carga y validación de la configuración (config/*.yaml) con pydantic."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from triage.errores import ConfigError
from triage.modelos import Especialidad, Urgencia

RAIZ = Path(__file__).resolve().parents[2]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Precio(_Base):
    entrada_usd_mtok: float = Field(ge=0)
    salida_usd_mtok: float = Field(ge=0)

    def costo(self, tokens_entrada: int, tokens_salida: int) -> float:
        return (tokens_entrada * self.entrada_usd_mtok + tokens_salida * self.salida_usd_mtok) / 1e6


class BackendClaude(_Base):
    modelo: str
    esfuerzo: Literal["low", "medium", "high"]
    max_tokens: int = Field(gt=0)
    timeout_s: float = Field(gt=0)
    reintentos: int = Field(ge=0, le=3)
    precio: Precio


class BackendOllama(_Base):
    modelo: str
    url: str
    timeout_s: float = Field(gt=0)
    num_ctx: int = Field(gt=0)
    semilla: int
    pensar: bool | None = None


class Politica(_Base):
    umbral_p_urgente: float = Field(ge=0, le=1)
    umbral_confianza: float = Field(ge=0, le=1)
    umbral_confianza_regular: float = Field(ge=0, le=1)
    umbral_confianza_otra: float = Field(ge=0, le=1)
    confianza_regla: float = Field(ge=0, le=1)
    confianza_respaldo: float = Field(ge=0, le=1)
    min_palabras: int = Field(ge=0)
    especialidad_por_regla_si_otra: bool = False


class ExplicacionCfg(_Base):
    max_palabras: int = Field(gt=3)
    max_palabras_cita: int = Field(gt=0)
    max_citas: int = Field(ge=1)


class CostosError(_Base):
    urgente_a_regular: float
    urgente_a_preferente: float
    preferente_a_regular: float
    sobre_triage: float
    revision_humana: float


class Settings(_Base):
    version_prompt: str
    precios_fuente: str
    claude: dict[str, BackendClaude]
    ollama: dict[str, BackendOllama]
    politica: Politica
    explicacion: ExplicacionCfg
    costos_error: CostosError


class ReglaCfg(_Base):
    especialidades: dict[Especialidad, list[str]]
    urgencia: dict[Urgencia, list[str]]


class NegacionCfg(_Base):
    claves: list[str]
    terminadores: list[str]
    ventana_tokens: int = Field(gt=0)


class SenalCfg(_Base):
    id: str
    nivel: Urgencia
    guia: str
    patrones: list[str] = Field(min_length=1)
    requiere: list[str] = Field(default_factory=list)
    nivel_si_incompleto: Urgencia | None = None

    @field_validator("patrones", "requiere")
    @classmethod
    def _regex_validas(cls, valores: list[str]) -> list[str]:
        for v in valores:
            re.compile(v)
        return valores


class AlarmasCfg(_Base):
    negacion: NegacionCfg
    senales: list[SenalCfg]
    inyeccion: list[str]


class Config(_Base):
    settings: Settings
    regla: ReglaCfg
    alarmas: AlarmasCfg
    prompts: dict[str, str]  # versión → plantilla (config/prompts/clasificador_<versión>.md)
    guia: str

    @property
    def prompt_plantilla(self) -> str:
        """Plantilla de la versión configurada en settings.yaml."""
        return self.prompts[self.settings.version_prompt]


def _leer_yaml(ruta: Path) -> Any:
    with ruta.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def cargar_config(dir_config: Path | None = None, ruta_guia: Path | None = None) -> Config:
    """Lee config/ y la guía de urgencia; lanza ConfigError si algo no valida."""
    dir_config = dir_config or RAIZ / "config"
    ruta_guia = ruta_guia or RAIZ / "data" / "guia_urgencia.md"
    try:
        settings = Settings.model_validate(_leer_yaml(dir_config / "settings.yaml"))
        prompts = {
            p.stem.removeprefix("clasificador_"): p.read_text(encoding="utf-8")
            for p in sorted((dir_config / "prompts").glob("clasificador_*.md"))
        }
        if settings.version_prompt not in prompts:
            raise ConfigError(f"No existe config/prompts/clasificador_{settings.version_prompt}.md")
        return Config(
            settings=settings,
            regla=ReglaCfg.model_validate(_leer_yaml(dir_config / "regla_simple.yaml")),
            alarmas=AlarmasCfg.model_validate(_leer_yaml(dir_config / "alarmas.yaml")),
            prompts=prompts,
            guia=ruta_guia.read_text(encoding="utf-8"),
        )
    except (OSError, ValidationError, re.error, yaml.YAMLError) as e:
        raise ConfigError(f"Configuración inválida: {e}") from e
