"""Registro de auditoría: exactamente lo que se envía (o se habría enviado) a un modelo externo."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal


class Auditoria:
    def __init__(self, ruta: Path | None) -> None:
        self._ruta = ruta

    def reiniciar(self) -> None:
        """Deja el archivo vacío al comenzar una corrida."""
        if self._ruta is not None:
            self._ruta.parent.mkdir(parents=True, exist_ok=True)
            self._ruta.write_text("", encoding="utf-8")

    def registrar(
        self,
        *,
        ref: str,
        backend: str,
        modelo: str,
        version_prompt: str,
        texto_enviado: str,
        origen: Literal["api", "cache"],
    ) -> None:
        if self._ruta is None:
            return
        fila = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "ref": ref,
            "backend": backend,
            "modelo": modelo,
            "version_prompt": version_prompt,
            "origen": origen,
            "texto_enviado": texto_enviado,
        }
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        with self._ruta.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
