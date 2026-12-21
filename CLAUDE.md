# Derivaciones: clasificar y priorizar con IA (Problema 6 · UC CHRISTUS)

Componente que lee derivaciones de APS, propone especialidad y urgencia con explicación y confianza,
y **nunca deja como Regular algo que podría ser Urgente**. Siempre propone; decide una persona (R7).
Plazo de entrega: **22-dic-2026 23:59 (Chile)**. Trabajo esperado: 4–6 h.

## Principios (no negociables)
1. **Seguridad antes que acierto.** Urgente → Regular es el error grave (R3). Ante la duda: `Revisión humana`.
   La seguridad NO depende del modelo: el detector de alarmas + una política que nunca baja urgencia deben
   bastar para 0 urgentes perdidas aunque el modelo se equivoque o se caiga.
2. **Privacidad primero.** Ningún teléfono, correo, RUT ni nombre llega a la salida, al log ni a un modelo
   externo (R4). El enmascarado ocurre ANTES de cualquier otra etapa y es determinístico (sin modelo).
3. **Honestidad en la evaluación.** Reglas y prompt se escriben desde `guia_urgencia.md` y R2, NO desde las 40
   etiquetas (que son para medir). El desarrollador sí vio los 120 textos: se declara en el README y por eso se
   mide generalización con un set adversarial propio de paráfrasis nuevas. Umbrales calibrados con etiquetas →
   validación cruzada y se dice. Todo cambio de prompt o de política se elige con un set de validación **nuevo y
   versionado antes de evaluar** (`eval/validacion_especialidad.csv`); las 40 ya sirvieron para diagnosticar el v2,
   así que su número es optimista y el honesto es el de validación. Ese set lo escribió el asistente conociendo los
   errores del v1: no es ciego, y se declara. Un v3 necesitaría otro set nuevo.
4. **Reproducible con un comando y sin pagar.** `--backend regla` funciona sin servicios; las respuestas de los
   LLM se guardan en `cache/` (texto ya enmascarado) y se versionan, así `make eval` reproduce los números sin key.
   El CI (GitHub Actions) lo verifica en cada push.
5. **Pulir, no agregar.** Lo que se evalúa es la calidad de las decisiones, no el volumen de código. No sumar
   modelos, interfaces ni infraestructura; cada cambio nuevo tiene que justificar su lugar con evidencia.

## Decisiones del Paso 0 (detalle en `docs/DECISIONES.md`)
- **Formato de salida** (`data/formato_salida.md` manda): `derivacion_id,especialidad,urgencia,explicacion,confianza`.
  - `urgencia` ∈ `Urgente | Preferente | Regular | Revisión humana` (exacto, con tilde). La revisión humana ES un
    valor de `urgencia`; la urgencia sugerida va en la explicación y en `out/salida_detallada.csv`.
  - `confianza`: número 0–1 con 2 decimales. **"respaldo" no es valor válido** → el respaldo se marca con el prefijo
    `Respaldo (IA no disponible):` en `explicacion` y con la columna `respaldo` del detalle.
  - UTF-8 sin BOM, separador coma, comillas mínimas, fin de línea CRLF (como los insumos). Exactamente 5 columnas.
- **`edad_rango` no se usa**: la guía no la menciona y es inconsistente (colonoscopía "a los 50 años" con 18-39).
- **Datos publicables**: 100 % ficticios (LEEME); van en `data/` sin modificar (`.gitattributes` evita tocar CRLF).
- **Estructura del dataset**: 40 frases clínicas × 3 variantes con relleno administrativo barajado; cada frase
  aparece 1 vez en las 40 etiquetadas → n = 40 casos independientes. Las 80 sin etiqueta miden **consistencia**.
- **`senal_de_alarma` ≠ Urgente**: 11 "si" = 8 urgentes + 2 preferentes + DER-058 (síntomas NEGADOS, contradice la
  guía) → se reporta como posible ruido de etiqueta y se mide el detector con ambas definiciones.

