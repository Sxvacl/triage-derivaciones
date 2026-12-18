"""Orquesta la evaluación: corre cada backend, calcula análisis y escribe reports/ y el README."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from triage.auditoria import Auditoria
from triage.config import RAIZ, Config, cargar_config
from triage.datos import leer_derivaciones, leer_etiquetas
from triage.evaluacion import analisis as an
from triage.evaluacion import graficos, reporte
from triage.evaluacion.adversarial import evaluar_adversarial, leer_adversarial
from triage.evaluacion.metricas import Resumen, matriz
from triage.modelos import ESPECIALIDADES, URGENCIAS, Etiqueta
from triage.pipeline import Resultado, construir, crear_clasificador, procesar_lote

log = logging.getLogger(__name__)

PREFERENCIA_PRINCIPAL = ("gemma-local", "qwen-local", "claude-opus", "claude-haiku")


@dataclass(frozen=True)
class Corrida:
    backend: str
    nombre: str
    resultados: list[Resultado]
    adversarial: list[Resultado]


def _correr(config: Config, backend: str, solo_cache: bool) -> Corrida | None:
    derivs = leer_derivaciones(RAIZ / "data" / "derivaciones.csv")
    adv = leer_adversarial(RAIZ / "eval" / "adversarial.csv")
    auditoria = Auditoria(None if backend == "regla" else RAIZ / "audit" / f"eval_{backend}.jsonl")
    auditoria.reiniciar()
    comp = construir(config, crear_clasificador(config, backend, auditoria=auditoria, solo_cache=solo_cache))
    resultados = procesar_lote(derivs, comp)
    if backend != "regla" and all(r.propuesta.respaldo for r in resultados if r.texto_suficiente):
        log.warning("Backend %s sin respuestas (¿sin key o sin caché?): se omite de la evaluación", backend)
        return None
    return Corrida(
        backend,
        reporte.NOMBRES.get(backend, backend),
        resultados,
        procesar_lote([a.derivacion for a in adv], comp),
    )


def _tabla_principal(corridas: list[Corrida], etiquetas: dict[str, Etiqueta], config: Config) -> str:
    costos = config.settings.costos_error
    resumenes: list[Resumen] = []
    usd: dict[str, float] = {}
    for c in corridas:
        if c.backend == "regla":
            resumenes.append(
                an.resumen("Regla simple (palabras clave)", an.casos_crudos(c.resultados, etiquetas), costos)
            )
            resumenes.append(
                an.resumen(
                    "Regla + alarmas + política (sin IA / respaldo)",
                    an.casos_final(c.resultados, etiquetas),
                    costos,
                )
            )
            continue
        costo = an.operacion(c.resultados).costo_por_derivacion
        for nombre, casos in (
            (f"{c.nombre} solo", an.casos_crudos(c.resultados, etiquetas)),
            (f"{c.nombre} + política", an.casos_final(c.resultados, etiquetas)),
        ):
            resumenes.append(an.resumen(nombre, casos, costos))
            usd[nombre] = costo
    reporte.escribir_csv(
        RAIZ / "reports" / "tabla_sistemas.csv",
        (
            "sistema",
            "urgentes_perdidas",
            "urgentes",
            "sensibilidad_segura",
            "ic_bajo",
            "ic_alto",
            "tasa_revision",
            "acierto_urgencia_decididos",
            "acierto_especialidad",
            "macro_f1_especialidad",
            "ambas_correctas",
            "costo_error_por_derivacion",
            "usd_por_derivacion",
        ),
        [
            (
                r.sistema,
                r.urgentes_perdidas,
                r.urgentes,
                round(r.sensibilidad_segura, 3),
                round(r.ic_sensibilidad[0], 3),
                round(r.ic_sensibilidad[1], 3),
                round(r.tasa_revision, 3),
                round(r.acc_urgencia_decididos, 3),
                round(r.acc_especialidad, 3),
                round(r.macro_f1_especialidad, 3),
                round(r.ambas_correctas / r.n, 3),
                round(r.costo_por_derivacion, 3),
                usd.get(r.sistema, 0.0),
            )
            for r in resumenes
        ],
    )
    return reporte.tabla_sistemas(resumenes)


def _bloque_principal(p: Corrida, etiquetas: dict[str, Etiqueta], config: Config) -> dict[str, str]:
    pol, costos = config.settings.politica, config.settings.costos_error
    final = an.casos_final(p.resultados, etiquetas)
    puntos = an.barrido(p.resultados, etiquetas, pol, costos)
    elegido = an.mejor_punto(puntos)
    cv, elegidos = an.validacion_cruzada(p.resultados, etiquetas, pol, costos)
    graficos.barrido(
        puntos,
        elegido.umbral_confianza,
        elegido.umbral_p_urgente,
        f"Barrido de umbral · {p.nombre} (confianza mínima {elegido.umbral_confianza:.2f})",
        RAIZ / "reports" / "barrido_umbral.png",
    )
    reporte.escribir_csv(
        RAIZ / "reports" / "barrido.csv",
        (
            "umbral_p_urgente",
            "umbral_confianza",
            "urgentes_perdidas",
            "tasa_revision",
            "acierto_decididos",
            "costo",
        ),
        [
            (
                x.umbral_p_urgente,
                x.umbral_confianza,
                x.resumen.urgentes_perdidas,
                round(x.resumen.tasa_revision, 3),
                round(x.resumen.acc_urgencia_decididos, 3),
                x.resumen.costo_ponderado,
            )
            for x in puntos
        ],
    )
    cols = [*URGENCIAS, "Revisión humana"]
    graficos.matriz_confusion(
        matriz(final, lambda c: c.urg_real, lambda c: c.urg_pred),
        URGENCIAS,
        cols,
        f"Urgencia · {p.nombre} + política (40 etiquetadas)",
        RAIZ / "reports" / "matriz_urgencia.png",
    )
    graficos.matriz_confusion(
        matriz(final, lambda c: c.esp_real, lambda c: c.esp_pred),
        ESPECIALIDADES,
        ESPECIALIDADES,
        f"Especialidad · {p.nombre} + política",
        RAIZ / "reports" / "matriz_especialidad.png",
    )
    malos = an.errores(final)
    explic = {r.propuesta.derivacion_id: r.propuesta.explicacion for r in p.resultados}
    reporte.escribir_csv(
        RAIZ / "reports" / "errores.csv",
        (
            "derivacion_id",
            "urgencia_real",
            "especialidad_real",
            "urgencia_propuesta",
            "especialidad_propuesta",
            "explicacion",
        ),
        [(c.id, c.urg_real, c.esp_real, c.urg_pred, c.esp_pred, explic.get(c.id, "")) for c in malos],
    )
    elegidos_txt = ", ".join(f"p≥{a:.2f}/conf<{b:.2f} ×{n}" for (a, b), n in elegidos.most_common(3))
    configurado = (
        f"umbral_p_urgente={pol.umbral_p_urgente:.2f}, umbral_confianza={pol.umbral_confianza:.2f} "
        f"(Regular: {pol.umbral_confianza_regular:.2f})"
    )
    return {
        "ABLACION": reporte.tabla_ablacion(an.ablacion(p.resultados, etiquetas, pol, costos)),
        "BARRIDO": (
            reporte.tabla_barrido(puntos, elegido.umbral_confianza)
            + f"\n\nPunto de menor costo con 0 urgentes perdidas (sobre las 40): P(Urgente) ≥ "
            f"{elegido.umbral_p_urgente:.2f} y confianza mínima {elegido.umbral_confianza:.2f} → "
            f"{reporte.frac(elegido.resumen.revisiones, elegido.resumen.n)} a revisión. "
            f"Configurado en `settings.yaml`: {configurado}.\n\n"
            "**Validación cruzada (leave-one-out)**, eligiendo el umbral sin mirar el caso evaluado: "
            f"{cv.urgentes_perdidas} urgentes perdidas, {reporte.frac(cv.revisiones, cv.n)} a revisión, "
            f"urgencia correcta en decididos {reporte.frac(cv.aciertos_urgencia_decididos, cv.decididos)}. "
            f"Umbrales más elegidos: {elegidos_txt}."
        ),
        "ERRORES": (
            reporte.tabla_errores_por_tipo(an.errores_por_tipo(final))
            + "\n\n"
            + reporte.tabla_errores(malos, explic)
        ),
    }


def evaluar(backends: list[str], solo_cache: bool) -> None:
    """Corre regla + backends pedidos, escribe reports/resultados.md y actualiza el README."""
    config = cargar_config()
    etiquetas = leer_etiquetas(RAIZ / "data" / "etiquetas.csv")
    adv_casos = leer_adversarial(RAIZ / "eval" / "adversarial.csv")
    corridas = [c for b in ["regla", *backends] if (c := _correr(config, b, solo_cache)) is not None]
    llm = [c for c in corridas if c.backend != "regla"]
    principal = next((c for b in PREFERENCIA_PRINCIPAL for c in llm if c.backend == b), corridas[0])
    calib = {c.nombre: an.calibracion(c.resultados, etiquetas) for c in llm}
    if calib:
        graficos.calibracion(calib, RAIZ / "reports" / "calibracion.png")
    adv = {
        c.nombre if c.backend != "regla" else "Regla + alarmas": evaluar_adversarial(adv_casos, c.adversarial)
        for c in corridas
    }
    grupos = an.grupos_por_frase_clinica(corridas[0].resultados)
    bloques = {
        "TLDR": _tabla_principal(corridas, etiquetas, config),
        **_bloque_principal(principal, etiquetas, config),
        "CALIBRACION": reporte.tabla_calibracion(calib) if calib else "_Sin backends LLM evaluados._",
        "ALARMAS": reporte.tabla_alarmas(an.recall_alarmas(corridas[0].resultados, etiquetas)),
        "CONSISTENCIA": (
            f"{len(grupos)} grupos de frase clínica encontrados sin usar etiquetas.\n\n"
            + reporte.tabla_consistencia(
                {c.nombre: an.consistencia(c.resultados, etiquetas, grupos) for c in corridas}
            )
        ),
        "ADVERSARIAL": (
            reporte.tabla_adversarial_resumen(adv)
            + f"\n\nDetalle · {principal.nombre} + política:\n\n"
            + reporte.tabla_adversarial(
                adv[principal.nombre if principal.backend != "regla" else "Regla + alarmas"]
            )
        ),
        "OPERACION": reporte.tabla_operacion(
            {c.nombre: an.operacion(c.resultados) for c in llm}, config.settings.precios_fuente
        ),
    }
    _escribir_reporte(bloques, principal.nombre)
    actualizados = reporte.actualizar_bloques(RAIZ / "README.md", bloques)
    log.info("Reporte en reports/resultados.md · README actualizado: %s", ", ".join(actualizados) or "nada")


def _escribir_reporte(bloques: dict[str, str], principal: str) -> None:
    titulos = {
        "TLDR": "Comparación de sistemas (40 etiquetadas)",
        "ABLACION": f"¿De dónde viene la seguridad? · {principal}",
        "BARRIDO": f"Barrido de umbral · {principal}",
        "CALIBRACION": "Calibración de la confianza de cada modelo",
        "ALARMAS": "Detector de alarmas vs columna `senal_de_alarma`",
        "CONSISTENCIA": "Consistencia en las 80 sin etiqueta",
        "ERRORES": f"Errores por tipo · {principal} + política",
        "ADVERSARIAL": "Set adversarial propio",
        "OPERACION": "Latencia y costo",
    }
    partes = ["# Resultados (generado por `make eval`, no editar a mano)\n"]
    partes += [f"## {titulos[k]}\n\n{v}\n" for k, v in bloques.items()]
    partes.append(
        "![Matriz de urgencia](matriz_urgencia.png)\n\n![Barrido](barrido_umbral.png)\n\n"
        "![Calibración](calibracion.png)\n\n![Matriz de especialidad](matriz_especialidad.png)\n"
    )
    ruta = RAIZ / "reports" / "resultados.md"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(partes), encoding="utf-8", newline="\n")


__all__ = ["evaluar"]
