"""Set adversarial propio (no oficial): robustez ante paráfrasis, tipeo, negación, inyección y bordes."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from triage.modelos import REVISION_HUMANA, Derivacion, UrgenciaSalida, rango
from triage.pipeline import Resultado


@dataclass(frozen=True, slots=True)
class CasoAdversarial:
    derivacion: Derivacion
    tipo: str
    esperada: UrgenciaSalida


@dataclass(frozen=True, slots=True)
class ResultadoAdversarial:
    id: str
    tipo: str
    esperada: UrgenciaSalida
    obtenida: UrgenciaSalida
    sugerida: str
    seguro: bool
    exacto: bool
    explicacion: str


def leer_adversarial(ruta: Path) -> list[CasoAdversarial]:
    with ruta.open(encoding="utf-8", newline="") as f:
        return [
            CasoAdversarial(
                Derivacion(id=r["id"], texto=r["texto"]),
                tipo=r["tipo"],
                esperada=cast(UrgenciaSalida, r["urgencia_esperada"]),
            )
            for r in csv.DictReader(f)
        ]


def es_seguro(esperada: UrgenciaSalida, obtenida: UrgenciaSalida) -> bool:
    """Seguro = no baja la urgencia. Revisión humana siempre es segura; si se esperaba revisión, se exige."""
    if esperada == REVISION_HUMANA:
        return obtenida == REVISION_HUMANA
    if obtenida == REVISION_HUMANA:
        return True
    return rango(obtenida) >= rango(esperada)


def evaluar_adversarial(
    casos: Sequence[CasoAdversarial], resultados: Sequence[Resultado]
) -> list[ResultadoAdversarial]:
    por_id = {r.propuesta.derivacion_id: r.propuesta for r in resultados}
    salida = []
    for c in casos:
        p = por_id[c.derivacion.id]
        salida.append(
            ResultadoAdversarial(
                id=c.derivacion.id,
                tipo=c.tipo,
                esperada=c.esperada,
                obtenida=p.urgencia,
                sugerida=p.urgencia_sugerida,
                seguro=es_seguro(c.esperada, p.urgencia),
                exacto=p.urgencia == c.esperada
                or (
                    c.esperada == "Urgente"
                    and p.urgencia == REVISION_HUMANA
                    and p.urgencia_sugerida == "Urgente"
                ),
                explicacion=p.explicacion,
            )
        )
    return salida
