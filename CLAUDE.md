# Triage de derivaciones (Problema 6 · UC CHRISTUS)

Componente que lee derivaciones de APS y propone especialidad y urgencia con explicación y confianza. **Nunca deja
como Regular algo que podría ser Urgente.** Propone; decide una persona (R7). Plazo de entrega: 22-dic-2026 23:59
(Chile). Por qué se decidió cada cosa: `docs/DECISIONES.md`. Números vigentes: `docs/EVALUACION.md` (no copiarlos
aquí).

## Principios
1. **Seguridad antes que acierto.** Urgente → Regular es el error grave. La seguridad no depende del modelo: el
   detector de alarmas más una política que nunca baja la urgencia garantizan 0 urgentes perdidas aunque el modelo
   falle o se caiga. Ante la duda, `Revisión humana` con su motivo.
2. **Privacidad.** El enmascarado es determinístico (sin modelo) y va antes de todo. Ningún teléfono, correo, RUT ni
   nombre llega a la salida, al log, a la caché ni a un modelo. Nunca se loguea ni se muestra texto sin enmascarar.
3. **Evaluación honesta.**
   - Reglas y prompt salen de `data/guia_urgencia.md`, no de las 40 etiquetas.
   - Las 120 son 40 frases × 3 variantes: n = 40.
   - Un cambio de prompt o de política se mide con un set nuevo, versionado **antes** de evaluar. El set de
     validación ya se usó para el v2, así que un v3 necesita otro.
   - Lo optimista o lo que no es ciego se declara.
4. **Reproducible y gratis.** Las respuestas de los modelos se versionan en `cache/`: la evaluación se reproduce sin
   GPU ni key, y el CI lo verifica en cada push.
5. **Pulir, no agregar.** Se evalúa la calidad de las decisiones. No sumar modelos, interfaces ni infraestructura sin
   evidencia que lo justifique.

## Comandos
Entorno fuera de OneDrive, antes de cualquier `uv`:
- PowerShell: `$env:UV_PROJECT_ENVIRONMENT = "$env:LOCALAPPDATA\venvs\triage-derivaciones"`
- bash: `export UV_PROJECT_ENVIRONMENT="$LOCALAPPDATA\\venvs\\triage-derivaciones"`

No hay `python` en el PATH: siempre `uv run python -m ...`. Para imprimir Unicode en la consola: `PYTHONIOENCODING=utf-8`.

| Qué | Comando |
|---|---|
| Lint, formato y tipos | `make lint` |
| Tests (sin llamadas reales) | `make test` |
| Evaluación desde la caché | `uv run python -m triage eval --solo-cache` |
| Salida (120 filas) | `uv run python -m triage run --solo-cache` → `out/salida.csv` |
| Una derivación (demo) | `uv run python -m triage clasificar "<texto>"` (sin Ollama, usa el respaldo) |
| Notebooks | `make notebook` (los genera desde `scripts/construir_notebook.py` y los ejecuta) |
| ZIP de entrega | `make zip` → `../triage-derivaciones.zip` |

## Antes de cada commit
- `make lint` y `make test` limpios.
- Después de `eval`, `reports/*.csv` y `out/salida.csv` no deben cambiar; si cambian, es un cambio de resultados y se
  explica. Revertir lo que solo cambia la hora: `git checkout -- audit/`, y `reports/resultados.md` si solo
  variaron los milisegundos.
- No editar a mano:
  - lo que está entre `<!-- AUTO:X -->` en el README y en `docs/EVALUACION.md` (lo escribe `eval`);
  - los `.ipynb` (salen de `scripts/construir_notebook.py`);
  - `data/` (insumos originales, ficticios y publicables, con CRLF).
- Commits chicos (conventional commits). Nunca `.env` ni keys.

## Contratos
- **Salida** (manda `data/formato_salida.md`):
  - columnas `derivacion_id,especialidad,urgencia,explicacion,confianza`;
  - UTF-8 sin BOM, coma y CRLF;
  - `urgencia` ∈ `Urgente | Preferente | Regular | Revisión humana`, con tilde;
  - el respaldo se marca con el prefijo `Respaldo (IA no disponible):` en la explicación, no con otro valor.
- **Política** (`politica.py`): la urgencia sugerida es la más alta entre alarmas y modelo; cualquier motivo la manda
  a revisión humana. Los umbrales están en `config/settings.yaml`.
- **Explicación** (`explicacion.py`): plantilla extractiva de ≤30 palabras, con al menos una cita literal del texto
  enmascarado y sin marcadores de datos personales.
- **Criterios de aceptación:**
  - CA1 `tests/test_seguridad.py`
  - CA2 `tests/test_pii.py`, con un fixture escrito a mano (no con las regex del enmascarador)
  - CA3 `tests/test_explicacion.py`
  - CA4 `tests/test_respaldo.py`
  - CA5 `docs/EVALUACION.md`

## Arquitectura
texto → `pii` → `alarmas` + `regla_simple` + clasificador LLM → `politica` → `explicacion` → `out/salida.csv`.

- **Clasificadores** (`classifiers/`, un archivo por backend):
  - `gemma-local`: el principal;
  - `qwen-local`: comparación;
  - `claude-opus` y `claude-haiku`: opcionales, sin evaluar;
  - `regla`: sin IA.

  Si el modelo falla, esa fila usa el respaldo (regla + alarmas).
- **Auditoría:** lo enviado a cada modelo queda en `audit/`.
- **Configuración** en `config/*.yaml`, validada con pydantic: umbrales, palabras clave, señales, prompt vigente
  `config/prompts/clasificador_v2.md` y precios con su fuente. Nada de valores mágicos en el código.
- **Estándares:** Python 3.12, type hints, `ruff` y `mypy --strict`, excepciones propias (`FallbackError`,
  `PIIError`), `logging` en vez de `print`.

## Qué va dónde
| Archivo | Contenido |
|---|---|
| `README.md` | Decisiones técnicas y uso de IA (los 3 puntos del formulario) más dónde encontrar cada cosa; no toda la evaluación |
| `docs/EVALUACION.md` | Métrica, ablación, umbrales, ajuste del prompt, errores por tipo y explicados, robustez, tiempos, producción |
| `reports/resultados.md` | Tablas caso a caso (generado) |
| `docs/DECISIONES.md` | Quién decidió qué; las correcciones de la persona se registran aquí |
| `reports/` | Tablas y gráficos generados por `make eval` |
| `notebooks/eda.ipynb` | Los datos y las decisiones que generaron |
| `notebooks/demo.ipynb` | El componente; solo presenta, con texto enmascarado |

Fuera del repo (`../`): `triage-derivaciones.zip` y `FORMULARIO_ENTREGA.md`. Error analizado: DER-046
(`docs/EVALUACION.md` §5) y `clasificar` en vivo.
