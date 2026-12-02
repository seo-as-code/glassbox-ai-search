# DIAGNÓSTICO METODOLÓGICO — enfoque BLACK-BOX de Glassbox AI Search (antes AI Search Diagnostic Lab)

| | |
|---|---|
| **Estado** | **PROPUESTA de análisis (2026-10-04), superada en lo normativo por `docs/EPISTEMIC_CHARTER.md` (en vigor desde 2026-10-05).** Se conserva como diagnóstico de origen; donde difiera de la Carta, prevalece la Carta. No modifica código, datos, tests ni especificaciones; no cierra decisiones. |
| **Fecha** | 2026-10-04 |
| **Alcance** | Revisión de `README.md`, `docs/architecture.md`, `docs/methodology.md`, `docs/data-model.md`, la Ground Truth Specification v0.4.0 (revisión 4), `src/config/settings.py`, `src/research/build.py` (texto de la interfaz) y la batería de tests, bajo el principio black-box. |
| **Etiquetas** | **[O]** observado · **[R]** juicio de referencia (anotación humana/LLM, normativo) · **[I]** inferencia · **[C]** variable controlable/intervención · **[U]** causa interna no observable |

---

## 0. Resumen ejecutivo

1. **Hallazgo central.** El Lab es hoy, en la práctica, **un instrumento de referencia** (corpus conocido, congelado, con ground truth anotada) y un **plan de construir un pipeline propio** (Retrieval → Ranking → Evidence → Context → Generation, Fases 2–6). **No existe ninguna vía de medición black-box** sobre un Answer Engine real. Sin embargo, la pregunta de investigación, el planteamiento del README, la interfaz y el *loss-stage taxonomy* (L0–L3) hablan de "en qué punto del pipeline del Answer Engine pierde la entidad su capacidad de participar", como si esos puntos fueran observables.
2. **Riesgo principal.** Que los resultados de un pipeline propio (BM25/dense/hybrid sobre un corpus conocido, donde **sí** podemos atribuir un fallo a una etapa) se lean como diagnóstico de ChatGPT, Gemini o Perplexity. Dentro del pipeline propio la atribución por etapa es legítima; **fuera, no**.
3. **Lo que ya está bien.** La disciplina de observación/hipótesis, la separación entre ausencia en el corpus y ausencia real, los cuatro estados de ausencia (S4 nunca se afirma), el control de variables del lado de la *entrada* (consultas sin nombres de entidad, variación controlada), la procedencia, el congelado y los criterios de aceptación fijados antes de anotar. Todo eso se conserva.
4. **Propuesta.** Un modelo de cinco componentes — **Referencia, Observatorio, Huella (footprint), Registro de hipótesis, Experimentos** — con una cadena **OBSERVAR → AUDITAR HUELLA → HIPÓTESIS → INTERVENIR → RE-MEDIR**, y los pipelines propios degradados a **instrumentos de laboratorio** (generadores de hipótesis, nunca prueba sobre motores reales).
5. **Cambio de lenguaje.** "Pérdida en la etapa L1 (retrieval)" pasa a "**brecha de participación observada** + **hipótesis de brecha compatibles**"; ningún componente interno aparece como causa salvo evidencia externa específica.
6. **Lo que el Lab podrá afirmar:** hechos observados con fecha/motor/versión/modo, tasas de participación con incertidumbre, qué hipótesis son compatibles o quedan descartadas **para ese motor y fecha**, y efectos de una intervención **sobre un resultado observable**. **No** podrá afirmar mecanismos internos.

---

## 1. Diagnóstico del estado actual

### 1.1 Qué es el Lab hoy (hechos verificados en el repositorio)

| Componente | Estado | Tipo epistémico |
|---|---|---|
| Datasets congelados/versionados (Hospitality v0.3.2; Financial v0.4.0 solo manifiesto) | Existe | **[R]** corpus conocido |
| `EvidenceAnnotation`, `RelevanceLabel`, derivación `g/D/S/absent_stated` | Existe (derivación implementada, 231 tests) | **[R]** juicios de referencia |
| Validación, cobertura, report, interfaz de investigación | Existe | Calidad del instrumento |
| Retrieval, Ranking, Context, Generation | **No existe** (`RetrievalConfig`, `ContextConfig`, `ModelConfig` son marcadores inertes) | — |
| Cliente/observador de Answer Engines | **No existe** (README: "Nothing here simulates or approximates ChatGPT, Perplexity…") | — |
| `experiments/`, `results/` | Vacíos | — |

**Consecuencia:** hoy el Lab no ha observado nada de ningún Answer Engine. Todo lo que dice del "pipeline del Answer Engine" es **vocabulario conceptual**, no medición.

