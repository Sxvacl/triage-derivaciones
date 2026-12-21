# Registro de decisiones

Formato: decisión · por qué · quién la tomó (P = persona, IA = propuesta de Claude Code aceptada por la persona).

## Cronología

| Fecha | Hito |
|---|---|
| 18-dic | Research del enunciado y los datos; la persona revisa el plan y el `CLAUDE.md` antes de que se escriba código |
| 18-dic | Primera versión completa (enmascarado, alarmas, regla, política, evaluación y tests) con Qwen3 14B local; la persona decide no pagar Claude |
| 18-dic | Selección de modelo: Gemma 3 12B queda como principal, con evidencia frente a Qwen3 14B |
| 18-dic | La persona cuestiona los porcentajes: la tabla pasa a conteos y acierto completo |
| 18-dic | Mejora sin entrenar: set de validación nuevo versionado antes de evaluar; se adopta el prompt v2 y se descarta combinar con la regla |
| 18-dic | Tiempos por etapa, a pedido de la persona |
| 21-dic | Revisión final con el criterio "pulir, no agregar": CI, números honestos, comando `clasificar`, errores por tipo repuestos tras auditar contra el enunciado, EDA |
| 21-dic | Revisión de la salida contra las etiquetas (dos límites nuevos), README centrado en decisiones y `CLAUDE.md` sintetizado |

## Paso 0 (antes de escribir código)

| # | Pregunta | Decisión | Por qué | Quién |
|---|---|---|---|---|
| 1 | ¿Cómo se representa la revisión humana? | Valor `Revisión humana` en la columna `urgencia` (exacto, con tilde) | `formato_salida.md` lo lista como valor válido de `urgencia`. La urgencia sugerida y el motivo van en la explicación y en `out/salida_detallada.csv` | IA |
| 2 | ¿Valores y escritura de columnas? | 5 columnas exactas; especialidades y urgencias con las tildes de R2; `confianza` numérica 0–1 con 2 decimales; UTF-8 sin BOM, coma, CRLF | Es lo que lee la evaluación automática; el número permite al revisor ordenar por confianza | IA |
| 3 | ¿"respaldo" como valor de `confianza`? | No: se marca con el prefijo `Respaldo (IA no disponible):` en la explicación y con confianza 0,30 | `formato_salida.md` solo admite 0–1 o alta/media/baja | IA |
| 4 | ¿`edad_rango` cambia la urgencia? | No se usa | La guía no la menciona y el dato es inconsistente (p. ej. "colonoscopía a los 50 años" con rango 18-39; menores que "trabajan en jornada completa") | IA |
| 5 | ¿Se pueden publicar los datos? | Sí, en `data/` sin modificar | El LEEME declara datos 100 % ficticios con PII inventada a propósito; son necesarios para reproducir | P |

## Hallazgos del research que cambiaron el diseño

- **RUT con dígito verificador inválido a propósito** (LEEME; verificado: 11.056.776-7 debería ser -6). Un enmascarador que valide DV
  dejaría pasar los dos RUT → se enmascara todo lo que tenga forma de RUT. (IA)
- **También hay nombres** ("Paciente Catalina Muñoz Ortiz, …") aunque R4/CA2 solo nombran teléfono, correo y RUT → se agrega `[NOMBRE]`. (IA)
- **El dataset son 40 frases clínicas × 3 variantes** con relleno administrativo barajado; cada frase aparece una sola vez entre las
  40 etiquetadas → n = 40 independientes (intervalos de Wilson), y las 80 sin etiqueta miden consistencia, no generalización. (IA)
- **`senal_de_alarma` no equivale a Urgente**: 11 "si" = 8 urgentes + 2 preferentes + DER-058, cuyo texto NIEGA los síntomas
  ("sin vómitos ni baja de peso"), lo que contradice la regla de la guía → se reporta como posible ruido de etiqueta. (IA)

## Arquitectura y modelos

