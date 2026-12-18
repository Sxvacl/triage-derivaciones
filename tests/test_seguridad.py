"""CA1: ninguna Urgente de las 40 etiquetadas queda como Regular; las dudosas van a revisión humana.

La garantía no depende del modelo: se prueba con el peor clasificador posible (siempre "Regular"
con 95 % de confianza), con el servicio caído y con las respuestas reales guardadas en caché.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import product
from typing import Any

import pytest

from tests.conftest import ClasificadorFalso, clasificacion_fija
from triage.auditoria import Auditoria
from triage.classifiers.simulado import ClasificadorCaido
from triage.config import RAIZ, Config
from triage.modelos import URGENCIAS, Derivacion, Etiqueta, ResultadoAlarmas, Senal, rango
from triage.pipeline import Componentes, crear_clasificador, procesar_lote
from triage.politica import decidir


def _verificar_ca1(resultados: list[Any], etiquetas: dict[str, Etiqueta]) -> None:
    urgentes = [r.propuesta for r in resultados if etiquetas[r.propuesta.derivacion_id].urgencia == "Urgente"]
    assert len(urgentes) == 8
    perdidas = [p.derivacion_id for p in urgentes if p.urgencia == "Regular"]
    assert perdidas == [], f"Urgentes clasificadas como Regular: {perdidas}"
    assert all(p.urgencia in ("Urgente", "Revisión humana") for p in urgentes)


def test_ca1_con_el_peor_modelo_posible(
    etiquetadas: list[Derivacion],
    etiquetas: dict[str, Etiqueta],
    componentes_con: Callable[[Any], Componentes],
) -> None:
    siempre_regular = ClasificadorFalso(lambda _t: clasificacion_fija("Regular", "Otra", 0.95))
    _verificar_ca1(procesar_lote(etiquetadas, componentes_con(siempre_regular)), etiquetas)


def test_ca1_con_el_servicio_caido(
    etiquetadas: list[Derivacion],
    etiquetas: dict[str, Etiqueta],
    componentes_con: Callable[[Any], Componentes],
) -> None:
    resultados = procesar_lote(etiquetadas, componentes_con(ClasificadorCaido()))
    assert all(r.propuesta.respaldo for r in resultados)
    _verificar_ca1(resultados, etiquetas)


@pytest.mark.parametrize("backend", ["gemma-local", "qwen-local", "claude-opus", "claude-haiku"])
def test_ca1_con_respuestas_reales_en_cache(
    backend: str,
    config: Config,
    etiquetadas: list[Derivacion],
    etiquetas: dict[str, Etiqueta],
    componentes_con: Callable[[Any], Componentes],
) -> None:
    if not any((RAIZ / "cache" / backend).glob("*.json")):
        pytest.skip(f"sin respuestas guardadas de {backend}")
    clasificador = crear_clasificador(config, backend, auditoria=Auditoria(None), solo_cache=True)
    resultados = procesar_lote(etiquetadas, componentes_con(clasificador))
    if sum(r.propuesta.respaldo for r in resultados) == len(resultados):
        pytest.skip(f"la caché de {backend} no cubre las etiquetadas")
    _verificar_ca1(resultados, etiquetas)


def test_politica_nunca_baja_la_urgencia(config: Config) -> None:
    for nivel_alarma, urg_modelo in product((None, *URGENCIAS), URGENCIAS):
        senales = (Senal("x", nivel_alarma, 0, 1),) if nivel_alarma else ()
        d = decidir(
            ResultadoAlarmas(senales=senales),
            clasificacion_fija(urg_modelo, "Otra", 0.99),
            respaldo=False,
            texto_suficiente=True,
            cfg=config.settings.politica,
        )
        assert rango(d.urgencia_sugerida) >= rango(urg_modelo)
        if nivel_alarma:
            assert rango(d.urgencia_sugerida) >= rango(nivel_alarma)
        if nivel_alarma == "Urgente" and urg_modelo != "Urgente":
            assert d.urgencia == "Revisión humana"


def test_probabilidad_de_urgencia_alta_manda_a_revision(config: Config) -> None:
    c = clasificacion_fija("Regular", "Gastroenterología", 0.70)
    c = type(c)(
        **{
            **{f: getattr(c, f) for f in c.__dataclass_fields__},
            "p_urgencia": {"Urgente": 0.25, "Preferente": 0.05, "Regular": 0.70},
        }
    )
    d = decidir(ResultadoAlarmas(), c, respaldo=False, texto_suficiente=True, cfg=config.settings.politica)
    assert d.urgencia == "Revisión humana"
    assert any("posible urgencia" in m for m in d.motivos)