### 1.2 Dos proyectos conviviendo sin separarse

| | **Instrumento de referencia (white-box propio)** | **Observatorio black-box** |
|---|---|---|
| Sistema medido | Retrievers/rankers que **nosotros** implementamos | Un Answer Engine **real**, opaco |
| Corpus | Conocido y congelado por nosotros | **Desconocido** (índice del motor ≠ nuestro corpus) |
| Atribución por etapa | **Legítima** (conocemos el interior) | **Ilegítima** (solo hay entradas y salidas) |
| Unidad natural | Chunk | Respuesta, mención, cita/URL, afirmación |
| Existe hoy | Planificado (Fases 2–6) | **No** |
| Responde a la pregunta del Lab | Solo indirectamente (hipótesis) | Directamente |

El problema no es que existan los dos; es que **la documentación presenta el primero como si fuese el segundo**.

---

## 2. A. Qué partes ya siguen correctamente el enfoque

| Parte | Dónde | Por qué es correcta |
|---|---|---|
| "No simula ni aproxima ChatGPT/Perplexity" | README, *Current Limitations* | Límite explícito |
| *Observation vs. hypothesis* | `methodology.md` (§ Observation vs. hypothesis) y spec 3.5 | Separa hecho y creencia |
| *Controlled experimentation, and what Phase 1 has not shown* | `methodology.md` | Dice que no se ha mostrado visibilidad en ningún motor |
| *Corpus absence is not real-world absence* | `methodology.md`; spec 15 | Evita convertir "no lo encontramos" en "no existe" |
| Cuatro estados de ausencia; **S4 (la entidad realmente carece) nunca se afirma** | spec 15 | Rechazo explícito de causalidad no demostrada |
| "Authority ≠ truth", "conflict ≠ falsehood", "as stated by source X at date Y" | spec 12.6, 1 | Toda afirmación es relativa a fuente y fecha |
| Hipótesis marcadas **[H]** y nunca resultados | spec 2 | Disciplina de falsabilidad |
| Control del lado de la **entrada**: 3 variantes por necesidad, sin nombres de entidad, `context` idéntico | spec 7, `query_no_entity_bias` | Es una variable controlable que **sí** se transfiere a black-box |
| Umbrales de calidad fijados **antes** de anotar y no relajables | spec 27.0 (D-16) | Anti post-hoc |
| Congelado + hashes + tag; procedencia (`annotation_basis`, `not_recorded`); no inferir procedencia | manifiestos, `MANIFEST.sha256` | Reproducibilidad y trazabilidad |
| Relevancia **derivada y determinista**; sin tercera capa almacenada | spec 14, `derivation.py` | Evita juicios contradictorios |
| Evidencia **a nivel de afirmación**, condition-complete, con `conditional ≠ exists` | spec 11–12 | Es la unidad que permite medir *fidelidad de la respuesta* (§7) |
| Tests que protegen la integridad del instrumento | `tests/` (231) | Reproducibilidad |

---

## 3. B. Dónde se atribuye (o puede atribuirse) causalidad interna sin evidencia

Gravedad: **Alta** = cambia la lectura del proyecto; **Media** = ambigüedad que acabará en afirmaciones indebidas; **Baja** = redacción.

