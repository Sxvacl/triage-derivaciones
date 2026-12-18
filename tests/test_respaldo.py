"""CA4: si el servicio de IA no responde, se devuelve la regla simple marcada como respaldo."""

from __future__ import annotations

import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest

from tests.conftest import ClasificadorFalso, ClienteClaudeFalso, clasificacion_fija
from triage.auditoria import Auditoria
from triage.cache import CacheDisco
from triage.classifiers.base import prompt_sistema
from triage.classifiers.claude import ClaudeClassifier
from triage.classifiers.ollama import OllamaClassifier
from triage.classifiers.simulado import CaidaParcial
from triage.config import Config
from triage.datos import COLUMNAS_SALIDA, escribir_salida, leer_csv
from triage.errores import FallbackError
from triage.modelos import Derivacion
from triage.pipeline import Componentes, procesar_lote

_REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _claude(config: Config, tmp_path: Path, cliente: Any) -> ClaudeClassifier:
    return ClaudeClassifier(
        nombre="claude-opus",
        cfg=config.settings.claude["claude-opus"],
        prompt_sistema=prompt_sistema(config),
        version_prompt="test",
        cache=CacheDisco(tmp_path),
        auditoria=Auditoria(None),
        cliente=cliente,
    )


@pytest.mark.parametrize(
    "error",
    [anthropic.APITimeoutError(request=_REQ), anthropic.APIConnectionError(request=_REQ)],
    ids=["timeout", "sin-conexion"],
)
def test_caida_de_claude_se_traduce_en_fallback(config: Config, tmp_path: Path, error: Exception) -> None:
    with pytest.raises(FallbackError):
        _claude(config, tmp_path, ClienteClaudeFalso(error=error)).clasificar("Dolor de rodilla leve.", "X")


def test_rechazo_del_modelo_activa_respaldo(config: Config, tmp_path: Path) -> None:
    with pytest.raises(FallbackError, match="rechazó"):
        _claude(config, tmp_path, ClienteClaudeFalso(stop_reason="refusal")).clasificar("Texto.", "X")


def test_modelo_local_caido_activa_respaldo(config: Config, tmp_path: Path) -> None:
    def transporte_caido(url: str, cuerpo: bytes, timeout: float) -> bytes:
        raise urllib.error.URLError("conexión rechazada")

    local = OllamaClassifier(
        cfg=config.settings.ollama["gemma-local"],
        prompt_sistema="p",
        version_prompt="test",
        cache=CacheDisco(tmp_path),
        auditoria=Auditoria(None),
        transporte=transporte_caido,
    )
    with pytest.raises(FallbackError):
        local.clasificar("Dolor de rodilla leve.", "X")


def test_caida_a_mitad_de_lote_solo_marca_esas_filas(
    derivaciones: list[Derivacion], componentes_con: Callable[[Any], Componentes], tmp_path: Path
) -> None:
    lote = derivaciones[:10]
    caidas = {lote[2].id, lote[7].id}
    base = ClasificadorFalso(lambda _t: clasificacion_fija("Regular", "Otra", 0.95))
    propuestas = [r.propuesta for r in procesar_lote(lote, componentes_con(CaidaParcial(base, caidas)))]
    assert {p.derivacion_id for p in propuestas if p.respaldo} == caidas
    for p in propuestas:
        assert p.explicacion.startswith("Respaldo (IA no disponible):") == (p.derivacion_id in caidas)
        if p.respaldo:
            assert p.backend == "regla"
            assert p.confianza == pytest.approx(0.30)
    escribir_salida(tmp_path / "salida.csv", propuestas)
    filas = leer_csv(tmp_path / "salida.csv")
    assert tuple(filas[0]) == COLUMNAS_SALIDA
