"""Regla simple de palabras clave: baseline de R5 y respaldo de R6.

Es deliberadamente ingenua (sin negaciones ni sinónimos) para ser un comparador honesto.
"""

from __future__ import annotations

import re

from triage.config import ReglaCfg
from triage.modelos import (
    ESPECIALIDADES,
    Coincidencia,
    Especialidad,
    ResultadoRegla,
    Urgencia,
)
from triage.texto import normalizar


def _compilar(termino: str) -> re.Pattern[str]:
    """'palabra' = palabra completa; '*' al final acepta sufijos y en medio acepta una letra."""
    base = normalizar(termino)
    sufijo = base.endswith("*")
    cuerpo = re.escape(base.removesuffix("*")).replace(re.escape("*"), r"\w")
    return re.compile(r"\b" + cuerpo + (r"\w*" if sufijo else r"\b"))


def _buscar(normalizado: str, patrones: list[tuple[str, re.Pattern[str]]]) -> tuple[Coincidencia, ...]:
    return tuple(
        Coincidencia(termino=t, inicio=m.start(), fin=m.end())
        for t, p in patrones
        for m in p.finditer(normalizado)
    )


class ReglaSimple:
    """Clasifica por conteo de palabras clave (especialidad) y por la primera lista que calce (urgencia)."""

    def __init__(self, cfg: ReglaCfg) -> None:
        self._esp = {e: [(t, _compilar(t)) for t in ts] for e, ts in cfg.especialidades.items()}
        self._urg = {u: [(t, _compilar(t)) for t in ts] for u, ts in cfg.urgencia.items()}

    def clasificar(self, texto: str) -> ResultadoRegla:
        norm = normalizar(texto)
        por_esp = {e: _buscar(norm, pats) for e, pats in self._esp.items()}
        mejor: Especialidad = "Otra"
        for esp in ESPECIALIDADES:
            if len(por_esp.get(esp, ())) > len(por_esp.get(mejor, ())):
                mejor = esp
        urgencia: Urgencia = "Regular"
        coinc_urg: tuple[Coincidencia, ...] = ()
        for nivel in ("Urgente", "Preferente", "Regular"):
            encontradas = _buscar(norm, self._urg.get(nivel, []))
            if encontradas:
                urgencia, coinc_urg = nivel, encontradas
                break
        return ResultadoRegla(
            especialidad=mejor,
            urgencia=urgencia,
            coincidencias_especialidad=por_esp.get(mejor, ()),
            coincidencias_urgencia=coinc_urg,
        )