| Decisión | Por qué | Quién |
|---|---|---|
| No usar Jev (TypeSafe) | Era una idea del borrador inicial; no hay API key, el registro estaba en pausa y R6 acepta modelo local | P |
| Sumar un **LLM local (Qwen3 14B vía Ollama)** | La persona tiene una RTX 3080 Ti (12 GB): costo US$0 y ningún texto sale del equipo | P |
| **Solución 100 % gratuita: el modelo local es el principal**; Claude (Opus 5.5 / Haiku 5.5) queda implementado y probado con simulaciones, pero no se evalúa con datos reales | Primero se planificó cargar US$5 en Claude; al ver los resultados del modelo local (0 urgentes perdidas, 26/26 seguros en el set adversarial) la persona prefirió no pagar | P |
| Comparar con un **segundo modelo local (Gemma 3 12B)** | Cubre la "selección de modelo con evidencia" sin costo; el punto débil de Qwen3 era la especialidad | P (propuesta: IA) |
| **Gemma 3 12B queda como principal** (`gemma-local`); Qwen3 14B como comparación (`qwen-local`) | Con la política: 2 % vs 8 % a revisión, 100 % vs 95 % de acierto de urgencia en decididos, macro-F1 de especialidad 0,81 vs 0,74, mejor calibrada, misma latencia (~4 s). Dos candidatos sobre 40 casos: riesgo de sobreajuste bajo pero no nulo | IA, con la evidencia de §6 (informado a la persona) |
| Corregir la presentación de las métricas (conteos, "especialidad correcta", "ambas correctas") | La persona preguntó si los porcentajes estaban bien: lo estaban, pero "100 %" era solo urgencia en decididos y el acierto completo era 30/40 | P (pregunta) / IA |
| **No entrenar (LoRA)**; mejorar con ajustes sin tocar pesos, validados en un **set nuevo de 30 derivaciones** versionado antes de evaluar | Las 40 etiquetas son el set de prueba y las 80 restantes son variantes de ellas: entrenar sería fuga de datos | P (pidió mejorar sin agrandar el repo) / IA |
| Combinar LLM + regla para la especialidad: **desactivado** | +7 en las 40 pero 0 en el set nuevo (sobreajuste del vocabulario de la regla) | IA, con la evidencia del set nuevo |
| **Prompt v2** ("Otra" no es "ninguna", controles a la especialidad del órgano, Traumatología incluye ortopedia): **adoptado** | Especialidad de Gemma 24/30 → 30/30 en el set nuevo; los cambios estaban propuestos en el README §7 antes de crear la validación | IA, con la evidencia del set nuevo |
| Medir tiempos por etapa, rendimiento y arranque en frío | Insumo para dimensionar la operación | P |
| Regla simple ingenua separada del detector de alarmas | La regla es el comparador honesto de R5 y el respaldo de R6; el detector (guía + negaciones) es parte del componente y sostiene la seguridad aunque el modelo falle | IA |
| La política usa P(Urgente) además de la confianza | Un modelo puede proponer "Preferente" con 25 % de probabilidad de Urgente: eso debe ir a revisión | IA |
| Sin `fallbacks` server-side de Anthropic | Si otro modelo contesta tras un rechazo, se contamina la comparación y el costo; un rechazo se trata como caída → respaldo | IA |
| Probabilidades de urgencia autodeclaradas por el LLM | La API de Claude no entrega logprobs; por eso se mide su calibración en vez de asumirla | IA |
| Caché de respuestas versionada en `cache/` | Evita pagar dos veces y permite reproducir `make eval` sin API key ni GPU (el ZIP de entrega "nunca se ejecuta") | IA |
| Explicación extractiva con citas « » verificadas | Ningún texto generado por el modelo llega a la salida; una cita inventada se descarta | IA |
| Ideación suicida afirmada sin plan = alarma de nivel Urgente | La guía exige "con plan" para Urgente, pero ante la duda se confirma con una persona | IA |

## Alcance

| Decisión | Por qué | Quién |
|---|---|---|
| Núcleo + extras 1–4 del CLAUDE.md (intervalos, calibración, set adversarial, selección de modelo) | Lo que más aporta a la evaluación en 4–6 h | P |
| Sin FastAPI ni Docker | Docker no está instalado en el equipo: no se podría probar | P |
| Repo público con `data/` y `CLAUDE.md` | Reproducibilidad y transparencia sobre el uso de IA | P |
| **Revisión final: "pulir, no agregar código"** → corregir `CLAUDE.md`, CI, números honestos, comando `clasificar` para la demo, README más corto | Lo que se evalúa es la calidad de las decisiones, no el volumen; el repo ya parecía grande para 4–6 h | P (criterio) / IA (lista) |
| **README centrado en decisiones técnicas y uso de IA** (los 3 puntos del formulario + tabla "dónde encontrar cada cosa"); la evaluación completa pasa a `docs/EVALUACION.md` | El formulario pide decisiones y uso de IA, no toda la evaluación; 520 → ~210 líneas | P (corrigió a la IA, que proponía no cortar más) |
| **`CLAUDE.md` sintetizado** (177 → ~100 líneas): principios, comandos, checklist antes de cada commit, contratos y qué va dónde; sin números ni historia | Ya se usó para construir; arrastraba el plan inicial y números que se desactualizan, y le faltaban los comandos y trampas aprendidos en el camino | P (criterio) / IA |
| Reportar primero 28/30 (validación) y no 37/40 | Las 40 se usaron para diagnosticar el v1: su número es optimista. El set de validación tampoco es ciego (lo escribió la IA conociendo los errores) y se declara | IA, aceptado por P |
| No corregir DER-046 | Sin otro set nuevo no se podría medir el arreglo con honestidad; queda analizado con el cambio propuesto | IA, aceptado por P |

## Entorno (Windows)

- Smart App Control bloquea el lanzador `python.exe` que crea `uv` en `.venv` y una DLL de `nbconvert` (`turbohtml`). Solución: copiar el
  intérprete base de uv a `.venv\Scripts`, invocar herramientas con `python -m …` y ejecutar el notebook con `nbclient`. (IA)
