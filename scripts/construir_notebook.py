"""Genera notebooks/eda.ipynb y notebooks/demo.ipynb (solo presentación: la lógica se importa de src/triage)."""

from __future__ import annotations

from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

RAIZ = Path(__file__).resolve().parents[1]

CELDAS_EDA: list[tuple[str, str]] = [
    (
        "md",
        """# Los datos que entregó UC CHRISTUS (EDA)

Qué traen los cinco archivos de `data/` y qué decisión del componente salió de cada hallazgo. Todo texto que se
muestra está enmascarado.""",
    ),
    (
        "code",
        """import re
from collections import Counter

from IPython.display import Markdown, display

from triage.config import RAIZ
from triage.datos import leer_derivaciones, leer_etiquetas
from triage.evaluacion.analisis import frase_clinica, grupos_por_frase_clinica, oraciones, relleno_administrativo
from triage.evaluacion.reporte import tabla
from triage.modelos import ESPECIALIDADES
from triage.pii import enmascarar

DATA = RAIZ / "data"
derivaciones = leer_derivaciones(DATA / "derivaciones.csv")
etiquetas = leer_etiquetas(DATA / "etiquetas.csv")
textos = {d.id: enmascarar(d.texto).texto for d in derivaciones}  # desde aquí, solo texto enmascarado
clinica = frase_clinica(textos)""",
    ),
    (
        "md",
        """## 1. Inventario""",
    ),
    (
        "code",
        """uso = {
    "derivaciones.csv": "Entrada: textos de derivación con su edad_rango",
    "etiquetas.csv": "Especialidad, urgencia y senal_de_alarma de 40 (para medir)",
    "guia_urgencia.md": "La regla con que se etiquetó",
    "formato_salida.md": "El CSV que lee la evaluación automática",
    "LEEME.txt": "Descripción y advertencias del dataset",
}
filas = []
for nombre, para in uso.items():
    b = (DATA / nombre).read_bytes()
    fin = "CRLF" if b"\\r\\n" in b else "LF"
    filas.append((f"`{nombre}`", para, len(b), b.count(b"\\n"), fin, "sí" if b.startswith(b"\\xef\\xbb\\xbf") else "no"))
display(Markdown(tabla(("Archivo", "Para qué sirve", "Bytes", "Líneas", "Fin de línea", "BOM"), filas)))""",
    ),
    (
        "md",
        """## 2. Muestras de cada archivo

De cada CSV, las primeras 5 filas y 5 al azar (semilla fija), con el texto ya enmascarado. Las etiquetas se muestran
junto a la frase clínica de su derivación. Los tres archivos de texto son cortos y van completos: la guía es de donde
salen las palabras clave de la regla simple (el baseline del demo).""",
    ),
    (
        "code",
        """import random

azar = random.Random(42)


def muestras(titulo: str, encabezado: tuple[str, ...], filas: list[tuple[str, ...]]) -> None:
    al_azar = sorted(azar.sample(filas[5:], 5))
    display(Markdown(f"**{titulo} · primeras 5**\\n\\n{tabla(encabezado, filas[:5])}"))
    display(Markdown(f"**{titulo} · 5 al azar**\\n\\n{tabla(encabezado, al_azar)}"))


muestras(
    "derivaciones.csv",
    ("derivacion_id", "edad_rango", "texto (enmascarado)"),
    [(d.id, d.edad_rango, textos[d.id]) for d in derivaciones],
)
muestras(
    "etiquetas.csv",
    ("derivacion_id", "especialidad", "urgencia", "senal_de_alarma", "frase clínica (de derivaciones.csv)"),
    [(e.id, e.especialidad, e.urgencia, "si" if e.senal_de_alarma else "no", clinica[e.id]) for e in etiquetas.values()],
)""",
    ),
    (
        "code",
        """for nombre in ("guia_urgencia.md", "formato_salida.md", "LEEME.txt"):
    print(f"━━━ {nombre} ━━━\\n{(DATA / nombre).read_text(encoding='utf-8').strip()}\\n")""",
    ),
    (
        "md",
        """## 3. Los textos: la mayor parte es relleno

Cada derivación mezcla oraciones administrativas, que se repiten en muchas derivaciones, con una frase clínica.""",
    ),
    (
        "code",
        """relleno = relleno_administrativo(textos)
palabras = sorted(len(t.split()) for t in textos.values())
de_relleno = sum(len(o.split()) for t in textos.values() for o in oraciones(t) if o in relleno)
print(f"Palabras por texto: mín {palabras[0]} · mediana {palabras[len(palabras) // 2]} · máx {palabras[-1]}")
print(f"{len(relleno)} oraciones de relleno distintas = {100 * de_relleno / sum(palabras):.0f} % de todas las palabras")
print(f"\\nDER-006 completo:\\n{textos['DER-006']}\\n\\nDER-006 sin relleno:\\n{clinica['DER-006']}")""",
    ),
    (
        "md",
        """## 4. 40 frases clínicas × 3 variantes

Las derivaciones se agrupan por su frase clínica sin mirar las etiquetas; después se cuenta cuántas etiquetadas caen
en cada grupo.""",
    ),
    (
        "code",
        """grupos = grupos_por_frase_clinica(textos)
print(f"{len(grupos)} grupos · tamaños: {dict(Counter(len(g) for g in grupos))}")
print(f"Derivaciones etiquetadas por grupo: {dict(Counter(sum(i in etiquetas for i in g) for g in grupos))}\\n")
for i in next(g for g in grupos if "DER-006" in g):
    print(f"{i} {'(etiquetada)' if i in etiquetas else '            '} {clinica[i]}")""",
    ),
    (
        "md",
        """## 5. Etiquetas

Qué hay que predecir, y una columna que no significa lo que parece.""",
    ),
    (
        "code",
        """URG = ("Urgente", "Preferente", "Regular")
cuenta = Counter((e.especialidad, e.urgencia) for e in etiquetas.values())
filas = [(s, *(cuenta[(s, u)] for u in URG), sum(cuenta[(s, u)] for u in URG)) for s in ESPECIALIDADES]
filas.append(("**Total**", *(sum(cuenta[(s, u)] for s in ESPECIALIDADES) for u in URG), len(etiquetas)))
display(Markdown(tabla(("Especialidad", *URG, "Total"), filas)))

senal = Counter((e.urgencia, e.senal_de_alarma) for e in etiquetas.values())
display(Markdown(tabla(("`senal_de_alarma`", *URG), [(v, *(senal[(u, v == "si")] for u in URG)) for v in ("si", "no")])))
rara = next(e.id for e in etiquetas.values() if e.senal_de_alarma and e.urgencia == "Regular")
print(f"{rara} (Regular con senal_de_alarma = si): {clinica[rara]}")""",
    ),
    (
        "md",
        """## 6. Datos personales

El LEEME avisa que 10 textos traen datos inventados a propósito. Se cuentan sin mostrarlos.""",
    ),
    (
        "code",
        """conteos = {d.id: enmascarar(d.texto).conteos for d in derivaciones}
con_datos = [i for i, c in conteos.items() if sum(c.values())]
print(f"{len(con_datos)} derivaciones con datos personales: {', '.join(con_datos)}")
print("Por tipo:", dict(sum((Counter(c) for c in conteos.values()), Counter())))


def dv_rut(cuerpo: str) -> str:
    resto = 11 - sum(int(d) * f for d, f in zip(reversed(cuerpo), [2, 3, 4, 5, 6, 7] * 2)) % 11
    return {11: "0", 10: "K"}.get(resto, str(resto))


for d in derivaciones:
    for cuerpo, dv in re.findall(r"(\\d{1,2}\\.?\\d{3}\\.?\\d{3})-([\\dkK])", d.texto):
        valido = dv_rut(cuerpo.replace(".", "")) == dv.upper()
        print(f"{d.id}: RUT con dígito verificador {'válido' if valido else 'INVÁLIDO'} (el número no se muestra)")""",
    ),
    (
        "md",
        """## 7. `edad_rango`

La guía no menciona la edad. ¿Es confiable la columna?""",
    ),
    (
        "code",
        """print("Distribución:", dict(sorted(Counter(d.edad_rango for d in derivaciones).items())))
for d in derivaciones:
    motivos = []
    if d.edad_rango == "0-17" and "jornada completa" in textos[d.id]:
        motivos.append("trabaja en jornada completa")
    if "a los 50 años" in textos[d.id] and d.edad_rango != "40-64":
        motivos.append("colonoscopía de tamizaje «a los 50 años»")
    if motivos:
        print(f"{d.id} · edad_rango {d.edad_rango}: {'; '.join(motivos)}")""",
    ),
    (
        "md",
        """## 8. Hallazgos → decisiones

| Hallazgo | Decisión en el componente |
|---|---|
| 40 frases clínicas × 3 variantes (80 % relleno); cada frase, una vez entre las etiquetadas | n = 40 casos independientes (intervalos de Wilson); las 80 sin etiqueta miden consistencia; la generalización se mide con un set adversarial y uno de validación nuevos |
| Solo 8 urgentes | "0/8 perdidas" se reporta con su intervalo (68–100 %), no como 100 % |
| Los RUT tienen dígito verificador inválido a propósito | Se enmascara todo lo que tenga forma de RUT, sin validar el dígito |
| También hay nombres, aunque R4 nombra solo teléfono, correo y RUT | Se enmascaran como `[NOMBRE]` |
| `senal_de_alarma` = "si" en un Regular con los síntomas negados | No equivale a Urgente; se reporta como posible ruido de etiqueta |
| `edad_rango` contradice al texto y la guía no la usa | No se usa |
| La guía: un síntoma negado no cuenta; ante la duda, Revisión humana | Detector de alarmas con negaciones y política que nunca baja la urgencia |
| CSV en UTF-8 sin BOM con CRLF; `Revisión humana` es un valor válido de urgencia | La salida se escribe igual, con las 5 columnas exactas; `data/` se versiona byte a byte |""",
    ),
]

