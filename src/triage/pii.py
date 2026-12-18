"""Enmascarado determinístico de datos personales (R4).

Orden: correos → RUT → teléfonos → nombres. Los RUT del dataset tienen dígito verificador inválido a
propósito, así que se oculta TODO lo que tenga forma de RUT (el DV no filtra nada).
Nunca se loguea el texto original: solo conteos.
"""

from __future__ import annotations

import logging
import re
from typing import Final

from triage.errores import PIIError
from triage.modelos import TextoEnmascarado

log = logging.getLogger(__name__)

_CORREO: Final = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RUT_ETIQUETADO: Final = re.compile(r"(?i)\b(?:rut|run)\b\s*[:#]?\s*(\d[\d.\s]{5,11}\s*-?\s*[\dkK])\b")
_RUT_FORMATO: Final = re.compile(r"\b\d{1,2}(?:\.\d{3}){2}\s*-\s*[\dkK]\b|\b\d{7,8}\s*-\s*[\dkK]\b")
_TELEFONO: Final = re.compile(r"(?<![\w\[])\+?\(?\d(?:[\s.()-]?\d){6,}")
_MAYUS: Final = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+"
_NOMBRE_TRAS_DISPARADOR: Final = re.compile(
    rf"\b(?:[Pp]aciente|[Ss]r\.?|[Ss]ra\.?|[Ss]rta\.?|[Dd]on|[Dd]oña|[Nn]ombre:?|[Ll]lamad[oa])"
    rf"\s+({_MAYUS}(?:\s+(?:de\s+)?{_MAYUS}){{0,3}})"
)
_SECUENCIA_MAYUS: Final = re.compile(rf"\b{_MAYUS}(?:\s+{_MAYUS}){{1,3}}\b")
_INICIO_ORACION: Final = re.compile(r"(?:^|[.!?:;]\s+|\n)$")

# Barrido amplio e independiente para la guarda previa a un envío externo
_SOSPECHA: Final = re.compile(r"@|\d(?:[\s.()-]?\d){6,}|\b\d{1,2}\.\d{3}\.\d{3}")


def _reemplazar_nombres_disparados(texto: str) -> tuple[str, int]:
    n = 0

    def _sub(m: re.Match[str]) -> str:
        nonlocal n
        n += 1
        return m.group(0)[: m.start(1) - m.start(0)] + "[NOMBRE]"

    return _NOMBRE_TRAS_DISPARADOR.sub(_sub, texto), n


def _reemplazar_secuencias(texto: str) -> tuple[str, int]:
    """Dos o más palabras capitalizadas seguidas (fuera del inicio de oración) → [NOMBRE]."""
    partes: list[str] = []
    cursor = n = 0
    for m in _SECUENCIA_MAYUS.finditer(texto):
        inicio = m.start()
        if _INICIO_ORACION.search(texto[:inicio]):
            primera = re.match(rf"{_MAYUS}\s+", m.group(0))
            if primera is None:
                continue
            inicio += primera.end()
            if not re.fullmatch(rf"{_MAYUS}(?:\s+{_MAYUS})+", texto[inicio : m.end()]):
                continue
        partes.append(texto[cursor:inicio] + "[NOMBRE]")
        cursor = m.end()
        n += 1
    partes.append(texto[cursor:])
    return "".join(partes), n


def enmascarar(texto: str) -> TextoEnmascarado:
    """Reemplaza correos, RUT, teléfonos y nombres por marcadores y devuelve los conteos."""
    conteos: dict[str, int] = {}
    texto, conteos["correo"] = _CORREO.subn("[CORREO]", texto)
    texto, n1 = _RUT_ETIQUETADO.subn(lambda m: m.group(0)[: m.start(1) - m.start(0)] + "[RUT]", texto)
    texto, n2 = _RUT_FORMATO.subn("[RUT]", texto)
    conteos["rut"] = n1 + n2
    texto, conteos["telefono"] = _TELEFONO.subn("[TELEFONO]", texto)
    texto, n3 = _reemplazar_nombres_disparados(texto)
    texto, n4 = _reemplazar_secuencias(texto)
    conteos["nombre"] = n3 + n4
    if any(conteos.values()):
        log.debug("Datos enmascarados: %s", conteos)
    return TextoEnmascarado(texto=texto, conteos=conteos)


def verificar_sin_pii(texto: str) -> None:
    """Guarda antes de enviar a un servicio externo: lanza PIIError si queda algo sospechoso."""
    if _SOSPECHA.search(texto):
        raise PIIError("El texto contiene un patrón similar a un dato personal; no se envía.")
