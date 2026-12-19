"""Pipeline: enmascarar → alarmas + regla + clasificador (o respaldo) → política → explicación."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from triage.alarmas import DetectorAlarmas
from triage.auditoria import Auditoria
from triage.cache import CacheDisco
from triage.classifiers.base import Classifier, prompt_sistema
from triage.classifiers.claude import ClaudeClassifier
from triage.classifiers.ollama import OllamaClassifier
from triage.classifiers.regla import ReglaClassifier
from triage.classifiers.simulado import ClasificadorCaido
from triage.config import RAIZ, Config
from triage.errores import ConfigError, FallbackError, PIIError
from triage.explicacion import explicar
from triage.modelos import Clasificacion, Derivacion, Propuesta, ResultadoAlarmas, ResultadoRegla
from triage.pii import enmascarar
from triage.politica import decidir
from triage.regla_simple import ReglaSimple
from triage.texto import contar_palabras_utiles

log = logging.getLogger(__name__)

BACKENDS: Final = ("gemma-local", "qwen-local", "claude-opus", "claude-haiku", "regla", "caido")


@dataclass(frozen=True)
class Componentes:
    config: Config
    detector: DetectorAlarmas
    regla: ReglaSimple
    respaldo: ReglaClassifier
    clasificador: Classifier


def crear_clasificador(
    config: Config,
    backend: str,
    *,
    auditoria: Auditoria,
    dir_cache: Path | None = None,
    solo_cache: bool = False,
    cliente_claude: Any | None = None,
    version_prompt: str | None = None,
) -> Classifier:
    """Fábrica de backends: agregar uno nuevo = un archivo + una rama aquí.

    `version_prompt` permite evaluar otra versión del prompt sin cambiar la configuración.
    """
    s = config.settings
    dir_cache = dir_cache or RAIZ / "cache"
    version = version_prompt or s.version_prompt
    regla = ReglaClassifier(ReglaSimple(config.regla), s.politica.confianza_regla)
    if backend in s.claude:
        return ClaudeClassifier(
            nombre=backend,
            cfg=s.claude[backend],
            prompt_sistema=prompt_sistema(config, version),
            version_prompt=version,
            cache=CacheDisco(dir_cache / backend),
            auditoria=auditoria,
            cliente=cliente_claude,
            solo_cache=solo_cache,
        )
    if backend in s.ollama:
        return OllamaClassifier(
            nombre=backend,
            cfg=s.ollama[backend],
            prompt_sistema=prompt_sistema(config, version),
            version_prompt=version,
            cache=CacheDisco(dir_cache / backend),
            auditoria=auditoria,
            solo_cache=solo_cache,
        )
    if backend == "regla":
        return regla
    if backend == "caido":
        return ClasificadorCaido()
    raise ConfigError(f"Backend desconocido: {backend}")


def construir(config: Config, clasificador: Classifier) -> Componentes:
    regla = ReglaSimple(config.regla)
    return Componentes(
        config=config,
        detector=DetectorAlarmas(config.alarmas),
        regla=regla,
        respaldo=ReglaClassifier(regla, config.settings.politica.confianza_regla),
        clasificador=clasificador,
    )


@dataclass(frozen=True)
class Resultado:
    """Propuesta final + traza interna (para evaluación y análisis; nunca contiene texto original)."""

    propuesta: Propuesta
    texto_enmascarado: str
    alarmas: ResultadoAlarmas
    clasificacion: Clasificacion
    texto_suficiente: bool
    regla: ResultadoRegla
    tiempos_ms: dict[str, float] = field(default_factory=dict)


class _Cronometro:
    """Mide cuánto tarda cada etapa del pipeline (tiempo de pared, en ms)."""

    def __init__(self) -> None:
        self.ms: dict[str, float] = {}
        self._t = time.perf_counter()

    def marcar(self, etapa: str) -> None:
        ahora = time.perf_counter()
        self.ms[etapa] = (ahora - self._t) * 1000
        self._t = ahora


def procesar(d: Derivacion, c: Componentes) -> Resultado:
    """Propuesta para una derivación. El texto original nunca sale de esta función."""
    crono = _Cronometro()
    enm = enmascarar(d.texto)
    texto = enm.texto
    pol = c.config.settings.politica
    suficiente = contar_palabras_utiles(texto) >= pol.min_palabras
    crono.marcar("enmascarado")
    alarmas = c.detector.detectar(texto)
    crono.marcar("alarmas")
    regla = c.regla.clasificar(texto)
    crono.marcar("regla")
    respaldo, error = False, ""
    if not suficiente:
        clasif = c.respaldo.clasificar(texto, d.id)
    else:
        try:
            clasif = c.clasificador.clasificar(texto, d.id)
        except (FallbackError, PIIError) as e:
            log.warning("Respaldo en %s: %s", d.id, e)
            clasif = c.respaldo.clasificar(texto, d.id)
            respaldo, error = True, str(e)
    crono.marcar("clasificador")
    decision = decidir(
        alarmas,
        clasif,
        respaldo=respaldo,
        texto_suficiente=suficiente,
        cfg=pol,
        especialidad_regla=regla.especialidad,
    )
    explicacion = explicar(
        texto, decision, alarmas=alarmas, regla=regla, clasif=clasif, cfg=c.config.settings.explicacion
    )
    crono.marcar("politica_y_explicacion")
    propuesta = Propuesta(
        derivacion_id=d.id,
        especialidad=decision.especialidad,
        urgencia=decision.urgencia,
        explicacion=explicacion,
        confianza=decision.confianza,
        urgencia_sugerida=decision.urgencia_sugerida,
        motivos=decision.motivos,
        respaldo=respaldo,
        error_respaldo=error,
        backend=clasif.backend,
        modelo=clasif.modelo,
        senales=tuple(s.id for s in alarmas.senales),
        pii_enmascarados=enm.total,
        latencia_ms=clasif.latencia_ms,
        tokens_entrada=clasif.tokens_entrada,
        tokens_salida=clasif.tokens_salida,
        costo_usd=clasif.costo_usd,
        desde_cache=clasif.desde_cache,
        urgencia_modelo=clasif.urgencia,
        especialidad_modelo=clasif.especialidad,
        p_urgente_modelo=clasif.p_urgente if clasif.probabilistica else None,
    )
    return Resultado(propuesta, texto, alarmas, clasif, suficiente, regla, crono.ms)


def procesar_lote(derivaciones: list[Derivacion], c: Componentes) -> list[Resultado]:
    resultados = [procesar(d, c) for d in derivaciones]
    propuestas = [r.propuesta for r in resultados]
    n_resp = sum(p.respaldo for p in propuestas)
    n_rev = sum(p.urgencia == "Revisión humana" for p in propuestas)
    log.info(
        "%d derivaciones · %d en revisión humana · %d con respaldo por falla del servicio",
        len(propuestas),
        n_rev,
        n_resp,
    )
    return resultados
