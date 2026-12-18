"""Set de validación independiente (eval/validacion_especialidad.csv) para decidir el ajuste de especialidad.

Se escribió y versionó ANTES de evaluar el ajuste: es la prueba honesta, porque el ajuste se ideó mirando
los errores en las 40 etiquetadas.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from triage.config import CostosError, Politica
from triage.evaluacion.analisis import casos_con_politica, resumen
from triage.evaluacion.metricas import Caso, Resumen
from triage.evaluacion.reporte import frac, tabla
from triage.modelos import Derivacion, Especialidad, Etiqueta, Urgencia
from triage.pipeline import Resultado


def leer_validacion(ruta: Path) -> tuple[list[Derivacion], dict[str, Etiqueta]]:
    with ruta.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    derivaciones = [Derivacion(id=r["id"], texto=r["texto"]) for r in filas]
    etiquetas = {
        r["id"]: Etiqueta(
            id=r["id"],
            especialidad=cast(Especialidad, r["especialidad"]),
            urgencia=cast(Urgencia, r["urgencia"]),
            senal_de_alarma=False,
        )
        for r in filas
    }
    return derivaciones, etiquetas


def con_ajuste(pol: Politica, activo: bool) -> Politica:
    return pol.model_copy(update={"especialidad_por_regla_si_otra": activo})


def fallos_especialidad(casos: Sequence[Caso]) -> list[str]:
    return [f"{c.id} ({c.esp_real} → {c.esp_pred})" for c in casos if c.esp_pred != c.esp_real]


def _celdas(r: Resumen) -> tuple[str, str]:
    return frac(r.aciertos_especialidad, r.n), frac(r.ambas_correctas, r.n)


def fila_ajuste(
    nombre: str,
    oficiales: tuple[Sequence[Resultado], dict[str, Etiqueta]],
    validacion: tuple[Sequence[Resultado], dict[str, Etiqueta]],
    pol: Politica,
    costos: CostosError,
) -> tuple[str, str, str, str, str]:
    r40 = resumen(nombre, casos_con_politica(oficiales[0], oficiales[1], pol), costos)
    r30 = resumen(nombre, casos_con_politica(validacion[0], validacion[1], pol), costos)
    return (nombre, *_celdas(r40), *_celdas(r30))


def tabla_ajuste(filas: Sequence[tuple[str, str, str, str, str]]) -> str:
    return tabla(
        (
            "Sistema",
            "40 etiquetadas · especialidad",
            "40 · ambas correctas",
            "Validación nueva (30) · especialidad",
            "Validación · ambas correctas",
        ),
        filas,
    )