CELDAS_DEMO: list[tuple[str, str]] = [
    (
        "md",
        """# Triage de derivaciones con IA — demo

Propone **especialidad** y **urgencia** con explicación y confianza, y **nunca deja como Regular algo que podría ser
Urgente**: ante la duda, **Revisión humana**. La lógica vive en `src/triage`; las respuestas del modelo se leen de
`cache/`, así que este notebook corre sin GPU ni API. Los datos de entrada se exploran en `eda.ipynb`.""",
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
validación nuevo (`docs/EVALUACION.md` §4): **28/30** con especialidad y urgencia correctas.""",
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
análisis de cada error del sistema principal y el cambio propuesto están en `docs/EVALUACION.md` §5.""",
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
- **Error analizado en detalle:** DER-046 (soplo nuevo, Preferente → Regular); causa y cambio propuesto en `docs/EVALUACION.md` §5.
- **Siguiente paso:** acumular las decisiones reales de la gestora para recalibrar umbrales con más de 40 casos.""",
    ),
]


NOTEBOOKS = {"eda.ipynb": CELDAS_EDA, "demo.ipynb": CELDAS_DEMO}


def main() -> None:
    for nombre, celdas in NOTEBOOKS.items():
        nb = new_notebook()
        nb.cells = [new_markdown_cell(src) if tipo == "md" else new_code_cell(src) for tipo, src in celdas]
        nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
        destino = RAIZ / "notebooks" / nombre
        destino.parent.mkdir(parents=True, exist_ok=True)
        nbformat.write(nb, destino)


if __name__ == "__main__":
    main()
