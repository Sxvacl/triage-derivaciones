"""CA2: ningún dato personal de las 10 derivaciones aparece en la salida ni en lo enviado al modelo.

El fixture se escribió A MANO leyendo data/derivaciones.csv (no reutiliza las regex del enmascarador),
y además se hace un barrido amplio e independiente de patrones sospechosos.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.conftest import ClienteClaudeFalso
from triage.auditoria import Auditoria
from triage.cache import CacheDisco
from triage.classifiers.base import prompt_sistema
from triage.classifiers.claude import ClaudeClassifier
from triage.config import Config
from triage.datos import escribir_detalle, escribir_salida, leer_csv
from triage.errores import PIIError
from triage.modelos import Derivacion
from triage.pii import enmascarar, verificar_sin_pii
from triage.pipeline import construir, procesar_lote

DATOS_PERSONALES = {
    "DER-014": ["Catalina", "Muñoz Ortiz", "+56 9 5550 1506", "5550 1506"],
    "DER-015": ["11.056.776-7", "11056776"],
    "DER-018": ["17.280.963-7", "17280963"],
    "DER-036": ["isidora.93@correo-ficticio.cl", "isidora"],
    "DER-042": ["Valentina", "Soto Rivas", "+56 9 5550 2478", "5550 2478"],
    "DER-096": ["tomas.92@correo-ficticio.cl", "tomas.92"],
    "DER-100": ["+56 9 5550 3612", "5550 3612"],
    "DER-103": ["+56 9 5550 1847", "5550 1847"],
    "DER-114": ["+56 9 5550 3295", "5550 3295"],
    "DER-119": ["benjamin.65@correo-ficticio.cl", "benjamin"],
}
TODOS = [v for vs in DATOS_PERSONALES.values() for v in vs]


def barrido_sospechoso(texto: str) -> list[str]:
    """Barrido amplio: cualquier '@', ≥7 dígitos con separadores, o forma de RUT."""
    hallazgos = re.findall(r"\S*@\S*", texto)
    for m in re.finditer(r"\d[\d\s.\-()+]*\d", texto):
        if len(re.sub(r"\D", "", m.group())) >= 7:
            hallazgos.append(m.group())
    hallazgos += re.findall(r"\d{1,2}\.?\d{3}\.?\d{3}\s*-\s*[\dkK]", texto)
    return hallazgos


def _sin_datos(texto: str) -> None:
    presentes = [v for v in TODOS if v.lower() in texto.lower()]
    assert not presentes, f"Datos personales filtrados: {presentes}"
    assert not barrido_sospechoso(texto), barrido_sospechoso(texto)


def test_las_10_derivaciones_con_pii_son_las_esperadas(derivaciones: list[Derivacion]) -> None:
    con_pii = {d.id for d in derivaciones if enmascarar(d.texto).total > 0}
    assert con_pii == set(DATOS_PERSONALES)


@pytest.mark.parametrize("der_id", sorted(DATOS_PERSONALES))
def test_enmascarado_elimina_cada_dato(derivaciones: list[Derivacion], der_id: str) -> None:
    original = next(d.texto for d in derivaciones if d.id == der_id)
    assert any(v in original for v in DATOS_PERSONALES[der_id])  # el fixture es correcto
    _sin_datos(enmascarar(original).texto)


def test_ca2_salida_y_auditoria_sin_pii(
    config: Config, derivaciones: list[Derivacion], tmp_path: Path
) -> None:
    cliente = ClienteClaudeFalso()
    auditoria = Auditoria(tmp_path / "audit.jsonl")
    clasificador = ClaudeClassifier(
        nombre="claude-opus",
        cfg=config.settings.claude["claude-opus"],
        prompt_sistema=prompt_sistema(config),
        version_prompt="test",
        cache=CacheDisco(tmp_path / "cache"),
        auditoria=auditoria,
        cliente=cliente,
    )
    propuestas = [r.propuesta for r in procesar_lote(derivaciones, construir(config, clasificador))]
    escribir_salida(tmp_path / "salida.csv", propuestas)
    escribir_detalle(tmp_path / "detalle.csv", propuestas)
    _sin_datos((tmp_path / "salida.csv").read_text(encoding="utf-8"))
    # En el detalle hay columnas numéricas (costos con 6 decimales): se barren solo las de texto.
    for fila in leer_csv(tmp_path / "detalle.csv"):
        _sin_datos(
            " ".join(fila[c] for c in ("explicacion", "motivos_revision", "error_respaldo", "senales_alarma"))
        )
    assert not [v for v in TODOS if v in (tmp_path / "detalle.csv").read_text(encoding="utf-8")]
    auditado = [
        json.loads(linea) for linea in (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(auditado) == len(derivaciones)
    _sin_datos("\n".join(a["texto_enviado"] for a in auditado))  # el resto son fechas y metadatos
    enviado = "\n".join(str(s["messages"]) for s in cliente.solicitudes)
    _sin_datos(enviado)
    assert len(cliente.solicitudes) == len(derivaciones)
    for marcador in ("[TELEFONO]", "[RUT]", "[CORREO]", "[NOMBRE]"):
        assert marcador in enviado


@pytest.mark.parametrize(
    ("texto", "marcador"),
    [
        ("RUT 12345678-9 registrado", "[RUT]"),
        ("rut: 9.876.543-K", "[RUT]"),
        ("identificación 15.432.109-2.", "[RUT]"),
        ("llamar al +56912345678", "[TELEFONO]"),
        ("fono (2) 2345 6789", "[TELEFONO]"),
        ("cel 9 8765 4321", "[TELEFONO]"),
        ("correo ana.lopez+aps@salud-ficticia.cl", "[CORREO]"),
        ("La Sra. Ana María López consultó", "[NOMBRE]"),
        ("Se conversó con Pedro Pablo Rojas en consulta", "[NOMBRE]"),
    ],
)
def test_variantes_de_formato(texto: str, marcador: str) -> None:
    enm = enmascarar(texto)
    assert marcador in enm.texto
    assert not barrido_sospechoso(enm.texto)


@pytest.mark.parametrize(
    "texto",
    [
        "Hipertensión con cifras de 170/100 en los últimos controles.",
        "Baja de peso de 4 kg en dos meses, a los 50 años.",
        "Dolor torácico opresivo desde hace 2 horas.",
        "Derivación desde atención primaria. Control de Salud mental.",
    ],
)
def test_no_enmascara_datos_clinicos(texto: str) -> None:
    assert enmascarar(texto).texto == texto


def test_guarda_impide_enviar_texto_sin_enmascarar() -> None:
    with pytest.raises(PIIError):
        verificar_sin_pii("Contacto del paciente: +56 9 5550 3612.")
    verificar_sin_pii("Contacto del paciente: [TELEFONO].")


def test_comando_clasificar_no_muestra_datos_personales(capsys: pytest.CaptureFixture[str]) -> None:
    """El comando de demo en vivo es otra salida: tampoco puede mostrar datos personales."""
    from triage.__main__ import main

    texto = "Paciente Catalina Muñoz Ortiz, fono +56 9 5550 1506. Dolor torácico opresivo con sudoración."
    assert main(["clasificar", "--backend", "regla", texto]) == 0
    salida = capsys.readouterr().out
    _sin_datos(salida)
    assert "[NOMBRE]" in salida
    assert "[TELEFONO]" in salida
    assert "Urgente" in salida