## Backends (interfaz `Classifier`, un archivo por backend)
| nombre CLI      | qué es                                                    | costo                  |
|-----------------|-----------------------------------------------------------|------------------------|
| `gemma-local`   | **Gemma 3 12B vía Ollama en GPU local (RTX 3080 Ti) — principal** | US$0, nada sale del PC |
| `qwen-local`    | Qwen3 14B vía Ollama — comparación (selección de modelo)  | US$0                   |
| `claude-opus`   | Claude Opus 5.5 (`claude-opus-5-5`) — opcional, requiere key | ver config           |
| `claude-haiku`  | Claude Haiku 5.5 (`claude-haiku-5-5`) — opcional, requiere key | ver config         |
| `regla`         | regla simple + detector de alarmas (sin IA)               | US$0                   |
- **Gemma 3 12B es el principal por evidencia** (con la política: 1/40 a revisión vs 3/40, ambas correctas 37/40 vs
  31/40, especialidad en validación 30/30 vs 25/30, mejor calibrada). Qwen3 fue el principal hasta esa comparación.
- **Decisión de la persona: solución 100 % gratuita.** Claude queda implementado y probado con clientes simulados,
  pero no se evalúa con datos reales (no se cargó crédito). El README informa su costo estimado por derivación.
- Jev (TypeSafe) se descartó: no hay key y R6 acepta modelo local; agregarlo = un archivo nuevo.
- Ollama: `/api/chat` con `format` = esquema JSON de `RespuestaLLM`, `temperature 0`, semilla fija; Qwen3 con
  `think: false`.
- Claude: `client.messages.parse(..., output_format=<pydantic>)`, `output_config={"effort": "low"}` (en Opus 5.5 el
  thinking no se puede desactivar), timeout + 1 reintento; `stop_reason == "refusal"`, timeout o error → `FallbackError`.
  **Sin `fallbacks` server-side** a propósito: que conteste otro modelo contaminaría la comparación y el costo.
- Claude no entrega logprobs: el modelo devuelve probabilidades por nivel de urgencia **autodeclaradas**; medir si son
  confiables es parte de la evaluación (calibración).
- Mismo prompt para todos los LLM (`config/prompts/clasificador_<versión>.md`; vigente: v2). La guía se inserta tal cual desde
  `data/guia_urgencia.md`. El texto de la derivación va delimitado y el prompt dice que es dato, no instrucciones.
