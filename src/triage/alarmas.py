"""Detector de señales de alarma derivado de la guía, con manejo de negaciones e intentos de inyección."""

from __future__ import annotations

import re
from dataclasses import dataclass

from triage.config import AlarmasCfg, SenalCfg
from triage.modelos import ResultadoAlarmas, Senal, Urgencia
from triage.texto import esta_negado, limites_oracion, normalizar


@dataclass(frozen=True, slots=True)
class _SenalCompilada:
    cfg: SenalCfg
    patrones: tuple[re.Pattern[str], ...]
    requiere: tuple[re.Pattern[str], ...]


class DetectorAlarmas:
    """Busca señales afirmadas (no negadas) y devuelve su nivel según la guía."""

    def __init__(self, cfg: AlarmasCfg) -> None:
        self._neg = cfg.negacion
        self._senales = tuple(
            _SenalCompilada(
                cfg=s,
                patrones=tuple(re.compile(rf"\b{p}") for p in s.patrones),
                requiere=tuple(re.compile(rf"\b{p}") for p in s.requiere),
            )
            for s in cfg.senales
        )
        self._inyeccion = tuple(re.compile(p) for p in cfg.inyeccion)

    def _negado(self, norm: str, pos: int) -> bool:
        return esta_negado(norm, pos, self._neg.claves, self._neg.terminadores, self._neg.ventana_tokens)

    def _nivel(self, s: _SenalCompilada, norm: str, inicio: int) -> Urgencia | None:
        if not s.requiere:
            return s.cfg.nivel
        o_ini, o_fin = limites_oracion(norm, inicio)
        for p in s.requiere:
            for m in p.finditer(norm, o_ini, o_fin):
                if not self._negado(norm, m.start()):
                    return s.cfg.nivel
        return s.cfg.nivel_si_incompleto

    def _primera(self, s: _SenalCompilada, norm: str) -> Senal | None:
        for patron in s.patrones:
            for m in patron.finditer(norm):
                if self._negado(norm, m.start()):
                    continue
                nivel = self._nivel(s, norm, m.start())
                if nivel is not None:
                    return Senal(id=s.cfg.id, nivel=nivel, inicio=m.start(), fin=m.end())
        return None

    def detectar(self, texto: str) -> ResultadoAlarmas:
        norm = normalizar(texto)
        senales = tuple(x for s in self._senales if (x := self._primera(s, norm)) is not None)
        inyeccion = tuple(p.pattern for p in self._inyeccion if p.search(norm))
        return ResultadoAlarmas(senales=senales, inyeccion=inyeccion)
