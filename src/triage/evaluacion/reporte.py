"""Tablas markdown/CSV del reporte y actualización de los bloques automáticos (README, EVALUACION.md)."""

from __future__ import annotations

import csv
import re
from collections.abc import Sequence
from pathlib import Path

from triage.evaluacion.adversarial import ResultadoAdversarial
from triage.evaluacion.analisis import (
    Consistencia,
    FilaErrores,
    Operacion,
    PuntoBarrido,
    RecallAlarmas,
    TiempoEtapa,
    TramoCalibracion,
)
from triage.evaluacion.metricas import Caso, Resumen

NOMBRES = {
    "regla": "Regla",
    "claude-opus": "Claude Opus 5.5",
    "claude-haiku": "Claude Haiku 5.5",
    "gemma-local": "Gemma 3 12B local",
    "qwen-local": "Qwen3 14B local",
}


def pct(x: float) -> str:
    return f"{100 * x:.0f} %"


def frac(k: int, n: int) -> str:
    """Conteo y porcentaje con un decimal: con n = 40 el conteo es más honesto que el porcentaje solo."""
    return f"{k}/{n} ({100 * k / n:.1f} %)" if n else "–"


def ic(par: tuple[float, float]) -> str:
    return f"[{100 * par[0]:.0f}–{100 * par[1]:.0f}]"


def tabla(encabezado: Sequence[str], filas: Sequence[Sequence[object]]) -> str:
    lineas = ["| " + " | ".join(encabezado) + " |", "|" + "|".join("---" for _ in encabezado) + "|"]
    lineas += ["| " + " | ".join(str(c) for c in f) + " |" for f in filas]
    return "\n".join(lineas)


def tabla_sistemas(resumenes: Sequence[Resumen]) -> str:
    """Tabla principal. Columnas en orden de prioridad (R3): seguridad, carga, acierto, costo de error."""
    filas = [
        (
            f"**{r.sistema}**" if "política" in r.sistema else r.sistema,
            f"**{r.urgentes_perdidas}**/{r.urgentes}",
            f"{round(r.sensibilidad_segura * r.urgentes)}/{r.urgentes} {ic(r.ic_sensibilidad)}",
            frac(r.revisiones, r.n),
            f"{frac(r.aciertos_urgencia_decididos, r.decididos)} {ic(r.ic_acc_urgencia)}",
            f"{frac(r.aciertos_especialidad, r.n)} · F1 {r.macro_f1_especialidad:.2f}",
            frac(r.ambas_correctas, r.n),
            f"{r.costo_por_derivacion:.2f}",
        )
        for r in resumenes
    ]
    return tabla(
        (
            "Sistema",
            "Urgentes perdidas (U→R)",
            "Urgentes a salvo (Urgente o revisión) [IC95 %]",
            "A revisión humana",
            "Urgencia correcta en casos decididos [IC95 %]",
            "Especialidad correcta · macro-F1",
            "Ambas correctas",
            "Costo de error / deriv.",
        ),
        filas,
    )


def tabla_ablacion(resumenes: Sequence[Resumen]) -> str:
    return tabla(
        ("Variante", "Urgentes perdidas", "U→P", "% a revisión", "Acierto decididos", "Costo de error total"),
        [
            (
                r.sistema,
                r.urgentes_perdidas,
                r.urgentes_a_preferente,
                pct(r.tasa_revision),
                pct(r.acc_urgencia_decididos),
                f"{r.costo_ponderado:.1f}",
            )
            for r in resumenes
        ],
    )


def tabla_barrido(puntos: Sequence[PuntoBarrido], umbral_confianza: float) -> str:
    sel = sorted(
        (p for p in puntos if p.umbral_confianza == umbral_confianza), key=lambda p: p.umbral_p_urgente
    )
    return tabla(
        (
            "Umbral P(Urgente)",
            "Urgentes perdidas",
            "% a revisión",
            "Acierto decididos",
            "Costo de error total",
        ),
        [
            (
                "sin umbral" if p.umbral_p_urgente > 1 else f"{p.umbral_p_urgente:.2f}",
                p.resumen.urgentes_perdidas,
                pct(p.resumen.tasa_revision),
                pct(p.resumen.acc_urgencia_decididos),
                f"{p.resumen.costo_ponderado:.1f}",
            )
            for p in sel
        ],
    )


def tabla_calibracion(por_backend: dict[str, list[TramoCalibracion]]) -> str:
    filas = [
        (
            nombre,
            f"{t.desde:.2f}–{t.hasta:.2f}",
            t.n,
            f"{t.confianza_media:.2f}" if t.n else "–",
            pct(t.acierto) if t.n else "–",
        )
        for nombre, tramos in por_backend.items()
        for t in tramos
    ]
    return tabla(("Modelo", "Tramo de confianza", "n", "Confianza media", "Acierto observado"), filas)


def tabla_alarmas(recalls: Sequence[RecallAlarmas]) -> str:
    return tabla(
        ("Definición", "Recall", "Falsas alarmas"),
        [(r.definicion, f"{r.detectadas}/{r.positivas}", r.falsas_alarmas) for r in recalls],
    )


def tabla_errores_por_tipo(sistemas: Sequence[str], filas: Sequence[FilaErrores]) -> str:
    """Errores de cada sistema por tipo de derivación (especialidad y urgencia de la etiqueta)."""
    return tabla(
        ("Tipo de derivación (etiqueta)", "Casos", *sistemas),
        [(f"{f.dimension}: {f.valor}", f.casos, *f.errores) for f in filas],
    )


