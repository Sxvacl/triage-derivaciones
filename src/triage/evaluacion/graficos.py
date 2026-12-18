"""Gráficos estáticos (PNG, tema claro) para reports/ y el README.

Paleta de referencia validada (orden fijo de series, nunca ciclado); texto en tintas neutras.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Final

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

from triage.evaluacion.analisis import PuntoBarrido, TramoCalibracion

SERIES: Final = ("#257de0", "#f47230", "#00b894")  # azul, naranja, aqua (slots 1-3)
TINTA: Final = "#191919"
TINTA_2: Final = "#666666"
GRILLA: Final = "#e7e7e7"
EJE: Final = "#c2c2c2"
SECUENCIAL: Final = ("#f5f9fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e")

plt.rcParams.update(
    {
        "font.family": ["Segoe UI", "DejaVu Sans", "sans-serif"],
        "font.size": 10,
        "text.color": TINTA,
        "axes.labelcolor": TINTA_2,
        "axes.edgecolor": EJE,
        "xtick.color": TINTA_2,
        "ytick.color": TINTA_2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 110,
        "savefig.bbox": "tight",
        "savefig.facecolor": "white",
    }
)


def _guardar(fig: Figure, ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta)
    plt.close(fig)


def matriz_confusion(
    conteos: dict[tuple[str, str], int],
    filas: Sequence[str],
    columnas: Sequence[str],
    titulo: str,
    ruta: Path,
) -> None:
    """Heatmap secuencial (un solo tono) con el conteo escrito en cada celda."""
    datos = [[conteos.get((f, c), 0) for c in columnas] for f in filas]
    maximo = max(max(fila) for fila in datos) or 1
    fig, ax = plt.subplots(figsize=(1.35 * len(columnas) + 1.6, 0.6 * len(filas) + 1.4))
    cmap = LinearSegmentedColormap.from_list("azul", SECUENCIAL)
    ax.imshow(datos, cmap=cmap, vmin=0, vmax=maximo, aspect="auto")
    for i, fila in enumerate(datos):
        for j, v in enumerate(fila):
            color = "#ffffff" if v / maximo > 0.55 else TINTA
            ax.text(j, i, str(v), ha="center", va="center", color=color, fontsize=11)
    ax.set_xticks(range(len(columnas)), columnas)
    ax.set_yticks(range(len(filas)), filas)
    ax.set_xlabel("Propuesta del sistema")
    ax.set_ylabel("Etiqueta")
    ax.set_title(titulo, loc="left", fontsize=11, color=TINTA)
    ax.tick_params(length=0)
    for lado in ax.spines.values():
        lado.set_visible(False)
    _guardar(fig, ruta)


def barrido(
    puntos: Sequence[PuntoBarrido], umbral_confianza: float, elegido: float, titulo: str, ruta: Path
) -> None:
    """% a revisión y acierto (casos decididos) vs. umbral de P(Urgente), con la confianza fija."""
    sel = sorted(
        (p for p in puntos if p.umbral_confianza == umbral_confianza and p.umbral_p_urgente <= 1),
        key=lambda p: p.umbral_p_urgente,
    )
    xs = [p.umbral_p_urgente for p in sel]
    revision = [100 * p.resumen.tasa_revision for p in sel]
    acierto = [100 * p.resumen.acc_urgencia_decididos for p in sel]
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    ax.grid(axis="y", color=GRILLA, linewidth=0.8)
    ax.set_axisbelow(True)
    for ys, color, nombre in (
        (revision, SERIES[0], "% a revisión humana"),
        (acierto, SERIES[1], "Acierto de urgencia (decididos)"),
    ):
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=5, label=nombre)
        ax.annotate(
            nombre,
            (xs[-1], ys[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=TINTA_2,
        )
    ax.axvline(elegido, color=EJE, linestyle="--", linewidth=1)
    ax.annotate(
        f"elegido: {elegido:.2f}",
        (elegido, 55),
        xytext=(5, 0),
        textcoords="offset points",
        fontsize=9,
        color=TINTA_2,
        va="center",
    )
    ax.set_ylim(0, 105)
    ax.set_xlabel("Umbral de P(Urgente) para enviar a revisión")
    ax.set_ylabel("%")
    ax.set_title(titulo, loc="left", fontsize=11, color=TINTA)
    ax.legend(frameon=False, loc="center right", fontsize=9)
    _guardar(fig, ruta)


def calibracion(por_backend: dict[str, list[TramoCalibracion]], ruta: Path) -> None:
    """Diagrama de confiabilidad: acierto observado vs confianza declarada (diagonal = calibrado)."""
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    ax.grid(color=GRILLA, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.plot([0.4, 1], [0.4, 1], color=EJE, linestyle="--", linewidth=1, label="Calibración perfecta")
    for (nombre, tramos), color in zip(por_backend.items(), SERIES, strict=False):
        con_datos = [t for t in tramos if t.n > 0]
        xs = [t.confianza_media for t in con_datos]
        ys = [t.acierto for t in con_datos]
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=7, label=nombre)
        for t in con_datos:
            ax.annotate(
                f"n={t.n}",
                (t.confianza_media, t.acierto),
                xytext=(8, 6),
                textcoords="offset points",
                fontsize=8,
                color=TINTA_2,
            )
    ax.set_xlim(0.4, 1.02)
    ax.set_ylim(0.0, 1.05)
    ax.set_xlabel("Confianza declarada por el modelo (media del tramo)")
    ax.set_ylabel("Acierto de urgencia observado")
    ax.set_title("¿La confianza del modelo es confiable?", loc="left", fontsize=11, color=TINTA)
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    _guardar(fig, ruta)
