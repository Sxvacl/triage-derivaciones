"""CLI: python -m triage run|eval."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

from triage.auditoria import Auditoria
from triage.config import RAIZ, cargar_config
from triage.datos import escribir_detalle, escribir_salida, leer_derivaciones
from triage.errores import TriageError
from triage.evaluacion.ejecutar import evaluar
from triage.pipeline import BACKENDS, construir, crear_clasificador, procesar_lote

log = logging.getLogger("triage")


def _cmd_run(args: argparse.Namespace) -> int:
    config = cargar_config()
    # Solo se audita cuando hay un modelo que recibe texto; la regla no envía nada a ningún lado.
    auditoria = Auditoria(None if args.backend in ("regla", "caido") else Path(args.audit))
    auditoria.reiniciar()
    clasificador = crear_clasificador(config, args.backend, auditoria=auditoria, solo_cache=args.solo_cache)
    resultados = procesar_lote(leer_derivaciones(Path(args.input)), construir(config, clasificador))
    propuestas = [r.propuesta for r in resultados]
    salida = Path(args.out)
    escribir_salida(salida, propuestas)
    escribir_detalle(
        Path(args.detalle) if args.detalle else salida.with_name(f"{salida.stem}_detallada.csv"), propuestas
    )
    costo = sum(p.costo_usd for p in propuestas if not p.desde_cache)
    log.info("Salida escrita en %s · costo pagado en esta corrida: US$%.4f", salida, costo)
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    evaluar(backends=args.backends, solo_cache=args.solo_cache)
    return 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="triage", description="Clasificar y priorizar derivaciones")
    sub = p.add_subparsers(dest="comando", required=True)
    run = sub.add_parser("run", help="Procesa un CSV de derivaciones y escribe salida.csv")
    run.add_argument("--input", default=str(RAIZ / "data" / "derivaciones.csv"))
    run.add_argument("--out", default=str(RAIZ / "out" / "salida.csv"))
    run.add_argument("--detalle", default=None, help="CSV con trazabilidad (por defecto <out>_detallada.csv)")
    run.add_argument("--backend", choices=BACKENDS, default="gemma-local")
    run.add_argument("--audit", default=str(RAIZ / "audit" / "enviado_a_modelo.jsonl"))
    run.add_argument("--solo-cache", action="store_true", help="No llamar servicios; usar solo la caché")
    run.set_defaults(func=_cmd_run)
    ev = sub.add_parser("eval", help="Evalúa contra las 40 etiquetadas y regenera reports/ y el README")
    ev.add_argument("--backends", nargs="+", default=["gemma-local", "qwen-local"])
    ev.add_argument("--solo-cache", action="store_true")
    ev.set_defaults(func=_cmd_eval)
    return p


def main(argv: list[str] | None = None) -> int:
    load_dotenv(RAIZ / ".env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    args = _parser().parse_args(argv)
    try:
        code: int = args.func(args)
    except TriageError as e:
        log.error("%s", e)
        return 2
    return code


if __name__ == "__main__":
    sys.exit(main())
