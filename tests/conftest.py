"""Fixtures compartidas. Ningún test llama a servicios reales."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from triage.auditoria import Auditoria
from triage.classifiers.base import RespuestaLLM
from triage.config import RAIZ, Config, cargar_config
from triage.datos import leer_derivaciones, leer_etiquetas
from triage.modelos import URGENCIAS, Clasificacion, Derivacion, Especialidad, Etiqueta, Urgencia
from triage.pipeline import Componentes, construir


@pytest.fixture(scope="session")
def config() -> Config:
    return cargar_config()


@pytest.fixture(scope="session")
def derivaciones() -> list[Derivacion]:
    return leer_derivaciones(RAIZ / "data" / "derivaciones.csv")


@pytest.fixture(scope="session")
def etiquetas() -> dict[str, Etiqueta]:
    return leer_etiquetas(RAIZ / "data" / "etiquetas.csv")


@pytest.fixture(scope="session")
def etiquetadas(derivaciones: list[Derivacion], etiquetas: dict[str, Etiqueta]) -> list[Derivacion]:
    return [d for d in derivaciones if d.id in etiquetas]


def clasificacion_fija(
    urgencia: Urgencia = "Regular",
    especialidad: Especialidad = "Otra",
    confianza: float = 0.95,
    evidencia: tuple[str, ...] = (),
    senal: bool = False,
) -> Clasificacion:
    resto = (1 - confianza) / 2
    return Clasificacion(
        especialidad=especialidad,
        conf_especialidad=confianza,
        urgencia=urgencia,
        p_urgencia={u: confianza if u == urgencia else resto for u in URGENCIAS},
        senal_afirmada=senal,
        evidencia=evidencia,
        backend="falso",
        modelo="falso",
    )


class ClasificadorFalso:
    """Clasificador inyectable: devuelve lo que diga `fn(texto)` y registra lo recibido."""

    nombre = "falso"

    def __init__(self, fn: Callable[[str], Clasificacion]) -> None:
        self._fn = fn
        self.recibidos: list[str] = []

    def clasificar(self, texto: str, ref: str) -> Clasificacion:
        self.recibidos.append(texto)
        return self._fn(texto)


@pytest.fixture
def componentes_con(config: Config) -> Callable[[Any], Componentes]:
    def _crear(clasificador: Any) -> Componentes:
        return construir(config, clasificador)

    return _crear


class ClienteClaudeFalso:
    """Imita `anthropic.Anthropic().messages.parse` y guarda cada solicitud."""

    def __init__(
        self,
        respuesta: RespuestaLLM | None = None,
        error: Exception | None = None,
        stop_reason: str = "end_turn",
    ) -> None:
        self.solicitudes: list[dict[str, Any]] = []
        self._respuesta = respuesta or RespuestaLLM.model_validate(
            {
                "evidencia": [],
                "senal_de_alarma_afirmada": False,
                "especialidad": "Otra",
                "confianza_especialidad": 0.9,
                "urgencia": "Regular",
                "probabilidades_urgencia": {"Urgente": 0.02, "Preferente": 0.08, "Regular": 0.9},
            }
        )
        self._error = error
        self._stop = stop_reason
        self.messages = SimpleNamespace(parse=self._parse)

    def _parse(self, **kwargs: Any) -> Any:
        self.solicitudes.append(kwargs)
        if self._error is not None:
            raise self._error
        return SimpleNamespace(
            stop_reason=self._stop,
            parsed_output=self._respuesta,
            usage=SimpleNamespace(input_tokens=600, output_tokens=120),
            model="claude-falso",
        )


@pytest.fixture
def auditoria_tmp(tmp_path: Path) -> Auditoria:
    a = Auditoria(tmp_path / "audit" / "enviado_a_modelo.jsonl")
    a.reiniciar()
    return a
