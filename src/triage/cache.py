"""Caché en disco de respuestas de modelos, indexada por hash del texto YA enmascarado.

Evita pagar dos veces y hace la evaluación reproducible sin API key (el directorio se versiona).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class CacheDisco:
    def __init__(self, directorio: Path) -> None:
        self._dir = directorio

    @staticmethod
    def clave(**partes: str) -> str:
        """Hash estable de las partes que determinan la respuesta (backend, modelo, prompt, texto)."""
        bruto = json.dumps(partes, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(bruto.encode("utf-8")).hexdigest()

    def _ruta(self, clave: str) -> Path:
        return self._dir / f"{clave[:24]}.json"

    def leer(self, clave: str) -> dict[str, Any] | None:
        ruta = self._ruta(clave)
        if not ruta.exists():
            return None
        datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
        return datos

    def escribir(self, clave: str, datos: dict[str, Any]) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        texto = json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True)
        self._ruta(clave).write_text(texto + "\n", encoding="utf-8", newline="\n")