| # | Dónde | Texto / mecanismo | Problema | Gravedad |
|---|---|---|---|---|
| B1 | `README.md` (*Problem*); `build.py` (texto de la interfaz, p. ej. líneas 324 y 881) | "never retrieved, retrieved but not ranked highly, ranked but not selected as evidence, selected but dropped from the generation context…" | Enumera **seis resultados internos** como si se pudieran distinguir observando. Desde fuera solo se ve el final | **Alta** |
| B2 | Pregunta de investigación (README, `methodology.md`, interfaz, spec 1) | "¿en qué **punto** del pipeline pierde la entidad su capacidad de participar?" | Localiza el fallo en una etapa interna. La pregunta correcta es **qué se observa y qué hipótesis lo explican** | **Alta** |
| B3 | Hoja de ruta (README, `architecture.md`): Fases 2–6 construyen Retrieval/Ranking/Evidence/Context/Generation | El Lab implementa su propio pipeline y luego "mide cómo pierde la entidad". Sin etiqueta, **parece un modelo del motor** | Riesgo de transferir conclusiones del pipeline propio al motor real | **Alta** |
| B4 | Spec 3.3 *Loss-stage taxonomy* L0–L3 ("Detectable from… R_t(n) vs retrieved set") | Requiere un *retrieved set* **observable**. Solo lo tienen nuestros retrievers | En un Answer Engine no se observa el conjunto recuperado. Presentada como taxonomía del fallo de participación, induce a diagnosticar etapas | **Alta** (si se extiende al motor) |
| B5 | `architecture.md` pipeline | Mezcla en una línea etapas **internas** (Retrieval…Context) y salidas **observables** (Answer, Mention, Citation, Recommendation) | No dice qué se puede observar. Todas parecen igual de medibles | Media |
| B6 | "**Evidence**" con dos significados | (i) propiedad del *contenido* (anotación; controlable); (ii) etapa "Evidence Selection" del motor (interna) | Conflación: "mejorar la evidencia" puede leerse como "cambiar lo que el motor selecciona" | Media |
| B7 | Spec 2/22: RQ2–RQ3, 22.1 "Entity-level participation… is it retrieved, at what rank" | Definidas sobre "a retrieval method" sin decir que es **de referencia** | Ambiguo; invita a leerlas como sobre el motor | Media |
| B8 | `methodology.md` § Future: Retrieval Evaluation | "did the system retrieve the evidence it **should** have?" con chunks como referencia | Presupone índice por chunks. Un motor black-box puede no trocear como nosotros: el chunk es **nuestra** unidad, no una propiedad del motor | Media |
| B9 | Spec 2 **[H]** "exact-term queries favour lexical retrieval; colloquial paraphrases favour dense" | Hipótesis correctamente marcada, pero **presupone** que el motor es léxico/denso | Reformular en términos de *sensibilidad de la participación observable a la redacción* | Baja–Media |
| B10 | `RelevanceLabel` descrita como "Recommendation-Eligibility-style question" | Un juicio del investigador se nombra con vocabulario de elegibilidad del motor | Confunde juicio de referencia **[R]** con comportamiento **[O]** | Baja |
| B11 | Spec 15 `S1 not_in_corpus` | "corpus" sin cualificar | En un motor, el corpus accesible es **desconocido**; hay que decir "corpus de referencia" | Baja |
| B12 | **Hueco estructural** | No hay forma de medir participación, citación ni fidelidad en un motor | La pregunta central del Lab no tiene vía de medición | **Alta** (omisión, no redacción) |

**Qué NO se encuentra:** ninguna afirmación del tipo "el embedding/reranker/chunking *de ChatGPT* hace X". El proyecto no ha caído en ese error; el riesgo es **estructural y futuro** (B3, B4, B12).

---

## 4. C. Reformulación: observable vs inferencia

### 4.1 Vocabulario (qué decir en lugar de qué)

| Concepto actual | Problema | Reformulación propuesta | Tipo |
|---|---|---|---|
| "Pérdida en L0 corpus / L1 retrieval / L2 ranking / L3 evidence" | Atribuye etapa | **Brecha de participación observada** (O0–O4, §5.3) + **hipótesis de brecha** (§5.5) | [O] + [I] |
| "Retrieval gap" | Causa interna | "Posible *discoverability/retrieval-stage explanation*" — **hipótesis**, nunca hallazgo | [I] |
| "Evidence" (anotación) | Doble sentido | **Unidad de evidencia del contenido** (*content evidence unit*) | [R] |
| "Evidence" (utilización) | Doble sentido | **Utilización observada de evidencia**: lo que la respuesta afirma y atribuye | [O] |
| `S(e,n)`, `support_status` | "corpus" ambiguo | **Soporte en el corpus de referencia**; para el mundo real: **soporte en la huella** (footprint) | [R] |
| `not_in_corpus` | Sugiere el índice del motor | `not_in_reference_corpus` (el nombre en datos puede mantenerse; cambia el texto) | [R] |
| "Relevance" | Puede leerse como percepción del motor | **Utilidad de referencia** (juicio normativo del investigador) | [R] |
| "El motor recupera / no recupera" | No observable | "El motor **cita / menciona / no cita**…" (observable) | [O] |
| Retrievers BM25/dense/hybrid propios | Pueden leerse como "el motor" | **Instrumentos de referencia**: laboratorio con interior conocido | [R]/[C] |

### 4.2 Reglas de lenguaje para toda la documentación

| Prohibido | Permitido |
|---|---|
| "El embedding de ChatGPT no representa a X" | "X no aparece en esta consulta (observado). Hipótesis compatibles: …; mecanismo no observable" |
| "El reranker penaliza X" | "X aparece detrás de A y B en N de M ejecuciones (observado)" |
| "El chunking del motor divide mal" | "La respuesta omite la condición presente en nuestro contenido (observado). Hipótesis: …" |
| "El índice no contiene X" | "No se observa ninguna cita a una fuente de X en N ejecuciones" |
| "La causa del fallo es retrieval" | "Compatible con una brecha de recuperación; también con A, B y C. Se distingue con el experimento E…" |

