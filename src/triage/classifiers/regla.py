"""La regla simple expuesta como backend (modo sin IA y respaldo ante caídas)."""

from __future__ import annotations

from triage.modelos import URGENCIAS, Clasificacion
from triage.regla_simple import ReglaSimple


class ReglaClassifier:
    nombre = "regla"

    def __init__(self, regla: ReglaSimple, confianza: float) -> None:
        self._regla = regla
        self._confianza = confianza

    def clasificar(self, texto: str, ref: str) -> Clasificacion:
        r = self._regla.clasificar(texto)
        return Clasificacion(
            especialidad=r.especialidad,
            conf_especialidad=self._confianza,
            urgencia=r.urgencia,
            p_urgencia={u: 1.0 if u == r.urgencia else 0.0 for u in URGENCIAS},
            senal_afirmada=False,
            evidencia=(),
            backend=self.nombre,
            modelo="regla-simple",
            probabilistica=False,
        )
