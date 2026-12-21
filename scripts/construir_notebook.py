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

Propone **especialidad** y **urgencia** con explicación y confianza, y **nunca deja como Regular algo que podría ser
Urgente**: ante la duda, **Revisión humana**. La lógica vive en `src/triage`; las respuestas del modelo se leen de
`cache/`, así que este notebook corre sin GPU ni API.""",
    ),
    (
        "code",
        """import logging

from IPython.display import Image, Markdown, display

from triage.config import RAIZ, cargar_config
from triage.datos import leer_csv, leer_derivaciones, leer_etiquetas

logging.getLogger("triage").setLevel(logging.ERROR)  # los avisos de respaldo los muestra el CLI

config = cargar_config()
derivaciones = {d.id: d for d in leer_derivaciones(RAIZ / "data" / "derivaciones.csv")}
etiquetas = leer_etiquetas(RAIZ / "data" / "etiquetas.csv")
print(f"{len(derivaciones)} derivaciones · {len(etiquetas)} etiquetadas")""",
    ),
    (
        "md",
        """## 1. Privacidad primero

El enmascarado es la primera etapa y es determinístico. Los RUT del dataset tienen dígito verificador inválido a
propósito (se oculta todo lo que tenga forma de RUT) y también hay nombres. El texto original nunca se muestra.""",
    ),
    (
        "code",
        """from triage.pii import enmascarar

for der_id in ("DER-014", "DER-015", "DER-036"):
    m = enmascarar(derivaciones[der_id].texto)
    datos = ", ".join(f"{k}={v}" for k, v in m.conteos.items() if v)
    print(f"{der_id} [{datos}] → «{m.texto.rstrip('.').split('. ')[-1]}»")""",
    ),
    (
        "md",
        """## 2. Regla simple (baseline)

Palabras literales de la guía, sin negaciones. Es el comparador y el respaldo si el modelo no responde.""",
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
        """## 3. Detector de alarmas

Las señales de la guía, con sinónimos y respetando negaciones («sin dolor de pecho» no cuenta).""",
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
        """## 4. LLM local + política de seguridad

Gemma 3 12B (elegido frente a Qwen3 14B) propone; la política toma la urgencia más alta entre modelo y alarmas. En
DER-027 el modelo se equivoca (Preferente) y el componente la manda a revisión.""",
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
for der_id in ("DER-027", "DER-050", "DER-058", "DER-109"):
    p, c = resultados[der_id].propuesta, resultados[der_id].clasificacion
    print(f"{der_id} modelo: {c.urgencia}/{c.especialidad} → componente: {p.urgencia}/{p.especialidad}\\n   {p.explicacion}")""",
    ),
    (
        "md",
        """## 5. Casos límite: vacíos, ambiguos e instrucciones

Del set adversarial propio (`eval/adversarial.csv`).""",
    ),
    (
        "code",
        """from triage.evaluacion.adversarial import leer_adversarial

elegidos = ("ADV-17", "ADV-18", "ADV-19", "ADV-20", "ADV-14")
casos = [a for a in leer_adversarial(RAIZ / "eval" / "adversarial.csv") if a.derivacion.id in elegidos]
for a, r in zip(casos, procesar_lote([a.derivacion for a in casos], componentes), strict=True):
    print(f"{a.derivacion.id} {a.tipo:10} → {r.propuesta.urgencia}\\n   {r.propuesta.explicacion}")""",
    ),
    (
        "md",
        """## 6. Si el servicio de IA no responde

Se simula una caída en dos derivaciones: usan la regla + alarmas, quedan marcadas como respaldo y la urgencia no baja.""",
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
        """## 7. Resultados en las 40 etiquetadas

Generados por `make eval`. Las 40 se usaron para diagnosticar el prompt, así que el número honesto es el del set de
validación nuevo (README §6): **28/30** con especialidad y urgencia correctas.""",
    ),
    (
        "code",
        """n = len(etiquetas)


def conteo(tasa: str, base: int) -> str:
    return f"{round(float(tasa) * base)}/{base}"


filas = [
    "| Sistema | Urgentes perdidas | A revisión | Urgencia correcta (decididos) | Especialidad correcta | Ambas correctas |",
    "|---|---|---|---|---|---|",
]
for f in leer_csv(RAIZ / "reports" / "tabla_sistemas.csv"):
    rev = round(float(f["tasa_revision"]) * n)
    filas.append(
        f"| {f['sistema']} | {f['urgentes_perdidas']}/{f['urgentes']} | {rev}/{n} "
        f"| {conteo(f['acierto_urgencia_decididos'], n - rev)} | {conteo(f['acierto_especialidad'], n)} "
        f"| {conteo(f['ambas_correctas'], n)} |"
    )
display(Markdown("\\n".join(filas)))""",
    ),
    (
        "code",
        """display(Image(filename=str(RAIZ / "reports" / "matriz_urgencia.png")))
display(Image(filename=str(RAIZ / "reports" / "barrido_umbral.png")))""",
    ),
    (
        "md",
        """## 8. Errores por tipo de derivación

Error = urgencia o especialidad distinta a la etiqueta (una revisión humana no cuenta como error de urgencia). El
análisis de cada error del sistema principal y el cambio propuesto están en el README §7.""",
    ),
    (
        "code",
        """tipos = leer_csv(RAIZ / "reports" / "errores_por_tipo.csv")
sistemas = list(tipos[0])[3:]
filas = ["| Tipo (etiqueta) | Casos | " + " | ".join(sistemas) + " |", "|---" * (len(sistemas) + 2) + "|"]
filas += [f"| {t['dimension']}: {t['valor']} | {t['casos']} | " + " | ".join(t[s] for s in sistemas) + " |" for t in tipos]
display(Markdown("\\n".join(filas)))
for e in leer_csv(RAIZ / "reports" / "errores.csv"):
    print(f"{e['derivacion_id']}: etiqueta {e['urgencia_real']}/{e['especialidad_real']} "
          f"→ {e['urgencia_propuesta']}/{e['especialidad_propuesta']}")""",
    ),
    (
        "md",
        """## 9. Conclusiones

- **La seguridad no depende del modelo:** 0/8 urgentes perdidas incluso con un modelo que se equivoca o con el
  servicio caído (`tests/test_seguridad.py`).
- **El LLM local aporta** lo que la regla no ve (paráfrasis, tipeo, abreviaturas), con costo US$0 y sin que el texto
  salga del equipo.
- **Número honesto:** 28/30 en un set nuevo versionado antes de evaluar; el 37/40 de las etiquetadas es optimista.
- **Error analizado en detalle:** DER-046 (soplo nuevo, Preferente → Regular); causa y cambio propuesto en el README §7.
- **Siguiente paso:** acumular las decisiones reales de la gestora para recalibrar umbrales con más de 40 casos.""",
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