Cada afirmación debe llevar **motor, versión/etiqueta, modo (con/sin búsqueda), idioma/localización, fecha y número de ejecuciones**, o no es una observación reproducible.

---

## 5. Modelo conceptual definitivo (propuesta)

### 5.1 Cinco componentes

```text
┌─────────────────────┐        ┌──────────────────────────────┐
│ 1. REFERENCIA  [R]  │        │ 2. OBSERVATORIO  [O]         │
│ corpus congelado,   │        │ sondas repetidas a un motor  │
│ evidencia anotada,  │        │ → Observaciones (respuesta,  │
│ utilidad derivada   │        │   menciones, citas, estabil.)│
└─────────┬───────────┘        └──────────────┬───────────────┘
          │ unidad de comparación             │
          ▼                                   ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. HUELLA (footprint)  [O sobre el mundo, C como palanca]   │
│ el contenido público REAL de la entidad y de terceros:      │
│ accesibilidad, calidad de evidencia, estructura, enlaces,   │
│ datos estructurados, consistencia, actualización, autoridad │
└──────────────────────────────┬──────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. REGISTRO DE HIPÓTESIS  [I]   (estado por motor y fecha)  │
│ compatible · apoyada · descartada · no contrastable         │
└──────────────────────────────┬──────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. EXPERIMENTOS  [C]  intervención → re-medición            │
└─────────────────────────────────────────────────────────────┘
   (opcional) INSTRUMENTOS DE REFERENCIA: BM25/dense/hybrid propios
   → generan hipótesis y ablaciones; **no** son prueba sobre motores
```

**Cadena de trabajo:** `OBSERVAR → AUDITAR HUELLA → HIPÓTESIS → VARIABLE CONTROLABLE → INTERVENCIÓN → EXPERIMENTO → RE-MEDICIÓN`. El **Registro de hipótesis** se actualiza tras cada paso.

**Por qué la Huella es el eslabón que faltaba.** El Lab no controla el índice del motor, pero **sí puede observar y modificar** el contenido público que un motor *podría* usar. La Huella es lo único que es a la vez **observable por nosotros** y **palanca de intervención**. La Referencia (corpus congelado) es una *muestra anotada de una huella en un instante*.

### 5.2 Etiquetas epistémicas (obligatorias en documentos y resultados)

| Etiqueta | Significado | Ejemplos |
|---|---|---|
| **[O]** | Medido directamente, con condiciones registradas | "X aparece en 3 de 20 ejecuciones" |
| **[R]** | Juicio de referencia declarado (humano/LLM), con procedencia | anotación de evidencia, utilidad `g(c,n)` |
| **[I]** | Inferencia: compatible con los datos, no demostrada | "posible brecha de descubribilidad" |
| **[C]** | Variable que el Lab/cliente puede modificar | contenido, estructura, enlaces |
| **[U]** | Causa interna no observable | embedding, reranking, chunking del motor |

Regla: **ninguna conclusión [I] puede presentarse como [O]; ninguna [U] puede aparecer como causa** salvo evidencia externa específica (documentación oficial del proveedor, ablación reproducible bajo condiciones controladas, etc.), citada.

### 5.3 Unidad de observación y variables observables

**Observación** = una ejecución: `motor · etiqueta de versión · modo (búsqueda activada/desactivada, si es configurable) · idioma/localización · marca temporal · necesidad · consulta (y variante) · plantilla de prompt · respuesta íntegra (con hash) · menciones (entidad, posición, valencia) · citas/URLs (dominio, posición, documento mapeado si existe en el corpus de referencia) · entidades recomendadas`.

**Resultados observables por (motor, consulta, entidad, ejecución):**

| Código | Resultado | Definición operativa |
|---|---|---|
| **O0** | Ausente | ni mencionada ni citada |
| **O1** | Citada, no mencionada | fuente de la entidad citada, sin mención en el texto |
| **O2** | Mencionada, no citada | |
| **O3** | Mencionada y citada | |
| **O4** | Recomendada | según una **definición operativa fijada antes** (p. ej., aparece en la lista de opciones sugeridas) |

**Variables derivadas (sobre N ejecuciones):** tasa de participación; tasa de citación (propia / de terceros); prominencia (posición); cuota de fuentes por clase (OFFICIAL / REGULATORY_PUBLIC / EXTERNAL); **fidelidad de condiciones** (§7); **precisión** respecto a la evidencia anotada *"según la fuente X a fecha Y"*; **estabilidad** (varianza y acuerdo entre ejecuciones); **competidores observados** (quién aparece en su lugar).