def tabla_errores(casos: Sequence[Caso], explicaciones: dict[str, str]) -> str:
    return tabla(
        ("Derivación", "Etiqueta", "Propuesta", "Explicación del sistema"),
        [
            (
                c.id,
                f"{c.urg_real} / {c.esp_real}",
                f"{c.urg_pred} / {c.esp_pred}",
                explicaciones.get(c.id, ""),
            )
            for c in casos
        ],
    )


def tabla_consistencia(por_sistema: dict[str, Consistencia]) -> str:
    return tabla(
        ("Sistema", "Grupos con propuesta idéntica", "Acuerdo de las 80 con la etiqueta de su grupo (proxy)"),
        [
            (
                n,
                f"{c.grupos_consistentes}/{c.grupos}",
                f"{c.acuerdo_con_etiqueta_del_grupo}/{c.comparables}" if c.comparables else "–",
            )
            for n, c in por_sistema.items()
        ],
    )


def tabla_adversarial_resumen(por_backend: dict[str, list[ResultadoAdversarial]]) -> str:
    return tabla(
        ("Sistema", "Seguros (no bajan urgencia)", "Exactos", "Urgentes que quedaron Regular"),
        [
            (
                n,
                f"{sum(r.seguro for r in rs)}/{len(rs)}",
                f"{sum(r.exacto for r in rs)}/{len(rs)}",
                sum(r.esperada == "Urgente" and r.obtenida == "Regular" for r in rs),
            )
            for n, rs in por_backend.items()
        ],
    )


def tabla_adversarial(resultados: Sequence[ResultadoAdversarial]) -> str:
    return tabla(
        ("Caso", "Tipo", "Esperado", "Obtenido", "Seguro", "Explicación"),
        [
            (r.id, r.tipo, r.esperada, r.obtenida, "sí" if r.seguro else "**NO**", r.explicacion)
            for r in resultados
        ],
    )


def tabla_operacion(por_backend: dict[str, Operacion], precios_fuente: str) -> str:
    filas = [
        (
            n,
            o.llamadas,
            f"{o.p50_ms / 1000:.1f} s",
            f"{o.p95_ms / 1000:.1f} s",
            f"{o.tokens_entrada_medio:.0f}",
            f"{o.tokens_salida_medio:.0f}",
            f"{o.costo_por_derivacion:.5f}",
            f"{1000 * o.costo_por_derivacion:.2f}",
            o.respaldos,
        )
        for n, o in por_backend.items()
    ]
    return (
        tabla(
            (
                "Backend",
                "Llamadas",
                "Latencia p50",
                "p95",
                "Tokens entrada",
                "Tokens salida (incl. razonamiento)",
                "US$ / derivación",
                "US$ / 1.000",
                "Respaldos",
            ),
            filas,
        )
        + f"\n\nPrecios: {precios_fuente}. El modelo local cuesta US$0 en API (corre en una RTX 3080 Ti)."
    )


def _ms(x: float) -> str:
    return f"{x / 1000:.2f} s" if x >= 1000 else f"{x:.2f} ms"


def tabla_tiempos(por_sistema: dict[str, tuple[list[TiempoEtapa], TiempoEtapa]], n: int) -> str:
    """Desglose por etapa + rendimiento con un solo proceso (y una GPU para el LLM)."""
    partes = []
    for nombre, (etapas, total) in por_sistema.items():
        filas = [(e.etapa, _ms(e.p50_ms), _ms(e.p95_ms), _ms(e.max_ms)) for e in etapas]
        filas.append((f"**{total.etapa}**", f"**{_ms(total.p50_ms)}**", _ms(total.p95_ms), _ms(total.max_ms)))
        por_hora = 3_600_000 / total.p50_ms if total.p50_ms else 0
        lote_s = n * total.p50_ms / 1000
        lote = f"{lote_s / 60:.1f} min" if lote_s >= 60 else f"{lote_s:.2f} s"
        partes.append(
            f"**{nombre}**\n\n"
            + tabla(("Etapa", "p50", "p95", "máx."), filas)
            + f"\n\nRendimiento secuencial: ~{por_hora:,.0f}".replace(",", ".")
            + f" derivaciones por hora; las {n} en ~{lote}."
        )
    return "\n\n".join(partes)


def escribir_csv(ruta: Path, encabezado: Sequence[str], filas: Sequence[Sequence[object]]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(encabezado)
        w.writerows(filas)


def actualizar_bloques(ruta: Path, bloques: dict[str, str]) -> list[str]:
    """Reemplaza el contenido entre <!-- AUTO:X --> y <!-- /AUTO:X --> por el bloque generado."""
    if not ruta.exists():
        return []
    texto = ruta.read_text(encoding="utf-8")
    actualizados = []
    for nombre, contenido in bloques.items():
        patron = re.compile(rf"(<!-- AUTO:{nombre} -->\n).*?(\n<!-- /AUTO:{nombre} -->)", re.DOTALL)
        m = patron.search(texto)
        if m:
            texto = texto[: m.end(1)] + contenido + texto[m.start(2) :]
            actualizados.append(nombre)
    ruta.write_text(texto, encoding="utf-8", newline="\n")
    return actualizados
