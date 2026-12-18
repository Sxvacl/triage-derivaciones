"""Clasificadores de simulación para demostrar el respaldo (CA4) sin depender de la red."""

from __future__ import annotations

from triage.classifiers.base import Classifier
from triage.errores import FallbackError
from triage.modelos import Clasificacion


class ClasificadorCaido:
    """Simula un servicio de IA que no responde."""

    nombre = "caido"

    def clasificar(self, texto: str, ref: str) -> Clasificacion:
        raise FallbackError("el servicio de IA no respondió (caída simulada)")


class CaidaParcial:
    """Envuelve un clasificador y simula que el servicio cae solo para ciertas derivaciones."""

    def __init__(self, base: Classifier, refs_caidas: set[str]) -> None:
        self._base = base
        self._caidas = refs_caidas

    @property
    def nombre(self) -> str:
        return self._base.nombre

    def clasificar(self, texto: str, ref: str) -> Clasificacion:
        if ref in self._caidas:
            raise FallbackError("el servicio de IA no respondió (caída simulada)")
        return self._base.clasificar(texto, ref)