### 5.4 Condiciones de sonda (así se separan causas **sin** abrir la caja)

| Sonda | Qué se controla | Qué permite distinguir |
|---|---|---|
| **P1 — necesidad abierta** | consulta sin entidad (la del Lab) | participación espontánea |
| **P2 — entidad nombrada** | consulta con la entidad | si el motor "conoce" la entidad y cuán fiel es |
| **P3 — evidencia aportada** | misma pregunta con el contenido de la entidad en el prompt | si, con la evidencia disponible, la respuesta la **utiliza** (utilización vs descubrimiento) |
| **P4 — variantes de redacción** | 3 variantes por necesidad | sensibilidad a la redacción |
| **P5 — repetición** | N ejecuciones, mismas condiciones | variabilidad del modelo |
| **P6 — modo** | con/sin búsqueda, donde sea configurable | contribución observable de la búsqueda |
| **P7 — competidores** | análisis de quién ocupa el hueco | desplazamiento |

Limitación explícita: **P3 no reproduce el contexto real de recuperación**; separa *utilización* de *descubrimiento* solo de forma aproximada.

### 5.5 Catálogo de hipótesis de brecha (todas **[I]**; ninguna afirma mecanismo interno)

| ID | Hipótesis | Firma observable | Variable controlable [C] | Experimento discriminante |
|---|---|---|---|---|
| **H-ACCESS** | La huella no ofrece contenido accesible sobre la necesidad | auditoría externa: sin páginas rastreables/indexables para la necesidad | cobertura temática, publicación, rastreabilidad | E5/E6 |
| **H-EVIDENCE** | El contenido accesible no contiene evidencia explícita y completa | anotación **de la huella real**: afirmaciones sin condiciones, sin cifras, dispersas | claridad, unidades de evidencia condition-complete | E4/E5 |
| **H-ENTITY** | La entidad está poco desambiguada/asociada | P2 falla o confunde; nombres/alias inconsistentes en la huella | entidades, relaciones semánticas, datos estructurados, consistencia de nombre | E4/E5 |
| **H-DISCOVER** | Existe contenido pero es difícil de descubrir | páginas huérfanas, enlazado débil, sin datos estructurados | arquitectura, internal linking, estructura | E4/E5 |
| **H-COMPETE** | Competidores/terceros ocupan el espacio | P1: otros aparecen; citas a terceros con más cuota | autoridad, fuentes externas, cobertura | E5, análisis P7 |
| **H-UTIL** | La evidencia disponible no se utiliza o se degrada (p. ej., sin condiciones) | P3 omite/transforma la evidencia; baja fidelidad | formulación, proximidad claim–condición | E3 |
| **H-VAR** | El resultado es inestable | alta varianza entre ejecuciones | — (control experimental: más ejecuciones) | E0 |
| **H-TEMP** | Contenido obsoleto o no reconocido como vigente | la respuesta cita datos antiguos; fechas ausentes | actualización, fechas visibles | E4/E5 |

Estados del registro: **compatible · apoyada · descartada · no contrastable**, siempre *por motor, modo y fecha*. Una hipótesis nunca se "confirma" como mecanismo; se **apoya** si una intervención ligada a ella mueve el resultado observable **y** las alternativas no lo explican.

### 5.6 Matriz de lectura (patrón observado → qué queda compatible/descartado)

| Patrón observado (motor y fecha concretos) | Compatible | Descartado (solo para ese motor/fecha) |
|---|---|---|
| P1 ausente · P2 correcto y fiel · P3 usa la evidencia | H-COMPETE, H-DISCOVER, H-EVIDENCE, H-VAR | "el motor no conoce a la entidad" (H-ENTITY total), "no usa la evidencia aportada" (H-UTIL) |
| P1 ausente · P2 desconoce o confunde | H-ENTITY, H-ACCESS, H-DISCOVER | — (no se distingue conocimiento de acceso a búsqueda) |
| P1 ausente · P2 correcto · P3 omite condiciones | H-UTIL, H-EVIDENCE | — |
| P1 presente pero solo con citas a terceros | H-COMPETE (dominio propio no preferido), H-DISCOVER | "la entidad es invisible" |
| P1 presente y respuesta dice "sin comisión" sin condición | H-EVIDENCE, H-UTIL (brecha de fidelidad) | — |
| Varianza alta entre ejecuciones | H-VAR | cualquier inferencia hasta repetir |

---

