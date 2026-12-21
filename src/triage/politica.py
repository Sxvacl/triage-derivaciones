"""Política de seguridad: combina alarmas y clasificador sin bajar nunca la urgencia (R3)."""

from __future__ import annotations

from triage.config import Politica
from triage.modelos import (
    REVISION_HUMANA,
    Clasificacion,
    Decision,
    Especialidad,
    ResultadoAlarmas,
    Urgencia,
    UrgenciaSalida,
    mas_alta,
    rango,
)

MOTIVO_TEXTO = "texto vacío o insuficiente"
MOTIVO_INYECCION = "texto con instrucciones al sistema"
MOTIVO_ALARMA = "señal de alarma no confirmada por el clasificador"
MOTIVO_MODELO_ALARMA = "el modelo ve alarma pero no la marca urgente"
MOTIVO_CONFIANZA = "baja confianza"
MOTIVO_OTRA = "especialidad incierta"


def _motivo_p_urgente(p: float) -> str:
    return f"posible urgencia (p={p:.2f})"


def especialidad_final(
    c: Clasificacion, especialidad_regla: Especialidad | None, *, respaldo: bool, cfg: Politica
) -> Especialidad:
    """Ajuste opcional: si el LLM dice "Otra" y la regla encontró vocabulario de una especialidad, usarla.

    Motivo (docs/EVALUACION.md §4): el LLM usaba "Otra" como si fuera "ninguna" en controles y dolor
    musculoesquelético crónico, y la regla acierta la especialidad por vocabulario. Solo actúa sobre "Otra" y
    nunca toca la urgencia. Desactivado: con el prompt v2 no aporta en datos nuevos.
    """
    if (
        cfg.especialidad_por_regla_si_otra
        and c.probabilistica
        and not respaldo
        and c.especialidad == "Otra"
        and especialidad_regla not in (None, "Otra")
    ):
        assert especialidad_regla is not None
        return especialidad_regla
    return c.especialidad


def _motivos(
    alarmas: ResultadoAlarmas,
    c: Clasificacion,
    sugerida: Urgencia,
    especialidad: Especialidad,
    *,
    respaldo: bool,
    texto_suficiente: bool,
    cfg: Politica,
) -> list[str]:
    motivos: list[str] = []
    if not texto_suficiente:
        motivos.append(MOTIVO_TEXTO)
    if alarmas.inyeccion:
        motivos.append(MOTIVO_INYECCION)
    if alarmas.hay_urgente and c.urgencia != "Urgente":
        motivos.append(MOTIVO_ALARMA)
    if c.senal_afirmada and sugerida != "Urgente":
        motivos.append(MOTIVO_MODELO_ALARMA)
    if c.probabilistica and not respaldo and texto_suficiente:
        if sugerida != "Urgente" and c.p_urgente >= cfg.umbral_p_urgente:
            motivos.append(_motivo_p_urgente(c.p_urgente))
        umbral = cfg.umbral_confianza_regular if sugerida == "Regular" else cfg.umbral_confianza
        if c.p_urgencia[sugerida] < umbral:
            motivos.append(MOTIVO_CONFIANZA)
        if especialidad == "Otra" and c.conf_especialidad < cfg.umbral_confianza_otra:
            motivos.append(MOTIVO_OTRA)
    return motivos


def decidir(
    alarmas: ResultadoAlarmas,
    c: Clasificacion,
    *,
    respaldo: bool,
    texto_suficiente: bool,
    cfg: Politica,
    especialidad_regla: Especialidad | None = None,
) -> Decision:
    """Urgencia sugerida = la más alta entre alarmas y clasificador; ante cualquier motivo → revisión."""
    sugerida = mas_alta(c.urgencia, alarmas.nivel_max) if alarmas.nivel_max else c.urgencia
    especialidad = especialidad_final(c, especialidad_regla, respaldo=respaldo, cfg=cfg)
    motivos = _motivos(
        alarmas, c, sugerida, especialidad, respaldo=respaldo, texto_suficiente=texto_suficiente, cfg=cfg
    )
    if respaldo:
        confianza = cfg.confianza_respaldo
    elif c.probabilistica:
        confianza = min(c.p_urgencia[sugerida], c.conf_especialidad)
    else:
        confianza = cfg.confianza_regla
    urgencia: UrgenciaSalida = REVISION_HUMANA if motivos else sugerida
    return Decision(
        especialidad=especialidad,
        urgencia=urgencia,
        urgencia_sugerida=sugerida,
        confianza=round(confianza, 2),
        motivos=tuple(motivos),
        respaldo=respaldo,
        subida_por_regla=rango(sugerida) > rango(c.urgencia),
    )
