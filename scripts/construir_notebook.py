"""Genera notebooks/demo.ipynb (solo presentación: toda la lógica se importa desde src/triage)."""

from __future__ import annotations

from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

RAIZ = Path(__file__).resolve().parents[1]

CELDAS: list[tuple[str, str]] = [
    (
        "md",
        """# Triage de derivaciones con IA — demo

Una red de salud recibe derivaciones en texto libre. El componente propone **especialidad** y **urgencia** con una
explicación breve y una confianza, y **nunca deja como Regular algo que podría ser Urgente**: ante la duda va a
**Revisión humana**. Este notebook solo presenta; la lógica vive en `src/triage` y las respuestas de los modelos se
leen de `cache/` (no se llama a ninguna API).""",
    ),
    (
        "code",
        """import logging

from IPython.display import Image, Markdown, display

from triage.config import RAIZ, cargar_config

logging.getLogger("triage").setLevel(logging.ERROR)  # el CLI sí muestra los avisos de respaldo
from triage.datos import leer_csv, leer_derivaciones, leer_etiquetas

config = cargar_config()
derivaciones = {d.id: d for d in leer_derivaciones(RAIZ / "data" / "derivaciones.csv")}
etiquetas = leer_etiquetas(RAIZ / "data" / "etiquetas.csv")
print(f"{len(derivaciones)} derivaciones · {len(etiquetas)} etiquetadas")""",
    ),
    (
        "md",
        """## 1. Privacidad primero

El enmascarado es la primera etapa y es determinístico. Ojo: los RUT del dataset tienen **dígito verificador
inválido a propósito**, así que se oculta todo lo que tenga forma de RUT, y también hay **nombres**. Nunca se
muestra el texto original.""",
    ),
    (
        "code",
        """from triage.pii import enmascarar

for der_id in ("DER-014", "DER-015", "DER-036"):
    m = enmascarar(derivaciones[der_id].texto)
    ultima = m.texto.rstrip(".").split(". ")[-1]
    print(f"{der_id} {m.conteos} → «{ultima}»")""",
    ),
    (
        "md",
        """## 2. La regla simple (baseline) y sus límites

Palabras literales de la guía, sin negaciones. Es el comparador de R5 y el respaldo de R6.""",
    ),
    (
        "code",
        """from triage.regla_simple import ReglaSimple

regla = ReglaSimple(config.regla)
for der_id, e in etiquetas.items():
    r = regla.clasificar(enmascarar(derivaciones[der_id].texto).texto)
    if e.urgencia == "Urgente" and r.urgencia == "Regular":
        print(f"{der_id}: etiqueta Urgente, la regla dice {r.urgencia}")""",
    ),
    (
        "md",
        """## 3. Detector de alarmas: la guía, con negaciones

Las señales de la guía se buscan con sinónimos y respetando negaciones («sin dolor de pecho» no cuenta).""",
    ),
    (
        "code",
        """from triage.alarmas import DetectorAlarmas

detector = DetectorAlarmas(config.alarmas)
ejemplos = [
    "Deposiciones negras y mareos desde hace dos días.",
    "Sin dolor de pecho ni falta de aire; control de rutina.",
    "Reflujo ocasional que mejora con la dieta, sin vómitos ni baja de peso.",
    "Dolor lumbar con pérdida de fuerza y dificultad para controlar la orina.",
]
for texto in ejemplos:
    a = detector.detectar(texto)
    print(f"{a.nivel_max or '—':10} {[s.id for s in a.senales]}  ← {texto}")""",
    ),
    (
        "md",
        """## 4. LLM + política de seguridad

El sistema principal (Gemma 3 12B local, elegido frente a Qwen3 14B) se arma desde la caché. DER-027 muestra la
política en acción: el modelo la propone Preferente, el detector de alarmas ve «deposiciones negras» y la manda a
revisión humana.""",
    ),
    (
        "code",
        """from triage.auditoria import Auditoria
from triage.evaluacion.ejecutar import PREFERENCIA_PRINCIPAL
from triage.pipeline import construir, crear_clasificador, procesar_lote

principal = next(b for b in PREFERENCIA_PRINCIPAL if any((RAIZ / "cache" / b).glob("*.json")))
clasificador = crear_clasificador(config, principal, auditoria=Auditoria(None), solo_cache=True)
componentes = construir(config, clasificador)
resultados = {r.propuesta.derivacion_id: r for r in procesar_lote(list(derivaciones.values()), componentes)}
print("Sistema principal:", principal)
for der_id in ("DER-027", "DER-050", "DER-058", "DER-109"):
    r = resultados[der_id]
    p, c = r.propuesta, r.clasificacion
    print(f"{der_id} modelo: {c.urgencia}/{c.especialidad} → componente: {p.urgencia}/{p.especialidad}\\n   {p.explicacion}")""",
    ),
    (
        "md",
        """## 5. Si el servicio de IA no responde (CA4)

Se simula una caída solo para algunas derivaciones: esas filas usan la regla simple + alarmas, quedan marcadas como
respaldo y la urgencia igual no baja.""",
    ),
    (
        "code",
        """from triage.classifiers.simulado import CaidaParcial

caidas = {"DER-027", "DER-050"}
con_caida = construir(config, CaidaParcial(clasificador, caidas))
for r in procesar_lote([derivaciones[i] for i in sorted(caidas)], con_caida):
    print(f"{r.propuesta.derivacion_id} → {r.propuesta.urgencia}\\n   {r.propuesta.explicacion}")""",
    ),
    (
        "md",
        """## 6. Resultados sobre las 40 etiquetadas

Tabla generada por `make eval` (sistema completo vs regla simple vs modelos solos).""",
    ),
    (
        "code",
        """tabla = leer_csv(RAIZ / "reports" / "tabla_sistemas.csv")
filas = ["| Sistema | Urgentes perdidas | % revisión | Acierto urgencia (decididos) | Macro-F1 esp. |", "|---|---|---|---|---|"]
filas += [
    f"| {f['sistema']} | {f['urgentes_perdidas']}/{f['urgentes']} | {float(f['tasa_revision']):.0%} "
    f"| {float(f['acierto_urgencia_decididos']):.0%} | {float(f['macro_f1_especialidad']):.2f} |"
    for f in tabla
]
display(Markdown("\\n".join(filas)))""",
    ),
    (
        "code",
        """display(Image(filename=str(RAIZ / "reports" / "matriz_urgencia.png")))
display(Image(filename=str(RAIZ / "reports" / "barrido_umbral.png")))""",
    ),
    (
        "md",
        """## 7. Errores

Casos decididos con urgencia o especialidad distinta a la etiqueta (las revisiones humanas no cuentan como error).
El análisis de tres de ellos está en el README §7.""",
    ),
    (
        "code",
        """errores = leer_csv(RAIZ / "reports" / "errores.csv")
print(f"{len(errores)} errores en las 40 etiquetadas")
for e in errores[:6]:
    print(f"{e['derivacion_id']}: etiqueta {e['urgencia_real']}/{e['especialidad_real']} → "
          f"{e['urgencia_propuesta']}/{e['especialidad_propuesta']}")""",
    ),
    (
        "md",
        """## 8. Conclusiones

- La **seguridad no depende del modelo**: el detector de alarmas y una política que nunca baja la urgencia garantizan
  0 urgentes perdidas incluso con el peor clasificador o con el servicio caído (ver `tests/test_seguridad.py`).
- El **LLM aporta** lo que las reglas no ven (paráfrasis, errores de tipeo, abreviaturas). Corre local en una GPU de
  consumo: costo US$0 y ningún texto sale del equipo. Gemma 3 12B se eligió con evidencia frente a Qwen3 14B.
- La **especialidad** mejoró sin entrenar: un prompt v2 validado en 30 derivaciones nuevas (24/30 → 30/30). Lo que
  parecía una mejora mayor (combinar LLM y regla) resultó sobreajuste y se descartó (README §6).
- El error que se analiza en detalle es DER-046 (soplo nuevo Preferente → Regular), un efecto secundario del propio
  prompt v2; el README §7 explica la causa y el cambio propuesto.
- Con 40 casos etiquetados, los intervalos son anchos: el siguiente paso es acumular decisiones reales de la gestora
  para recalibrar umbrales.""",
    ),
]


def main() -> None:
    nb = new_notebook()
    nb.cells = [new_markdown_cell(src) if tipo == "md" else new_code_cell(src) for tipo, src in CELDAS]
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    destino = RAIZ / "notebooks" / "demo.ipynb"
    destino.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, destino)


if __name__ == "__main__":
    main()