## 6. D. Métricas que se mantienen (como métricas del **instrumento**, no del motor)

| Métrica | Dónde | Papel |
|---|---|---|
| Criterios H-1…H-15 y Q-* (cobertura, balance, dominancia, discriminación, readiness) | spec 27 | Calidad de la Referencia |
| κ / κ ponderado, doble anotación, adjudicación | spec 19, 27.2, D-23 | Fiabilidad de los juicios **[R]** |
| `classify_evidence_coverage` (covered / partial / not) | `validation.py` | Informe, no defecto |
| `g(c,n)`, `D(d,n)`, `S(e,n)`, `absent_stated` | `derivation.py` | Utilidad de referencia determinista |
| Cuatro estados de ausencia | spec 15 | Con nombres cualificados (§4.1) |
| Chequeo de entity-bias, varianza léxica entre variantes | `validation.py` | Control de entrada (transfiere a black-box) |
| Integridad, hashes, congelado, procedencia | `integrity.py`, manifiestos | Reproducibilidad |
| Recall@K, Precision@K, MRR, nDCG@K | spec 22 | **Solo para retrievers de referencia**, etiquetadas como tales |

## 7. E. Métricas a modificar y a añadir

**Modificar**

| Métrica / concepto | Cambio |
|---|---|
| Taxonomía L0–L3 | Mantener **solo** dentro de experimentos con retrievers de referencia ("atribución de etapa **en el pipeline de referencia**"). Para motores: O0–O4 + hipótesis |
| "Entity-level participation" (22.1) | Definirla sobre **observaciones** (menciones/citas), no sobre "recuperado y rango" |
| Recall/nDCG a nivel de chunk | No exigirlos a motores. El equivalente observable es **recall a nivel de documento/URL**: cuántos de los documentos de referencia relevantes (`D(d,n) ≥ 2`) aparecen entre las **citas** |
| `S(e,n)` | Renombrar en la documentación como "soporte en el corpus de referencia"; añadir su análogo medido sobre la huella real |
| Umbrales de potencia (15 consultas) | Reconocer que black-box exige **repeticiones** por (motor, consulta); el tamaño muestral se fija con un estudio de variabilidad (E0), **antes** de interpretar |

**Añadir (todas observables)**

| Métrica | Definición |
|---|---|
| **Tasa de participación** | proporción de ejecuciones con O2–O4 |
| **Tasa de citación** (propia / terceros) | proporción con O1/O3; cuota por clase de fuente |
| **Prominencia** | posición media/mediana de la entidad entre las mencionadas |
| **Fidelidad de condiciones** | proporción de respuestas que, al afirmar un hecho `conditional`, conservan la condición. Usa directamente `condition_text` |
| **Exactitud respecto a la referencia** | afirmaciones de la respuesta que coinciden con la evidencia anotada, *según la fuente y fecha* (nunca "verdad real") |
| **Estabilidad** | varianza y acuerdo entre ejecuciones; intervalo de confianza |
| **Desplazamiento** | entidades que ocupan el lugar de la entidad objetivo |
| **Efecto de intervención** | diferencia pre/post frente a control, con incertidumbre |

---

## 8. F. Experimentos que permiten evaluar intervenciones externas

Todos se **preregistran** (hipótesis, variables, número de ejecuciones, criterio de éxito/fracaso) **antes** de ejecutar. Se fijan motor, versión/etiqueta, modo, idioma y fecha. Se guardan las respuestas íntegras.

| ID | Experimento | Diseño | Mide | Limita la conclusión |
|---|---|---|---|---|
| **E0** | **Variabilidad y repetibilidad** | N ejecuciones idénticas por (motor, consulta) | varianza, acuerdo, N necesario | Sin E0 no se interpreta nada |
| **E1** | **Mapa de participación** | 15 consultas × motores × N, entidades sin nombrar | O0–O4, cuota de fuentes, competidores | Descriptivo; no causal |
| **E2** | **Contraste con entidad nombrada** | misma necesidad, consulta con entidad | conocimiento y exactitud | No distingue conocimiento de acceso a búsqueda |
| **E3** | **Evidencia aportada (utilización)** | P3: contenido en el prompt, con/sin la condición adyacente | fidelidad de condiciones, uso | Contexto ≠ recuperación real |
| **E4** | **Intervención en banco de pruebas controlado** | entidades **ficticias** con asignación aleatoria de variantes de contenido (estructura, evidencia, datos estructurados, enlazado) | cambio en participación/citación | Latencia de indexación; ética (§10); no generaliza sin replicar |
| **E5** | **Intervención en entidad real con control** | pre/post con entidades comparables **no intervenidas** (diferencias en diferencias), medición repetida | efecto sobre O/citas/fidelidad | No aleatorio; confusores externos |
| **E6** | **Auditoría de huella** | rastreo del contenido público: accesibilidad, evidencia (anotada con el mismo protocolo), enlazado, datos estructurados, nombres | estado de la huella; asociación con E1 | Correlacional |
| **E7** | **Consistencia entre motores** | mismas sondas en varios motores | acuerdo entre motores | Cada motor evoluciona |
| **E8** | **Ablaciones en retrievers de referencia** | condition-complete vs frase; entidad en el chunk; etc., bajo BM25/dense/hybrid propios | efecto en recuperabilidad **del instrumento** | **Solo genera hipótesis**; no prueba nada sobre un motor |

