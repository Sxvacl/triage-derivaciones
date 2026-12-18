"""Backend Claude (Anthropic SDK) con salida estructurada, caché, auditoría y respaldo."""

from __future__ import annotations

import logging
import time
from typing import Any

import anthropic

from triage.auditoria import Auditoria
from triage.cache import CacheDisco
from triage.classifiers.base import RespuestaLLM, a_clasificacion, mensaje_usuario
from triage.config import BackendClaude
from triage.errores import FallbackError
from triage.modelos import Clasificacion
from triage.pii import verificar_sin_pii

log = logging.getLogger(__name__)


class ClaudeClassifier:
    """Clasifica con un modelo Claude. Cualquier falla se traduce en FallbackError."""

    def __init__(
        self,
        *,
        nombre: str,
        cfg: BackendClaude,
        prompt_sistema: str,
        version_prompt: str,
        cache: CacheDisco,
        auditoria: Auditoria,
        cliente: Any | None = None,
        solo_cache: bool = False,
    ) -> None:
        self._nombre = nombre
        self._cfg = cfg
        self._prompt = prompt_sistema
        self._version = version_prompt
        self._cache = cache
        self._audit = auditoria
        self._cliente = cliente
        self._solo_cache = solo_cache

    @property
    def nombre(self) -> str:
        return self._nombre

    def _obtener_cliente(self) -> Any:
        if self._cliente is None:
            try:
                self._cliente = anthropic.Anthropic(
                    timeout=self._cfg.timeout_s, max_retries=self._cfg.reintentos
                )
            except anthropic.AnthropicError as e:
                raise FallbackError(f"cliente no disponible: {type(e).__name__}") from e
        return self._cliente

    def _llamar(self, texto: str) -> Any:
        try:
            return self._obtener_cliente().messages.parse(
                model=self._cfg.modelo,
                max_tokens=self._cfg.max_tokens,
                system=self._prompt,
                messages=[{"role": "user", "content": mensaje_usuario(texto)}],
                output_format=RespuestaLLM,
                output_config={"effort": self._cfg.esfuerzo},
            )
        except anthropic.APITimeoutError as e:
            raise FallbackError("el servicio no respondió a tiempo") from e
        except anthropic.APIConnectionError as e:
            raise FallbackError("sin conexión con el servicio") from e
        except anthropic.APIStatusError as e:
            raise FallbackError(f"error del servicio (HTTP {e.status_code})") from e
        except anthropic.AnthropicError as e:
            raise FallbackError(f"error del cliente: {type(e).__name__}") from e
        except ValueError as e:
            raise FallbackError("respuesta con formato inválido") from e

    def clasificar(self, texto: str, ref: str) -> Clasificacion:
        verificar_sin_pii(texto)
        clave = CacheDisco.clave(
            backend=self._nombre, modelo=self._cfg.modelo, prompt=self._version, texto=texto
        )
        guardado = self._cache.leer(clave)
        origen: Any = "cache" if guardado else "api"
        if guardado is None and self._solo_cache:
            raise FallbackError("sin respuesta en caché (modo solo-caché)")
        self._audit.registrar(
            ref=ref,
            backend=self._nombre,
            modelo=self._cfg.modelo,
            version_prompt=self._version,
            texto_enviado=texto,
            origen=origen,
        )
        if guardado is None:
            guardado = self._consultar(texto)
            self._cache.escribir(clave, guardado)
        costo = self._cfg.precio.costo(guardado["tokens_entrada"], guardado["tokens_salida"])
        return a_clasificacion(guardado, backend=self._nombre, costo_usd=costo, desde_cache=origen == "cache")

    def _consultar(self, texto: str) -> dict[str, Any]:
        inicio = time.perf_counter()
        resp = self._llamar(texto)
        latencia_ms = (time.perf_counter() - inicio) * 1000
        if resp.stop_reason == "refusal":
            raise FallbackError("el modelo rechazó la solicitud")
        if resp.stop_reason != "end_turn" or resp.parsed_output is None:
            raise FallbackError(f"respuesta incompleta ({resp.stop_reason})")
        log.info("%s respondió en %.0f ms", self._nombre, latencia_ms)
        return {
            "respuesta": resp.parsed_output.model_dump(),
            "tokens_entrada": resp.usage.input_tokens,
            "tokens_salida": resp.usage.output_tokens,
            "latencia_ms": round(latencia_ms, 1),
            "modelo": resp.model,
        }
