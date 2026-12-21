"""Pruebas unitarias por módulo: texto, regla simple, métricas, análisis, formato de salida."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import ClasificadorFalso, clasificacion_fija
from triage.config import Config
from triage.datos import COLUMNAS_SALIDA, escribir_salida
from triage.evaluacion.analisis import frase_clinica, grupos_por_frase_clinica
from triage.evaluacion.metricas import Caso, costo_caso, macro_f1, wilson
from triage.modelos import Derivacion, Etiqueta, Propuesta
from triage.pii import enmascarar
from triage.pipeline import Componentes, procesar_lote
from triage.regla_simple import ReglaSimple
from triage.texto import esta_negado, normalizar


def test_normalizar_conserva_posiciones() -> None:
    texto = "Dolor TORÁCICO y Ñandú"
    assert len(normalizar(texto)) == len(texto)
    assert normalizar(texto) == "dolor toracico y nandu"


@pytest.mark.parametrize(
    ("frase", "termino", "negado"),
    [
        ("sin dolor de pecho", "dolor", True),
        ("sin dolor de pecho ni falta de aire", "falta", True),
        ("sin fiebre, con ampollas", "ampollas", False),
        ("sin antecedentes pero con dolor toracico", "dolor", False),
        ("dolor toracico opresivo", "dolor", False),
    ],
)
def test_alcance_de_negacion(config: Config, frase: str, termino: str, negado: bool) -> None:
    neg = config.alarmas.negacion
    pos = frase.index(termino)
    assert esta_negado(frase, pos, neg.claves, neg.terminadores, neg.ventana_tokens) is negado


def test_regla_simple_es_ingenua_con_negaciones(config: Config) -> None:
    regla = ReglaSimple(config.regla)
    r = regla.clasificar("Control de colon irritable estable, sin sangrado.")
    assert r.urgencia == "Urgente"  # error esperado del baseline: no maneja negaciones
    assert r.especialidad == "Gastroenterología"


def test_wilson_es_conservador_con_n_chico() -> None:
    bajo, alto = wilson(8, 8)
    assert alto == pytest.approx(1.0)
    assert 0.6 < bajo < 0.7  # 8/8 no prueba 100 %: el límite inferior es ~68 %


def test_costo_ponderado(config: Config) -> None:
    costos = config.settings.costos_error
    assert costo_caso(Caso("x", "Otra", "Urgente", "Otra", "Regular", "Regular"), costos) == 10
    assert costo_caso(Caso("x", "Otra", "Urgente", "Otra", "Revisión humana", "Urgente"), costos) == 0.5
    assert costo_caso(Caso("x", "Otra", "Regular", "Otra", "Preferente", "Preferente"), costos) == 1
    assert costo_caso(Caso("x", "Otra", "Regular", "Otra", "Regular", "Regular"), costos) == 0


def test_macro_f1() -> None:
    assert macro_f1(["a", "a", "b"], ["a", "a", "b"], ["a", "b"]) == 1.0
    assert macro_f1(["a", "b"], ["b", "a"], ["a", "b"]) == 0.0


def test_grupos_por_frase_clinica_recupera_las_40_plantillas(
    derivaciones: list[Derivacion], etiquetas: dict[str, Etiqueta]
) -> None:
    textos = {d.id: enmascarar(d.texto).texto for d in derivaciones}
    grupos = grupos_por_frase_clinica(textos)
    assert len(grupos) == 40
    assert all(sum(i in etiquetas for i in g) == 1 for g in grupos)  # verificación, no se usa para agrupar
    assert all(len(g) == 3 for g in grupos)  # 40 frases clínicas × 3 variantes


def test_frase_clinica_quita_relleno_y_datos_personales() -> None:
    relleno = "Derivación desde atención primaria."
    textos = {f"D{i}": f"{relleno} Frase clínica {i}." for i in range(6)}
    textos["P"] = f"{relleno} Paciente [NOMBRE]. Dolor lumbar."
    clinica = frase_clinica(textos)
    assert clinica["D0"] == "Frase clínica 0."
    assert clinica["P"] == "Dolor lumbar."


def test_salida_tiene_formato_exacto(tmp_path: Path, componentes_con: Callable[[Any], Componentes]) -> None:
    falso = ClasificadorFalso(lambda _t: clasificacion_fija("Preferente", "Salud mental", 0.8))
    der = [
        Derivacion("DER-900", "Crisis de angustia cada semana con temor a salir de casa, sin ideas de daño.")
    ]
    propuestas: list[Propuesta] = [r.propuesta for r in procesar_lote(der, componentes_con(falso))]
    ruta = tmp_path / "salida.csv"
    escribir_salida(ruta, propuestas)
    crudo = ruta.read_bytes()
    assert not crudo.startswith(b"\xef\xbb\xbf")  # sin BOM
    assert crudo.split(b"\r\n")[0].decode() == ",".join(COLUMNAS_SALIDA)
    assert "Salud mental" in crudo.decode("utf-8")
    assert propuestas[0].urgencia in ("Urgente", "Preferente", "Regular", "Revisión humana")