**Orden recomendado:** E0 → E1 → E6 → E2/E3 → (E8 en paralelo) → E5/E4 con la hipótesis ya acotada.

---

## 9. G. Conclusiones que el Lab NO puede producir · H. Las que SÍ

**No puede producir**

1. Que un fallo se **deba** al embedding, reranker, chunking, índice o lógica de generación de un motor concreto.
2. Que un resultado del **pipeline de referencia** describa el comportamiento de un motor real.
3. Que una entidad "no está en el índice" del motor.
4. Que una entidad "carece" de un producto o condición en el mundo real (S4).
5. Una afirmación general sobre "los Answer Engines": solo sobre motor, versión/etiqueta, modo, idioma y fecha **medidos**.
6. Causalidad a partir de **correlación** (p. ej., huella pobre ↔ baja participación) sin intervención y control.
7. Cuál es el "mejor banco" o una recomendación financiera.
8. Extrapolar entre verticales (Hospitality ↔ Financial) sin declarar la no comparabilidad.

**Sí puede producir**

1. **Hechos observados** reproducibles, con condiciones registradas.
2. **Tasas con incertidumbre** de participación, citación, prominencia, fidelidad y estabilidad.
3. **Qué hipótesis son compatibles y cuáles quedan descartadas** para un motor, modo y fecha concretos.
4. **Efectos de intervenciones** sobre resultados observables, con el alcance que permita el diseño (aleatorizado/controlado → efecto de la intervención; no aleatorizado → asociación ajustada).
5. **Estado de la huella** de una entidad respecto a la referencia (evidencia, condiciones, accesibilidad).
6. **Qué permanece desconocido**, listado explícitamente.
7. **Ablaciones sobre instrumentos de referencia** como hipótesis a contrastar, etiquetadas como tales.

---

## 10. Riesgos y límites del propio modelo (para no sobrevender)

| Riesgo | Efecto | Mitigación |
|---|---|---|
| **No estacionariedad** del motor (versiones, índices cambian) | Un resultado caduca | Versión/fecha en cada observación; re-medición periódica; E0 |
| **No determinismo** | Una ejecución no es un hecho | N repeticiones; intervalos |
| **Acceso y términos de uso** | Consultar motores de forma automática puede estar restringido | Decisión del propietario: API, modo manual o proveedor autorizado |
| **Latencia de indexación** | Una intervención puede tardar en notarse | Ventanas de medición declaradas; sin lectura negativa prematura |
| **Banco de pruebas ficticio** | Aislado del conocimiento previo del modelo, pero es contenido nuevo en la web | Decisión ética: no engañar a usuarios; etiquetar; coste/beneficio |
| **Confusión temporal** | Efectos ajenos a la intervención | Controles no intervenidos; diferencias en diferencias |
| **Anotación LLM** | Sesgos compartidos | Doble anotación, muestra humana (ya definido) |
| **Representación ≠ página real** | Resultados léxicos del instrumento dependen de la redacción | Estratificar por `representation_kind` (ya definido) |

---

## 11. Trazabilidad con las 8 preguntas del Lab

| Pregunta | Componente | Salida |
|---|---|---|
| 1. ¿Dónde observamos la pérdida de participación? | Observatorio (E1) | Resultado O0–O4 por motor/consulta/entidad |
| 2. ¿Qué evidencia tenemos? | Referencia + Huella (E6) | Unidades de evidencia, estado de la huella, respuestas íntegras |
| 3. ¿Qué hipótesis son compatibles? | Registro (matriz 5.6) | Estado por hipótesis, motor y fecha |
| 4. ¿Cuáles podemos descartar? | Sondas P2/P3/P5 | Descartes acotados |
| 5. ¿Qué variables externas controlamos? | Huella [C] | Lista de palancas (contenido, estructura, enlazado, datos estructurados, fuentes, autoridad, actualización) |
| 6. ¿Qué experimento ejecutamos? | E3–E5 | Diseño preregistrado |
| 7. ¿Qué cambio observamos después? | Re-medición | Efecto con incertidumbre |
| 8. ¿Qué concluimos y qué sigue desconocido? | Registro + sección **Desconocido** | Informe con [O]/[I]/[U] separados |

