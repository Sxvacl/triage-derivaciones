"""Utilidades de texto: normalización que conserva posiciones, cláusulas, palabras y negación."""

from __future__ import annotations

import re
from typing import Final

_SIN_TILDES: Final = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
_FIN_ORACION: Final = re.compile(r"[.;:!?\n]")
_FIN_SEGMENTO: Final = re.compile(r"[.;:,!?()\n]")
_PALABRA: Final = re.compile(r"\S+")
_TOKEN: Final = re.compile(r"\w+")
MARCADORES_PII: Final = ("[RUT]", "[TELEFONO]", "[CORREO]", "[NOMBRE]")


def _minuscula(c: str) -> str:
    m = c.lower()
    return m if len(m) == 1 else c


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, carácter a carácter: las posiciones coinciden con el original."""
    return "".join(_minuscula(c) for c in texto.translate(_SIN_TILDES))


def limites_oracion(texto: str, pos: int) -> tuple[int, int]:
    """Inicio y fin de la oración (o cláusula separada por ; :) que contiene `pos`."""
    inicio = 0
    for m in _FIN_ORACION.finditer(texto, 0, pos):
        inicio = m.end()
    fin_m = _FIN_ORACION.search(texto, pos)
    fin = fin_m.start() if fin_m else len(texto)
    return inicio, fin


def palabras(texto: str, inicio: int = 0, fin: int | None = None) -> list[tuple[int, int]]:
    """Posiciones (inicio, fin) de cada palabra entre `inicio` y `fin`."""
    fin = len(texto) if fin is None else fin
    return [(m.start(), m.end()) for m in _PALABRA.finditer(texto, inicio, fin)]


def contar_palabras_utiles(texto: str) -> int:
    """Palabras con letras, sin contar marcadores de datos enmascarados."""
    return sum(
        1
        for w in _PALABRA.findall(texto)
        if not any(mk in w for mk in MARCADORES_PII) and re.search(r"[^\W\d_]", w)
    )


def esta_negado(normalizado: str, pos: int, claves: list[str], terminadores: list[str], ventana: int) -> bool:
    """True si un término que empieza en `pos` está bajo el alcance de una negación previa.

    El alcance se corta en puntuación ([.;:,!?()]) y en palabras como "pero" o "con", y se limita
    a `ventana` palabras: ante la duda NO se considera negado (equivocarse hacia la alarma es seguro).
    """
    inicio = 0
    for m in _FIN_SEGMENTO.finditer(normalizado, 0, pos):
        inicio = m.end()
    tokens = _TOKEN.findall(normalizado[inicio:pos])[-ventana:]
    for i in range(len(tokens) - 1, -1, -1):
        if tokens[i] in terminadores:
            tokens = tokens[i + 1 :]
            break
    previo = " " + " ".join(tokens) + " "
    return any(f" {clave} " in previo for clave in claves)
