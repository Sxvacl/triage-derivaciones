"""Explicación breve (≤30 palabras) con citas literales del texto enmascarado (CA3).

Plantilla determinística; las citas se delimitan con « » y siempre se verifican contra el texto.
"""

from __future__ import annotations

import re

from triage.config import ExplicacionCfg
from triage.modelos import REVISION_HUMANA, Clasificacion, Decision, ResultadoAlarmas, ResultadoRegla
from triage.texto import MARCADORES_PII, limites_oracion, normalizar, palabras

_CITA = re.compile(r"«([^»]+)»")
_PUNTUACION_FINAL = ",;:."
# Una cita no debe terminar colgando en una palabra funcional ("…mejora con la dieta, sin").
_PALABRAS_COLGANTES = frozenset(
    (
        "sin", "con", "y", "de", "del", "la", "el", "los", "las", "en", "a", "al",
        "para", "por", "que", "ni", "o", "u", "se", "su", "sus", "un", "una",
    )
)  # fmt: skip
PREFIJO_RESPALDO = "Respaldo (IA no disponible):"


def _tiene_marcador(fragmento: str) -> bool:
    return "[" in fragmento or any(m in fragmento for m in MARCADORES_PII)


def _ventana(texto: str, inicio: int, max_palabras: int) -> tuple[int, int] | None:
    """Hasta `max_palabras` palabras de la oración que contiene `inicio`, sin marcadores de PII."""
    o_ini, o_fin = limites_oracion(texto, inicio)
    ws = [w for w in palabras(texto, o_ini, o_fin) if not _tiene_marcador(texto[w[0] : w[1]])]
    if not ws:
        return None
    idx = next((i for i, w in enumerate(ws) if w[1] > inicio), len(ws) - 1)
    desde = max(0, idx - 2)
    sel = ws[desde : desde + max_palabras]
    # Solo palabras contiguas en el original (si un marcador quedó al medio, se corta ahí).
    fin_i = 1
    while fin_i < len(sel) and not _tiene_marcador(texto[sel[fin_i - 1][1] : sel[fin_i][0]]):
        fin_i += 1
    while fin_i > 1 and normalizar(texto[sel[fin_i - 1][0] : sel[fin_i - 1][1]]).strip(",;:.") in (
        _PALABRAS_COLGANTES
    ):
        fin_i -= 1
    ini, fin = sel[0][0], sel[fin_i - 1][1]
    while fin > ini and texto[fin - 1] in _PUNTUACION_FINAL:
        fin -= 1
    return (ini, fin) if fin > ini else None


def _ubicar(texto: str, cita: str) -> int | None:
    pos = texto.find(cita)
    if pos >= 0:
        return pos
    pos = normalizar(texto).find(normalizar(cita).strip())
    return pos if pos >= 0 and cita.strip() else None


def _candidatos(
    texto: str, alarmas: ResultadoAlarmas, regla: ResultadoRegla, clasif: Clasificacion
) -> list[tuple[int, bool]]:
    """(posición, es_vocabulario_clinico) por relevancia: alarmas, evidencia del modelo, palabras clave.

    La evidencia del modelo puede caer en texto administrativo, por eso solo puede ser la PRIMERA cita;
    las siguientes deben venir de una alarma o de una palabra clave. Las palabras clave de urgencia
    Regular (p. ej. "control") se omiten: suelen caer en texto administrativo.
    """
    posiciones = [(s.inicio, True) for s in sorted(alarmas.senales, key=lambda s: s.nivel != "Urgente")]
    posiciones += [(p, False) for e in clasif.evidencia if (p := _ubicar(texto, e)) is not None]
    if regla.urgencia != "Regular":
        posiciones += [(c.inicio, True) for c in regla.coincidencias_urgencia]
    posiciones += [(c.inicio, True) for c in regla.coincidencias_especialidad]
    return posiciones


def _respaldo_oracion(texto: str) -> list[int]:
    """Último recurso: la segunda oración (la primera suele ser el encabezado) o la primera."""
    oraciones = [m.start() for m in re.finditer(r"[^.;:!?\n]+", texto)]
    return oraciones[1:2] + oraciones[:1]


def citas(
    texto: str, alarmas: ResultadoAlarmas, regla: ResultadoRegla, clasif: Clasificacion, cfg: ExplicacionCfg
) -> list[str]:
    """Fragmentos literales del texto, sin repetir zonas; hasta `max_citas`, al menos uno si hay texto."""
    elegidas: list[tuple[int, int]] = []
    for pos, clinico in _candidatos(texto, alarmas, regla, clasif):
        if elegidas and not clinico:
            continue
        v = _ventana(texto, pos, cfg.max_palabras_cita)
        if v and all(v[1] <= a or v[0] >= b for a, b in elegidas):
            elegidas.append(v)
        if len(elegidas) == cfg.max_citas:
            break
    if not elegidas:
        for pos in _respaldo_oracion(texto):
            if v := _ventana(texto, pos, cfg.max_palabras_cita):
                elegidas.append(v)
                break
    return [texto[a:b] for a, b in elegidas]


def _cabeza(decision: Decision, motivos: tuple[str, ...]) -> str:
    if decision.urgencia == REVISION_HUMANA:
        cabeza = (
            f"{REVISION_HUMANA} (sugerida {decision.urgencia_sugerida}, {decision.especialidad}): "
            f"{'; '.join(motivos)};"
        )
    else:
        cabeza = f"{decision.urgencia}/{decision.especialidad}:"
    return f"{PREFIJO_RESPALDO} {cabeza}" if decision.respaldo else cabeza


def _componer(cabeza: str, fragmentos: list[str]) -> str:
    if not fragmentos:
        return f"{cabeza} sin datos citables en el texto."
    return f"{cabeza} menciona {', '.join(f'«{f}»' for f in fragmentos)}."


def redactar(decision: Decision, fragmentos: list[str], cfg: ExplicacionCfg) -> str:
    """Arma la explicación y la recorta (menos citas, menos motivos, citas más cortas) hasta ≤ máximo."""
    motivos = decision.motivos
    frags = list(fragmentos)
    while True:
        texto = _componer(_cabeza(decision, motivos), frags)
        n = len(texto.split())
        if n <= cfg.max_palabras:
            return texto
        if len(frags) > 1:
            frags.pop()
        elif len(motivos) > 1:
            motivos = motivos[:1]
        elif frags and len(frags[0].split()) > 1:
            frags[0] = " ".join(frags[0].split()[: max(1, len(frags[0].split()) - (n - cfg.max_palabras))])
        else:
            return " ".join(texto.split()[: cfg.max_palabras])


def explicar(
    texto: str,
    decision: Decision,
    *,
    alarmas: ResultadoAlarmas,
    regla: ResultadoRegla,
    clasif: Clasificacion,
    cfg: ExplicacionCfg,
) -> str:
    """Explicación final de una decisión, con citas literales de `texto` (ya enmascarado)."""
    return redactar(decision, citas(texto, alarmas, regla, clasif, cfg), cfg)


def validar_explicacion(explicacion: str, texto: str, max_palabras: int) -> list[str]:
    """Problemas encontrados (lista vacía = válida): largo, cita literal y ausencia de marcadores."""
    problemas = []
    if len(explicacion.split()) > max_palabras:
        problemas.append(f"más de {max_palabras} palabras")
    encontradas = _CITA.findall(explicacion)
    if not encontradas or not all(c in texto for c in encontradas):
        problemas.append("sin cita literal del texto")
    if any(m in explicacion for m in MARCADORES_PII):
        problemas.append("contiene un marcador de dato personal")
    return problemas
