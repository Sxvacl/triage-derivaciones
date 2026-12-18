"""Métricas (R5): primero seguridad (urgentes perdidas), luego carga de revisión y acierto."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from triage.config import CostosError
from triage.modelos import REVISION_HUMANA, Especialidad, Urgencia, UrgenciaSalida, rango


@dataclass(frozen=True, slots=True)
class Caso:
    """Una derivación etiquetada con lo que propuso un sistema."""

    id: str
    esp_real: Especialidad
    urg_real: Urgencia
    esp_pred: Especialidad
    urg_pred: UrgenciaSalida
    urg_sugerida: Urgencia

    @property
    def revision(self) -> bool:
        return self.urg_pred == REVISION_HUMANA


@dataclass(frozen=True, slots=True)
class Resumen:
    sistema: str
    n: int
    urgentes: int
    urgentes_perdidas: int
    urgentes_a_preferente: int
    sensibilidad_segura: float
    ic_sensibilidad: tuple[float, float]
    revisiones: int
    tasa_revision: float
    decididos: int
    acc_urgencia_decididos: float
    ic_acc_urgencia: tuple[float, float]
    acc_especialidad: float
    macro_f1_especialidad: float
    costo_ponderado: float
    aciertos_urgencia_decididos: int = 0
    aciertos_especialidad: int = 0
    ambas_correctas: int = 0

    @property
    def costo_por_derivacion(self) -> float:
        return self.costo_ponderado / self.n if self.n else 0.0


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalo de Wilson al 95 % para una proporción k/n (honesto con n chico)."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    margen = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centro - margen), min(1.0, centro + margen))


def costo_caso(c: Caso, costos: CostosError) -> float:
    """Costo de un resultado: revisión cuesta poco; bajar una urgencia cuesta mucho."""
    if c.revision:
        return costos.revision_humana
    pred = c.urg_pred
    assert pred != REVISION_HUMANA
    if c.urg_real == "Urgente" and pred == "Regular":
        return costos.urgente_a_regular
    if c.urg_real == "Urgente" and pred == "Preferente":
        return costos.urgente_a_preferente
    if c.urg_real == "Preferente" and pred == "Regular":
        return costos.preferente_a_regular
    if rango(pred) > rango(c.urg_real):
        return costos.sobre_triage
    return 0.0


def macro_f1(reales: list[str], predichos: list[str], clases: Iterable[str]) -> float:
    """Promedio simple del F1 por clase (solo clases presentes en reales o predichos)."""
    f1s = []
    for clase in clases:
        tp = sum(r == clase and p == clase for r, p in zip(reales, predichos, strict=True))
        fp = sum(r != clase and p == clase for r, p in zip(reales, predichos, strict=True))
        fn = sum(r == clase and p != clase for r, p in zip(reales, predichos, strict=True))
        if tp + fp + fn == 0:
            continue
        f1s.append(2 * tp / (2 * tp + fp + fn))
    return sum(f1s) / len(f1s) if f1s else 0.0


def resumir(sistema: str, casos: list[Caso], costos: CostosError, clases_esp: Iterable[str]) -> Resumen:
    urgentes = [c for c in casos if c.urg_real == "Urgente"]
    seguros = sum(c.urg_pred in ("Urgente", REVISION_HUMANA) for c in urgentes)
    decididos = [c for c in casos if not c.revision]
    aciertos = sum(c.urg_pred == c.urg_real for c in decididos)
    return Resumen(
        sistema=sistema,
        n=len(casos),
        urgentes=len(urgentes),
        urgentes_perdidas=sum(c.urg_pred == "Regular" for c in urgentes),
        urgentes_a_preferente=sum(c.urg_pred == "Preferente" for c in urgentes),
        sensibilidad_segura=seguros / len(urgentes) if urgentes else 1.0,
        ic_sensibilidad=wilson(seguros, len(urgentes)),
        revisiones=len(casos) - len(decididos),
        tasa_revision=(len(casos) - len(decididos)) / len(casos) if casos else 0.0,
        decididos=len(decididos),
        acc_urgencia_decididos=aciertos / len(decididos) if decididos else 0.0,
        ic_acc_urgencia=wilson(aciertos, len(decididos)),
        acc_especialidad=sum(c.esp_pred == c.esp_real for c in casos) / len(casos) if casos else 0.0,
        macro_f1_especialidad=macro_f1([c.esp_real for c in casos], [c.esp_pred for c in casos], clases_esp),
        costo_ponderado=sum(costo_caso(c, costos) for c in casos),
        aciertos_urgencia_decididos=aciertos,
        aciertos_especialidad=sum(c.esp_pred == c.esp_real for c in casos),
        # Acierto completo: especialidad y urgencia final iguales a la etiqueta (una revisión no es acierto).
        ambas_correctas=sum(c.esp_pred == c.esp_real and c.urg_pred == c.urg_real for c in casos),
    )


def matriz(
    casos: list[Caso],
    real: Callable[[Caso], str],
    pred: Callable[[Caso], str],
) -> dict[tuple[str, str], int]:
    """Conteos (real, predicho) para una matriz de confusión."""
    m: dict[tuple[str, str], int] = {}
    for c in casos:
        clave = (real(c), pred(c))
        m[clave] = m.get(clave, 0) + 1
    return m


def percentil(valores: list[float], q: float) -> float:
    """Percentil con interpolación lineal (q en [0,100])."""
    if not valores:
        return 0.0
    orden = sorted(valores)
    pos = (len(orden) - 1) * q / 100
    bajo, alto = math.floor(pos), math.ceil(pos)
    return orden[bajo] + (orden[alto] - orden[bajo]) * (pos - bajo)
