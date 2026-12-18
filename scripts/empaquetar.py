"""Crea salidas/triage-derivaciones.zip con lo versionado en HEAD (sin .venv, .git, .env ni cachés locales)."""

from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ.parent / "triage-derivaciones.zip"
LIMITE_MB = 50


def main() -> None:
    subprocess.run(
        ["git", "archive", "--format=zip", "--prefix=triage-derivaciones/", "-o", str(DESTINO), "HEAD"],
        cwd=RAIZ,
        check=True,
    )
    with zipfile.ZipFile(DESTINO) as z:
        nombres = z.namelist()
    prohibidos = [n for n in nombres if any(p in n for p in (".venv/", ".git/", "/.env", "__pycache__"))]
    if prohibidos:
        raise SystemExit(f"El ZIP contiene archivos que no deben ir: {prohibidos[:5]}")
    mb = DESTINO.stat().st_size / 1e6
    if mb > LIMITE_MB:
        raise SystemExit(f"El ZIP pesa {mb:.1f} MB (> {LIMITE_MB} MB)")
    print(f"{DESTINO.name}: {len(nombres)} archivos, {mb:.2f} MB")  # noqa: T201 (script de consola)


if __name__ == "__main__":
    main()