- Precios en `config/settings.yaml` con fuente y fecha (https://platform.claude.com/docs/en/about-claude/pricing).

## Estándares de ingeniería
**Diseño**: módulos chicos con una responsabilidad; funciones cortas sin efectos ocultos; backends inyectados;
sin valores mágicos (umbrales, palabras clave, señales, pesos, timeouts y precios en `config/*.yaml`, validados con
pydantic); datos tipados de punta a punta (`Derivacion`, `Propuesta`, ...); sin estado global.
**Calidad**: Python 3.12 (compatible ≥3.11), type hints en todo, docstrings breves; `uv` + `pyproject.toml` +
`uv.lock`; `ruff` (lint+formato) y `mypy --strict` limpios; `pre-commit`; `pytest` por módulo + criterios de
aceptación, sin llamadas reales (clientes mockeados); excepciones propias (`FallbackError`, `PIIError`), nunca
`except:` vacío; `logging` (no `print`) y jamás se loguea texto sin enmascarar; salidas determinísticas.
**Secretos**: `ANTHROPIC_API_KEY` solo en `.env` (ignorado); `.env.example` versionado.
**Notebooks**: `notebooks/eda.ipynb` (los datos de UC CHRISTUS: hallazgo → decisión) y `notebooks/demo.ipynb` solo
presentan (importan de `src/triage`, solo muestran texto enmascarado) y se ejecutan completos antes de entregar.
Orden del demo: problema → privacidad → regla simple → alarmas → LLM + política → casos límite (vacíos, ambiguos, inyección)
→ caída del servicio → resultados (conteos) → errores por tipo → conclusiones. Texto mínimo: el detalle va en `docs/EVALUACION.md`.
**Git**: commits chicos (conventional commits). README y resultados se regeneran desde el código.
**CI**: `.github/workflows/ci.yml` corre `make lint`, `make test` y verifica que `out/salida.csv` y `reports/*.csv` se
reproducen idénticos desde `cache/` (sin GPU). El README cubre decisiones técnicas y uso de IA; la evaluación
completa va a `docs/EVALUACION.md` y el detalle caso a caso a `reports/resultados.md` (tablas regeneradas por `make eval`).
**Windows**: todo corre con `uv run ...`; el `Makefile` funciona con GNU make (instalado) y en Linux/Mac.

## Arquitectura
```
texto ─► pii.enmascarar ─► alarmas (señales guía + negaciones + inyección) ─┐
                        ├─► regla simple (palabras clave, sin negaciones) ───┤
                        └─► clasificador LLM (gemma-local | qwen-local | claude-opus | claude-haiku)
                                │ timeout/error/rechazo ─► respaldo = regla simple ─┴─► política ─► explicación ─► salida.csv
```

## Estructura del repo
```
data/                    originales sin modificar
src/triage/
  modelos.py             dataclasses/Literals del dominio
  config.py              carga y valida config/*.yaml (pydantic)
  texto.py               normalización (conserva largo), oraciones, cláusulas, negación
  pii.py                 RUT (CUALQUIER RUT con forma de RUT: los del dataset tienen DV inválido a propósito),
                         teléfonos, correos, nombres → [RUT] [TELEFONO] [CORREO] [NOMBRE]; devuelve conteos;
                         verificar_sin_pii() como guarda antes de enviar a un modelo externo
  regla_simple.py        baseline R5: palabras clave literales de la guía, SIN negaciones (comparador y respaldo)
  alarmas.py             detector de señales de la guía (nivel Urgente/Preferente) con negaciones e inyección
  classifiers/base.py    Protocol Classifier + prompt compartido
  classifiers/claude.py  Anthropic SDK · classifiers/ollama.py  LLM local · classifiers/regla.py  regla como backend
  classifiers/simulado.py caída simulada (demo CA4)
  cache.py               caché en disco por hash (backend, modelo, versión prompt, texto ENMASCARADO)
  auditoria.py           audit/enviado_a_modelo.jsonl: exactamente lo enviado (+ origen api|cache)
  politica.py            política de seguridad (combiner)
  explicacion.py         ≤30 palabras con citas literales del texto enmascarado
  pipeline.py · __main__.py   CLI: python -m triage run|eval|clasificar ("clasificar" = un texto, demo en vivo)
  evaluacion/            métricas, sistemas, barrido, calibración, consistencia, adversarial, reporte
eval/adversarial.csv     set propio (no oficial): typos, abreviaturas, negaciones, vacío, solo PII, inyección
eval/validacion_especialidad.csv  30 derivaciones nuevas para validar cambios de especialidad (versionado ANTES de evaluar)
tests/                   test_pii (CA2), test_seguridad (CA1), test_explicacion (CA3), test_respaldo (CA4),
                         test_casos_borde, + unitarios por módulo
config/                  settings.yaml, regla_simple.yaml, alarmas.yaml, prompts/clasificador_v1.md y v2.md
notebooks/eda.ipynb + demo.ipynb · reports/ · out/salida.csv (+ salida_detallada.csv) · audit/ · cache/
docs/DECISIONES.md · docs/EVALUACION.md · README.md · Makefile · pyproject.toml · .pre-commit-config.yaml · .env.example
.github/workflows/ci.yml  lint + tipos + tests + reproducción de out/salida.csv y reports/*.csv desde cache/
```
Tests de privacidad: el fixture con los datos reales del dataset (10 derivaciones, 12 datos: 5 teléfonos, 3 correos,
2 RUT, 2 nombres) se escribe A MANO; además un barrido amplio independiente de las regex del enmascarador (cualquier
`@`, ≥7 dígitos con separadores, forma RUT).

## Política de seguridad (`politica.py`)
- Urgencia sugerida = la MÁS ALTA entre el detector de alarmas y el clasificador. Nunca se baja.
- Pasa a `Revisión humana` (con **motivo**, visible en la explicación) si:
  - alarma de nivel Urgente y el clasificador no dice Urgente (desacuerdo en lo crítico);
  - propuesta no Urgente pero P(Urgente) del modelo ≥ `umbral_p_urgente`;
  - confianza de urgencia < umbral (más exigente si la propuesta es Regular) — no aplica en respaldo;
  - especialidad Otra con baja confianza; texto vacío/insuficiente; posible instrucción incrustada (inyección).
- Respaldo por derivación: si el LLM falla en una fila, solo esa fila va con la regla simple + alarmas, marcada
  respaldo; el resumen informa cuántas. CA1 se cumple también en respaldo.
- Umbrales elegidos con barrido + validación cruzada sobre las 40 y declarados en `docs/EVALUACION.md`.

## Explicación (`explicacion.py`)
`<Urgencia>/<Especialidad>: menciona "<cita 1>"[, "<cita 2>"].` · revisión: `Revisión humana (sugerida X, Esp): <motivo>; menciona "..."`.
Citas: fragmentos de señales detectadas, evidencia del LLM verificada literalmente, o palabra clave de la regla.
Validador: ≤30 palabras, ≥1 cita literal del texto enmascarado, sin `[RUT]/[TELEFONO]/[CORREO]/[NOMBRE]`.

## Evaluación (R5, CA5)
Sistemas sobre las 40: regla simple · regla+alarmas (respaldo) · Gemma 3 solo/+política (principal) · Qwen3 solo/+política
(y Claude solo/+política si alguien corre con key). Métrica principal (R3): **urgentes perdidas = 0** (restricción dura) y **sensibilidad segura**
= (Urgente o revisión)/8, reportada junto a la **tasa de revisión** (carga del médico). Secundarias: recall del
detector vs `senal_de_alarma` (2 definiciones), costo ponderado (U→R=10, U→P=3, P→R=2, sobre-triage=1, revisión=0,5),
accuracy de urgencia y macro-F1 de especialidad en casos decididos, intervalos de Wilson, barrido de umbral,
calibración por tramo de confianza, consistencia en las 80 (agrupadas por frase clínica sin usar etiquetas),
latencia p50/p95 y costo por derivación, set adversarial, análisis por especialidad × urgencia y 3 errores
explicados.

## README (orden) — decisiones técnicas y uso de IA, no toda la evaluación
Dónde encontrar cada cosa (tabla: lo que pide el enunciado → archivo) · Resultados (tabla TLDR + 4 puntos) · Cómo
correrlo · 1 Arquitectura y modelo de priorización (mermaid, modelo, política, métrica, decisiones, privacidad, costo)
· 2 Cómo se validaron los casos límite · 3 Herramientas de IA y qué se corrigió a mano · Límites.
Los tres números son los tres puntos del campo "README" del formulario.
`docs/EVALUACION.md`: 1 métrica y dataset · 2 ablación y alarmas · 3 umbrales y calibración · 4 ajuste fino sin
entrenar · 5 errores por tipo + tres explicados + DER-027 · 6 adversarial, casos borde y consistencia · 7 tiempos y
costo · 8 producción en AWS.

## Criterios de aceptación → prueba
CA1 `tests/test_seguridad.py` + tabla · CA2 `tests/test_pii.py` (salida + audit) · CA3 `tests/test_explicacion.py` ·
CA4 `tests/test_respaldo.py` · CA5 README "Resultados" y `docs/EVALUACION.md`. Todo corre en el CI en cada push.

## Entrega (formulario UC)
- URL del repo GitHub (público) — obligatorio repo, demo o ZIP. ZIP opcional ≤50 MB **sin** `.venv`, `.git`,
  `node_modules`, `dist`, `build`. El ZIP "nunca se ejecuta" → `out/`, `reports/`, `cache/`, `audit/` y el notebook
  ejecutado van versionados.
- Campo obligatorio "README: decisiones técnicas y uso de IA": 1) arquitectura y modelo de priorización,
  2) cómo se validaron los casos límite, 3) herramientas de IA usadas y qué se corrigió manualmente.
- Horas aproximadas (opcional).
- Carpeta de entrega: `salidas/triage-derivaciones/` (repo), `salidas/triage-derivaciones.zip`,
  `salidas/FORMULARIO_ENTREGA.md` (texto listo para pegar).

## Error analizado
Tener elegida una derivación donde el componente se equivoca: texto, salida, por qué falló y el cambio concreto.
Elegida: **DER-046** (soplo nuevo, Preferente → Regular), `docs/EVALUACION.md` §5. Demo en vivo:
`uv run python -m triage clasificar "<texto>"` (con Ollama encendido; sin él muestra el respaldo).
