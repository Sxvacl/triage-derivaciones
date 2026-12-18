"""Backend local: LLM abierto servido por Ollama (sin costo, el texto no sale del equipo)."""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from triage.auditoria import Auditoria
from triage.cache import CacheDisco
from triage.classifiers.base import RespuestaLLM, a_clasificacion, mensaje_usuario
from triage.config import BackendOllama
from triage.errores import FallbackError
from triage.modelos import Clasificacion

log = logging.getLogger(__name__)

Transporte = Callable[[str, bytes, float], bytes]


def _post_http(url: str, cuerpo: bytes, timeout: float) -> bytes:
    req = urllib.request.Request(url, data=cuerpo, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # URL tomada de la configuración
        datos: bytes = r.read()
        return datos


class OllamaClassifier:
    """Clasifica con un LLM local vía la API de Ollama (/api/chat con salida estructurada)."""

    def __init__(
        self,
        *,
        cfg: BackendOllama,
        prompt_sistema: str,
        version_prompt: str,
        cache: CacheDisco,
        auditoria: Auditoria,
        nombre: str = "local",
        url: str | None = None,
        transporte: Transporte | None = None,
        solo_cache: bool = False,
    ) -> None:
        self.nombre = nombre
        self._cfg = cfg
        self._prompt = prompt_sistema
        self._version = version_prompt
        self._cache = cache
        self._audit = auditoria
        self._url = (url or cfg.url).rstrip("/")
        self._post = transporte or _post_http
        self._solo_cache = solo_cache

    def _cuerpo(self, texto: str) -> bytes:
        cuerpo: dict[str, Any] = {
            "model": self._cfg.modelo,
            "messages": [
                {"role": "system", "content": self._prompt},
                {"role": "user", "content": mensaje_usuario(texto)},
            ],
            "stream": False,
            "format": RespuestaLLM.model_json_schema(),
            "options": {"temperature": 0, "seed": self._cfg.semilla, "num_ctx": self._cfg.num_ctx},
        }
        if self._cfg.pensar is not None:
            cuerpo["think"] = self._cfg.pensar
        return json.dumps(cuerpo).encode("utf-8")

    def _consultar(self, texto: str) -> dict[str, Any]:
        inicio = time.perf_counter()
        try:
            crudo = self._post(f"{self._url}/api/chat", self._cuerpo(texto), self._cfg.timeout_s)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise FallbackError(f"modelo local no disponible: {type(e).__name__}") from e
        latencia_ms = (time.perf_counter() - inicio) * 1000
        try:
            datos = json.loads(crudo)
            respuesta = RespuestaLLM.model_validate_json(datos["message"]["content"])
        except (ValueError, KeyError, TypeError) as e:
            raise FallbackError("respuesta local con formato inválido") from e
        log.info("local respondió en %.0f ms", latencia_ms)
        return {
            "respuesta": respuesta.model_dump(),
            "tokens_entrada": int(datos.get("prompt_eval_count", 0)),
            "tokens_salida": int(datos.get("eval_count", 0)),
            "latencia_ms": round(latencia_ms, 1),
            "modelo": str(datos.get("model", self._cfg.modelo)),
        }

    def clasificar(self, texto: str, ref: str) -> Clasificacion:
        clave = CacheDisco.clave(
            backend=self.nombre, modelo=self._cfg.modelo, prompt=self._version, texto=texto
        )
        guardado = self._cache.leer(clave)
        if guardado is None and self._solo_cache:
            raise FallbackError("sin respuesta en caché (modo solo-caché)")
        self._audit.registrar(
            ref=ref,
            backend=self.nombre,
            modelo=self._cfg.modelo,
            version_prompt=self._version,
            texto_enviado=texto,
            origen="cache" if guardado else "api",
        )
        desde_cache = guardado is not None
        if guardado is None:
            guardado = self._consultar(texto)
            self._cache.escribir(clave, guardado)
        return a_clasificacion(guardado, backend=self.nombre, costo_usd=0.0, desde_cache=desde_cache)
