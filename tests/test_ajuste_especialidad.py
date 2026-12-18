"""Ajuste de especialidad: solo reemplaza "Otra" del LLM por la de la regla; nunca toca la urgencia."""

from __future__ import annotations

import pytest

from tests.conftest import clasificacion_fija
from triage.config import Config
from triage.modelos import Especialidad, ResultadoAlarmas
from triage.politica import decidir


@pytest.mark.parametrize(
    ("activo", "esp_llm", "esp_regla", "esperada"),
    [
        (True, "Otra", "Traumatología", "Traumatología"),  # el caso que motiva el ajuste
        (True, "Otra", "Otra", "Otra"),  # la regla tampoco sabe: se mantiene
        (True, "Otra", None, "Otra"),
        (True, "Cardiología", "Traumatología", "Cardiología"),  # solo actúa sobre "Otra"
        (False, "Otra", "Traumatología", "Otra"),  # desactivado: sin cambios
    ],
)
def test_ajuste_solo_actua_sobre_otra(
    config: Config, activo: bool, esp_llm: Especialidad, esp_regla: Especialidad | None, esperada: str
) -> None:
    pol = config.settings.politica.model_copy(update={"especialidad_por_regla_si_otra": activo})
    c = clasificacion_fija("Preferente", esp_llm, 0.9)
    d = decidir(
        ResultadoAlarmas(), c, respaldo=False, texto_suficiente=True, cfg=pol, especialidad_regla=esp_regla
    )
    assert d.especialidad == esperada
    assert d.urgencia_sugerida == "Preferente"  # la urgencia no cambia


def test_ajuste_no_actua_en_respaldo(config: Config) -> None:
    pol = config.settings.politica.model_copy(update={"especialidad_por_regla_si_otra": True})
    c = clasificacion_fija("Regular", "Otra", 0.9)
    d = decidir(
        ResultadoAlarmas(),
        c,
        respaldo=True,
        texto_suficiente=True,
        cfg=pol,
        especialidad_regla="Dermatología",
    )
    assert d.especialidad == "Otra"  # en respaldo la especialidad ya viene de la regla
