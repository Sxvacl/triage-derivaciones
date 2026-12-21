"""Ejecuta un notebook de arriba a abajo y guarda las salidas (equivale a `nbconvert --execute --inplace`).

Se usa nbclient directamente porque nbconvert arrastra una DLL que Windows Smart App Control bloquea.
"""

from __future__ import annotations

import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient


def main(ruta: Path) -> None:
    nb = nbformat.read(ruta, as_version=4)
    NotebookClient(
        nb, timeout=900, kernel_name="python3", resources={"metadata": {"path": str(ruta.parent)}}
    ).execute()
    nbformat.write(nb, ruta)


if __name__ == "__main__":
    for ruta in sys.argv[1:]:
        main(Path(ruta))
