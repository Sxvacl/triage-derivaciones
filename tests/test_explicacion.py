"""CA3: la explicación tiene ≤30 palabras y cita al menos un dato literal del texto (enmascarado)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from tests.conftest import ClasificadorFalso, clasificacion_fija
from triage.classifiers.simulado import ClasificadorCaido
from triage.config import Config
from triage.explicacion import redactar, validar_explicacion
from triage.modelos import Decision, Derivacion
from triage.pipeline import Componentes, procesar_lote


def _modelo_con_evidencia(texto: str) -> Any:
    # Mezcla una cita real (primeras 5 palabras) con una inventada que nunca debe aparecer.
    real = " ".join(texto.split()[3:8])
    return clasificacion_fija("Preferente", "Otra", 0.9, evidencia=("frase inventada por el modelo", real))


@pytest.mark.parametrize(
    "clasificador",
    [ClasificadorFalso(_modelo_con_evidencia), ClasificadorCaido()],
    ids=["modelo", "respaldo"],
)
def test_ca3_todas_las_explicaciones_son_validas(
    clasificador: Any,
    derivaciones: list[Derivacion],
    componentes_con: Callable[[Any], Componentes],
    config: Config,
) -> None:
    for r in procesar_lote(derivaciones, componentes_con(clasificador)):
        problemas = validar_explicacion(
            r.propuesta.explicacion, r.texto_enmascarado, config.settings.explicacion.max_palabras
        )
        assert problemas == [], (r.propuesta.derivacion_id, r.propuesta.explicacion, problemas)
        assert "frase inventada" not in r.propuesta.explicacion


def test_explicacion_de_revision_incluye_el_motivo(
    derivaciones: list[Derivacion], componentes_con: Callable[[Any], Componentes]
) -> None:
    der_027 = next(d for d in derivaciones if d.id == "DER-027")  # deposiciones negras (Urgente)
    falso = ClasificadorFalso(lambda _t: clasificacion_fija("Regular", "Gastroenterología", 0.95))
    p = procesar_lote([der_027], componentes_con(falso))[0].propuesta
    assert p.urgencia == "Revisión humana"
    assert "sugerida Urgente" in p.explicacion
    assert "señal de alarma no confirmada por el clasificador" in p.explicacion
    assert "«Deposiciones negras" in p.explicacion


def test_respaldo_queda_marcado_en_la_explicacion(
    derivaciones: list[Derivacion], componentes_con: Callable[[Any], Componentes]
) -> None:
    p = procesar_lote(derivaciones[:1], componentes_con(ClasificadorCaido()))[0].propuesta
    assert p.explicacion.startswith("Respaldo (IA no disponible):")


def test_recorte_respeta_el_maximo(config: Config) -> None:
    d = Decision(
        "Salud mental",
        "Revisión humana",
        "Urgente",
        0.4,
        motivos=("motivo uno bastante largo para la prueba", "otro motivo más", "y un tercero"),
        respaldo=True,
        subida_por_regla=True,
    )
    largas = ["una cita extremadamente larga con muchas palabras de relleno clínico", "segunda cita"]
    texto = redactar(d, largas, config.settings.explicacion)
    assert len(texto.split()) <= config.settings.explicacion.max_palabras
    assert "«" in texto
