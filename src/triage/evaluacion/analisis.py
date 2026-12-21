"""Análisis sobre resultados ya calculados: sistemas, barrido, ablación, calibración, consistencia, errores.

Todo se recalcula desde la traza del pipeline (no vuelve a llamar a ningún modelo).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from triage.config import CostosError, Politica
from triage.evaluacion.metricas import Caso, Resumen, percentil, resumir
from triage.modelos import ESPECIALIDADES, URGENCIAS, Decision, Etiqueta, ResultadoAlarmas
from triage.pipeline import Resultado
from triage.politica import decidir
from triage.texto import normalizar

UMBRALES_P_URGENTE = (0.05, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 1.01)
UMBRALES_CONFIANZA = (0.0, 0.50, 0.60, 0.70, 0.80, 0.90)
TRAMOS_CONFIANZA = ((0.0, 0.70), (0.70, 0.85), (0.85, 0.95), (0.95, 1.01))


def etiquetados(resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta]) -> list[Resultado]:
    return [r for r in resultados if r.propuesta.derivacion_id in etiquetas]


def _caso(r: Resultado, e: Etiqueta, d: Decision | None = None) -> Caso:
    if d is None:
        p = r.propuesta
        return Caso(
            p.derivacion_id, e.especialidad, e.urgencia, p.especialidad, p.urgencia, p.urgencia_sugerida
        )
    return Caso(e.id, e.especialidad, e.urgencia, d.especialidad, d.urgencia, d.urgencia_sugerida)


def casos_final(resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta]) -> list[Caso]:
    """Lo que entrega el componente completo (con política)."""
    return [_caso(r, etiquetas[r.propuesta.derivacion_id]) for r in etiquetados(resultados, etiquetas)]


def casos_crudos(resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta]) -> list[Caso]:
    """Lo que dice el clasificador solo (sin alarmas ni revisión humana)."""
    casos = []
    for r in etiquetados(resultados, etiquetas):
        e, c = etiquetas[r.propuesta.derivacion_id], r.clasificacion
        casos.append(Caso(e.id, e.especialidad, e.urgencia, c.especialidad, c.urgencia, c.urgencia))
    return casos


def casos_con_politica(
    resultados: Sequence[Resultado],
    etiquetas: dict[str, Etiqueta],
    politica: Politica,
    *,
    usar_alarmas: bool = True,
) -> list[Caso]:
    """Recalcula la decisión con otra política (umbrales) o sin el detector de alarmas."""
    casos = []
    for r in etiquetados(resultados, etiquetas):
        alarmas = r.alarmas if usar_alarmas else ResultadoAlarmas()
        d = decidir(
            alarmas,
            r.clasificacion,
            respaldo=r.propuesta.respaldo,
            texto_suficiente=r.texto_suficiente,
            cfg=politica,
            especialidad_regla=r.regla.especialidad,
        )
        casos.append(_caso(r, etiquetas[r.propuesta.derivacion_id], d))
    return casos


def resumen(sistema: str, casos: list[Caso], costos: CostosError) -> Resumen:
    return resumir(sistema, casos, costos, ESPECIALIDADES)


# --- Barrido de umbrales y validación cruzada --------------------------------------------------


@dataclass(frozen=True, slots=True)
class PuntoBarrido:
    umbral_p_urgente: float
    umbral_confianza: float
    resumen: Resumen


def politica_con(base: Politica, p_urgente: float, confianza: float) -> Politica:
    return base.model_copy(
        update={
            "umbral_p_urgente": p_urgente,
            "umbral_confianza": confianza,
            "umbral_confianza_regular": min(0.99, confianza + 0.10) if confianza > 0 else 0.0,
        }
    )


def barrido(
    resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta], base: Politica, costos: CostosError
) -> list[PuntoBarrido]:
    puntos = []
    for pu in UMBRALES_P_URGENTE:
        for co in UMBRALES_CONFIANZA:
            casos = casos_con_politica(resultados, etiquetas, politica_con(base, pu, co))
            puntos.append(PuntoBarrido(pu, co, resumen(f"p≥{pu:.2f}, conf<{co:.2f}", casos, costos)))
    return puntos


def mejor_punto(puntos: Sequence[PuntoBarrido]) -> PuntoBarrido:
    """Criterio: 0 urgentes perdidas (duro); luego menor costo ponderado; luego menos revisión."""
    seguros = [p for p in puntos if p.resumen.urgentes_perdidas == 0] or list(puntos)
    return min(seguros, key=lambda p: (p.resumen.costo_ponderado, p.resumen.tasa_revision))


def validacion_cruzada(
    resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta], base: Politica, costos: CostosError
) -> tuple[Resumen, Counter[tuple[float, float]]]:
    """Leave-one-out: el umbral se elige sin mirar la derivación que se evalúa."""
    filas = etiquetados(resultados, etiquetas)
    casos: list[Caso] = []
    elegidos: Counter[tuple[float, float]] = Counter()
    for i, r in enumerate(filas):
        resto = filas[:i] + filas[i + 1 :]
        p = mejor_punto(barrido(resto, etiquetas, base, costos))
        elegidos[(p.umbral_p_urgente, p.umbral_confianza)] += 1
        pol = politica_con(base, p.umbral_p_urgente, p.umbral_confianza)
        casos += casos_con_politica([r], etiquetas, pol)
    return resumen("LOO-CV", casos, costos), elegidos


def ablacion(
    resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta], pol: Politica, costos: CostosError
) -> list[Resumen]:
    """¿De dónde viene la seguridad? Modelo solo / + umbrales / + alarmas / completo."""
    sin_umbrales = pol.model_copy(
        update={
            "umbral_p_urgente": 1.01,
            "umbral_confianza": 0.0,
            "umbral_confianza_regular": 0.0,
            "umbral_confianza_otra": 0.0,
        }
    )
    return [
        resumen("Modelo solo", casos_crudos(resultados, etiquetas), costos),
        resumen(
            "Modelo + umbrales (sin alarmas)",
            casos_con_politica(resultados, etiquetas, pol, usar_alarmas=False),
            costos,
        ),
        resumen(
            "Modelo + alarmas (sin umbrales)", casos_con_politica(resultados, etiquetas, sin_umbrales), costos
        ),
        resumen("Completo (modelo + alarmas + umbrales)", casos_final(resultados, etiquetas), costos),
    ]


# --- Calibración -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TramoCalibracion:
    desde: float
    hasta: float
    n: int
    aciertos: int
    confianza_media: float

    @property
    def acierto(self) -> float:
        return self.aciertos / self.n if self.n else 0.0


def calibracion(resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta]) -> list[TramoCalibracion]:
    """Acierto de urgencia del modelo por tramo de su propia confianza (¿la confianza es confiable?)."""
    pares = [
        (
            r.clasificacion.conf_urgencia,
            r.clasificacion.urgencia == etiquetas[r.propuesta.derivacion_id].urgencia,
        )
        for r in etiquetados(resultados, etiquetas)
        if not r.propuesta.respaldo
    ]
    tramos = []
    for desde, hasta in TRAMOS_CONFIANZA:
        sel = [(c, ok) for c, ok in pares if desde <= c < hasta]
        media = sum(c for c, _ in sel) / len(sel) if sel else 0.0
        tramos.append(TramoCalibracion(desde, min(hasta, 1.0), len(sel), sum(ok for _, ok in sel), media))
    return tramos


# --- Consistencia en las 80 sin etiqueta -----------------------------------------------------

_NUMEROS = re.compile(r"\b(\d+|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b")


def oraciones(texto: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;])\s+", texto) if s.strip()]


def relleno_administrativo(textos: dict[str, str], min_frecuencia: int = 6) -> set[str]:
    """Oraciones que se repiten en muchas derivaciones: plantilla administrativa, no información clínica."""
    frecuencia = Counter(o for t in textos.values() for o in set(oraciones(t)))
    return {o for o, n in frecuencia.items() if n >= min_frecuencia}


def frase_clinica(textos: dict[str, str], min_frecuencia: int = 6) -> dict[str, str]:
    """Cada texto (ya enmascarado) sin el relleno ni las oraciones con datos personales."""
    relleno = relleno_administrativo(textos, min_frecuencia)
    return {
        i: " ".join(o for o in oraciones(t) if o not in relleno and "[" not in o) for i, t in textos.items()
    }


def grupos_por_frase_clinica(textos: dict[str, str], min_frecuencia: int = 6) -> list[list[str]]:
    """Agrupa derivaciones (id → texto enmascarado) que comparten la misma frase clínica, SIN usar etiquetas.

    Se quita el relleno administrativo; lo que queda, sin números ni lateralidad, identifica la frase
    clínica. Se agrupa por similitud de Jaccard.
    """
    nucleos: dict[str, set[str]] = {}
    for i, clinico in frase_clinica(textos, min_frecuencia).items():
        limpio = _NUMEROS.sub(" ", normalizar(clinico)).replace("derecha", "").replace("izquierda", "")
        nucleos[i] = set(re.findall(r"\w+", limpio))
    ids = list(nucleos)
    padre = {i: i for i in ids}

    def raiz(i: str) -> str:
        while padre[i] != i:
            i = padre[i]
        return i

    for a_i, a in enumerate(ids):
        for b in ids[a_i + 1 :]:
            union = nucleos[a] | nucleos[b]
            if union and len(nucleos[a] & nucleos[b]) / len(union) >= 0.7:
                padre[raiz(b)] = raiz(a)
    grupos: dict[str, list[str]] = {}
    for i in ids:
        grupos.setdefault(raiz(i), []).append(i)
    return sorted(grupos.values(), key=lambda g: g[0])


@dataclass(frozen=True, slots=True)
class Consistencia:
    grupos: int
    grupos_consistentes: int
    acuerdo_con_etiqueta_del_grupo: int
    comparables: int


def consistencia(
    resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta], grupos: list[list[str]]
) -> Consistencia:
    """¿Las variantes de una misma frase clínica reciben la misma propuesta? (+ proxy con su etiqueta)."""
    por_id = {r.propuesta.derivacion_id: r.propuesta for r in resultados}
    consistentes = acuerdo = comparables = 0
    for g in grupos:
        propuestas = {(por_id[i].especialidad, por_id[i].urgencia) for i in g}
        consistentes += len(propuestas) == 1
        etiquetada = next((etiquetas[i] for i in g if i in etiquetas), None)
        if etiquetada is None:
            continue
        for i in g:
            if i in etiquetas:
                continue
            p = por_id[i]
            comparables += 1
            acuerdo += p.especialidad == etiquetada.especialidad and p.urgencia in (
                etiquetada.urgencia,
                "Revisión humana",
            )
    return Consistencia(len(grupos), consistentes, acuerdo, comparables)


# --- Detector de alarmas, errores, latencia y costo ------------------------------------------


@dataclass(frozen=True, slots=True)
class RecallAlarmas:
    definicion: str
    detectadas: int
    positivas: int
    falsas_alarmas: int


def _alarma_urgente(a: ResultadoAlarmas) -> bool:
    return a.hay_urgente


def _alguna_senal(a: ResultadoAlarmas) -> bool:
    return bool(a.senales)


def _etiqueta_senal(e: Etiqueta) -> bool:
    return e.senal_de_alarma


def _etiqueta_urgente(e: Etiqueta) -> bool:
    return e.urgencia == "Urgente"


def recall_alarmas(resultados: Sequence[Resultado], etiquetas: dict[str, Etiqueta]) -> list[RecallAlarmas]:
    filas = [(r.alarmas, etiquetas[r.propuesta.derivacion_id]) for r in etiquetados(resultados, etiquetas)]
    out = []
    for nombre, pred, real in (
        ("Nivel Urgente vs `senal_de_alarma`", _alarma_urgente, _etiqueta_senal),
        ("Cualquier señal vs `senal_de_alarma`", _alguna_senal, _etiqueta_senal),
        ("Nivel Urgente vs urgencia = Urgente", _alarma_urgente, _etiqueta_urgente),
    ):
        out.append(
            RecallAlarmas(
                nombre,
                detectadas=sum(pred(a) and real(e) for a, e in filas),
                positivas=sum(real(e) for _, e in filas),
                falsas_alarmas=sum(pred(a) and not real(e) for a, e in filas),
            )
        )
    return out


def errores(casos: list[Caso]) -> list[Caso]:
    """Casos decididos con urgencia o especialidad distinta a la etiqueta (las revisiones no son error)."""
    return [c for c in casos if (not c.revision and c.urg_pred != c.urg_real) or c.esp_pred != c.esp_real]


@dataclass(frozen=True, slots=True)
class FilaErrores:
    dimension: str
    valor: str
    casos: int
    errores: tuple[int, ...]  # uno por sistema, en el orden recibido


def _esp_real(c: Caso) -> str:
    return c.esp_real


def _urg_real(c: Caso) -> str:
    return c.urg_real


def errores_por_tipo(por_sistema: dict[str, list[Caso]]) -> list[FilaErrores]:
    """Errores de cada sistema agrupados por la especialidad y por la urgencia de la etiqueta."""
    filas = []
    for dimension, clave, valores in (
        ("Especialidad", _esp_real, ESPECIALIDADES),
        ("Urgencia", _urg_real, URGENCIAS),
    ):
        for v in valores:
            grupos = [[c for c in casos if clave(c) == v] for casos in por_sistema.values()]
            if grupos and grupos[0]:
                filas.append(
                    FilaErrores(dimension, v, len(grupos[0]), tuple(len(errores(g)) for g in grupos))
                )
    return filas


ETAPAS_DETERMINISTAS = (
    ("enmascarado", "Enmascarado de datos personales"),
    ("alarmas", "Detector de alarmas"),
    ("regla", "Regla simple"),
    ("politica_y_explicacion", "Política de seguridad + explicación"),
)


@dataclass(frozen=True, slots=True)
class TiempoEtapa:
    etapa: str
    p50_ms: float
    p95_ms: float
    max_ms: float


def _tiempo(etapa: str, valores: list[float]) -> TiempoEtapa:
    return TiempoEtapa(etapa, percentil(valores, 50), percentil(valores, 95), max(valores, default=0.0))


def tiempos(resultados: Sequence[Resultado], nombre_modelo: str) -> tuple[list[TiempoEtapa], TiempoEtapa]:
    """Tiempo por etapa y total por derivación.

    Las etapas deterministas se miden en esta corrida. La inferencia del LLM es la latencia medida cuando se
    generó la respuesta (en una corrida desde caché, la llamada en sí no ocurre).
    """
    etapas = [
        _tiempo(nombre, [r.tiempos_ms.get(clave, 0.0) for r in resultados])
        for clave, nombre in ETAPAS_DETERMINISTAS
    ]
    con_modelo = [r for r in resultados if r.clasificacion.latencia_ms > 0]
    if con_modelo:
        etapas.insert(
            3,
            _tiempo(
                f"Inferencia del LLM ({nombre_modelo})", [r.clasificacion.latencia_ms for r in con_modelo]
            ),
        )

    def total(r: Resultado) -> float:
        base = sum(r.tiempos_ms.get(clave, 0.0) for clave, _ in ETAPAS_DETERMINISTAS)
        modelo = r.clasificacion.latencia_ms or r.tiempos_ms.get("clasificador", 0.0)
        return base + modelo

    return etapas, _tiempo("Total por derivación", [total(r) for r in resultados])


@dataclass(frozen=True, slots=True)
class Operacion:
    llamadas: int
    p50_ms: float
    p95_ms: float
    tokens_entrada_medio: float
    tokens_salida_medio: float
    costo_por_derivacion: float
    respaldos: int


def operacion(resultados: Sequence[Resultado]) -> Operacion:
    con_modelo = [r.propuesta for r in resultados if not r.propuesta.respaldo and r.texto_suficiente]
    lat = [p.latencia_ms for p in con_modelo if p.latencia_ms > 0]
    n = len(con_modelo) or 1
    return Operacion(
        llamadas=len(con_modelo),
        p50_ms=percentil(lat, 50),
        p95_ms=percentil(lat, 95),
        tokens_entrada_medio=sum(p.tokens_entrada for p in con_modelo) / n,
        tokens_salida_medio=sum(p.tokens_salida for p in con_modelo) / n,
        costo_por_derivacion=sum(p.costo_usd for p in con_modelo) / n,
        respaldos=sum(r.propuesta.respaldo for r in resultados),
    )