**Entregable de utilidad empresarial — "Informe de diagnóstico de participación":** participación observada (con N y condiciones) · huella frente a la referencia · hipótesis compatibles/descartadas · palancas ordenadas por *contrastabilidad y coste* (no por probabilidad supuesta) · experimento propuesto con criterio de éxito · lo que **no** sabemos.

---

## 12. I. Cambios metodológicos y de documentación necesarios

| Prio | Cambio | Dónde | Naturaleza |
|---|---|---|---|
| **P1** | Reformular la pregunta de investigación: de "en qué punto pierde" a "qué se observa, qué hipótesis lo explican, qué variables controlables lo modifican" | `README`, `methodology.md`, `build.py` (interfaz), spec 1 | Documentación |
| **P2** | Añadir en la metodología el **modelo de cinco componentes**, las etiquetas [O][R][I][C][U] y las reglas de lenguaje | `methodology.md` (nueva sección), `architecture.md` | Documentación |
| **P3** | Reetiquetar Fases 2–6 como **Instrumentos de referencia** con aviso de no transferencia; añadir fase **Observatorio black-box** y fase **Huella/Intervenciones** | `README`, `architecture.md` | Documentación |
| **P4** | Dividir el pipeline de `architecture.md` en **observable** (Answer, Mention, Citation, Recommendation, fuentes) e **interno [U]** | `architecture.md` | Documentación |
| **P5** | Separar "evidencia del contenido" de "utilización observada de evidencia" | `methodology.md`, `data-model.md`, spec 12 | Documentación |
| **P6** | Reescribir spec 2 (RQ), 3.3 (L0–L3), 22.1: L0–L3 solo como atribución **dentro del pipeline de referencia**; añadir RQ observables | spec | Especificación |
| **P7** | Cualificar `not_in_corpus` y el resto del vocabulario de ausencia ("de referencia") | spec 15, `methodology.md` | Documentación (los identificadores en datos pueden mantenerse) |
| **P8** | Crear el **Registro de hallazgos** (*claim ledger*): cada conclusión con tipo [O]/[I]/[U], motor, versión, modo, fecha, N, evidencia y estado | nuevo documento | Documentación |
| **P9** | Documento de **diseño de experimentos** (preregistro) con E0–E8 | nuevo documento | Documentación |
| **P10** | Más adelante (con autorización): modelos `Run`/`Observation`, plantilla de preregistro, y un test de lenguaje que detecte frases causales prohibidas en la documentación | código/tests | Futuro; **no ahora** |

**Lo que no cambia:** el baseline Hospitality v0.3.2 (congelado), las decisiones D-* cerradas, la derivación implementada y los tests. Este diagnóstico es compatible con todo ello: la Referencia **es** el instrumento sobre el que se apoya la comparación.

### Decisiones que solo puede tomar el propietario

1. **¿Se adopta el Observatorio black-box como alcance central** (frente a un pipeline propio como fin en sí mismo)?
2. **¿Qué motores y modos entran, y con qué acceso** (API, interfaz manual, proveedor), dado el riesgo de términos de uso?
3. **¿Se aprueba reencuadrar Fases 2–6 como instrumentos de referencia** y añadir las nuevas fases?
4. **¿Se acepta un banco de pruebas con entidades ficticias** (E4) y bajo qué condiciones éticas?
5. **¿Se adoptan el vocabulario, las etiquetas [O][R][I][C][U] y las reglas de lenguaje** como obligatorias?

---

## 13. Conclusión

El Lab no ha cometido el error de atribuir a un motor concreto un fallo interno. Lo que sí contiene es **una pregunta y una hoja de ruta formuladas en términos de etapas internas** y **ningún observatorio black-box**: justo la pieza que su objetivo requiere. El rigor ya construido (referencia, anotación, derivación, congelado, procedencia, control de la entrada) es **reutilizable tal cual** como el patrón contra el que comparar lo que se observa en un motor y como base para auditar la huella. El cambio necesario es de **definición de alcance y de lenguaje** más que de código: pasar de "¿en qué etapa falla el motor?" a "¿qué observamos, qué hipótesis son compatibles y qué podemos cambiar para modificarlo?", con cada afirmación etiquetada como observada, de referencia, inferida, controlable o desconocida.
