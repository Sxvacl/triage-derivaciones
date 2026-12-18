"""Lectura de insumos y escritura de la salida en el formato exacto de formato_salida.md."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Final, cast

from triage.modelos import Derivacion, Especialidad, Etiqueta, Propuesta, Urgencia

COLUMNAS_SALIDA: Final = ("derivacion_id", "especialidad", "urgencia", "explicacion", "confianza")
COLUMNAS_DETALLE: Final = (
    *COLUMNAS_SALIDA,
    "urgencia_sugerida",
    "motivos_revision",
    "respaldo",
    "error_respaldo",
    "backend",
    "modelo",
    "urgencia_modelo",
    "especialidad_modelo",
    "p_urgente_modelo",
    "senales_alarma",
    "pii_enmascarados",
    "latencia_ms",
    "tokens_entrada",
    "tokens_salida",
    "costo_usd",
    "desde_cache",
)


def leer_derivaciones(ruta: Path) -> list[Derivacion]:
    with ruta.open(encoding="utf-8", newline="") as f:
        return [
            Derivacion(id=r["derivacion_id"], texto=r["texto"], edad_rango=r.get("edad_rango", ""))
            for r in csv.DictReader(f)
        ]


def leer_etiquetas(ruta: Path) -> dict[str, Etiqueta]:
    with ruta.open(encoding="utf-8", newline="") as f:
        return {
            r["derivacion_id"]: Etiqueta(
                id=r["derivacion_id"],
                especialidad=cast(Especialidad, r["especialidad"]),
                urgencia=cast(Urgencia, r["urgencia"]),
                senal_de_alarma=r["senal_de_alarma"].strip().lower() == "si",
            )
            for r in csv.DictReader(f)
        }


def _fila_salida(p: Propuesta) -> dict[str, str]:
    return {
        "derivacion_id": p.derivacion_id,
        "especialidad": p.especialidad,
        "urgencia": p.urgencia,
        "explicacion": p.explicacion,
        "confianza": f"{p.confianza:.2f}",
    }


def _fila_detalle(p: Propuesta) -> dict[str, str]:
    return {
        **_fila_salida(p),
        "urgencia_sugerida": p.urgencia_sugerida,
        "motivos_revision": " | ".join(p.motivos),
        "respaldo": "si" if p.respaldo else "no",
        "error_respaldo": p.error_respaldo,
        "backend": p.backend,
        "modelo": p.modelo,
        "urgencia_modelo": p.urgencia_modelo or "",
        "especialidad_modelo": p.especialidad_modelo or "",
        "p_urgente_modelo": "" if p.p_urgente_modelo is None else f"{p.p_urgente_modelo:.2f}",
        "senales_alarma": " | ".join(p.senales),
        "pii_enmascarados": str(p.pii_enmascarados),
        "latencia_ms": f"{p.latencia_ms:.0f}",
        "tokens_entrada": str(p.tokens_entrada),
        "tokens_salida": str(p.tokens_salida),
        "costo_usd": f"{p.costo_usd:.6f}",
        "desde_cache": "si" if p.desde_cache else "no",
    }


def _escribir(ruta: Path, columnas: tuple[str, ...], filas: list[dict[str, str]]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columnas, lineterminator="\r\n")
        w.writeheader()
        w.writerows(filas)


def escribir_salida(ruta: Path, propuestas: list[Propuesta]) -> None:
    """CSV de 5 columnas exactas, UTF-8 sin BOM, CRLF (lo que lee la evaluación automática)."""
    _escribir(ruta, COLUMNAS_SALIDA, [_fila_salida(p) for p in propuestas])


def escribir_detalle(ruta: Path, propuestas: list[Propuesta]) -> None:
    _escribir(ruta, COLUMNAS_DETALLE, [_fila_detalle(p) for p in propuestas])


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))
