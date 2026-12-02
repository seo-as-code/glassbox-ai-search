# Glassbox AI Search

**Un entorno de búsqueda con IA controlado y totalmente observable. Los motores de respuesta reales son cajas negras;
este laboratorio reconstruye su pipeline de recuperación en miniatura — corpus conocido, verdad de referencia conocida,
recuperación léxica, densa e híbrida inspeccionable — para que cada resultado se pueda trazar, reproducir y auditar en
lugar de suponer.**

[![CI](https://github.com/seo-as-code/glassbox-ai-search/actions/workflows/ci.yml/badge.svg)](https://github.com/seo-as-code/glassbox-ai-search/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-blue)
![Tests](https://img.shields.io/badge/tests-695%20passing-brightgreen)
![Estado](https://img.shields.io/badge/estado-laboratorio%20de%20investigaci%C3%B3n-orange)

> **Estado: laboratorio de investigación, construido en abierto.** La base de datos y el sistema de recuperación
> controlada están implementados, auditados y probados (695 tests). La evaluación **todavía no se ha ejecutado**, a
> propósito: está bloqueada hasta que exista un registro de pre-registro y se congele un segundo dataset más grande.
> Nada de este repositorio es una afirmación medida sobre ChatGPT ni sobre ningún otro motor comercial.
>
> *Read in English: [README.en.md](README.en.md).*

---

## Contenido

1. [El problema](#el-problema)
2. [La idea: una caja de cristal junto a la caja negra](#la-idea-una-caja-de-cristal-junto-a-la-caja-negra)
3. [Encontrar el paso en el que se pierde la evidencia](#encontrar-el-paso-en-el-que-se-pierde-la-evidencia)
4. [Qué está construido hoy](#qué-está-construido-hoy)
5. [Cómo funciona](#cómo-funciona)
6. [La carta epistemológica: qué puede y qué no puede concluir el laboratorio](#la-carta-epistemológica-qué-puede-y-qué-no-puede-concluir-el-laboratorio)
7. [El dataset (edición pública)](#el-dataset-edición-pública)
8. [Puntos técnicos destacados](#puntos-técnicos-destacados)
9. [Cómo se planifica y se gobierna el trabajo](#cómo-se-planifica-y-se-gobierna-el-trabajo)
10. [Recorrido de 10 minutos para revisores](#recorrido-de-10-minutos-para-revisores)
11. [Inicio rápido](#inicio-rápido)
12. [Mapa del repositorio](#mapa-del-repositorio)
13. [Hoja de ruta](#hoja-de-ruta)
14. [Proyectos relacionados](#proyectos-relacionados)

---

## El problema

Los motores de respuesta como ChatGPT, Gemini, Perplexity o los AI Overviews de Google deciden cada vez más qué
empresas, productos y fuentes ve un usuario. No devuelven una lista de enlaces: sintetizan una respuesta, y una entidad
que es fácil de encontrar en la búsqueda clásica puede no aparecer en esa respuesta: ni mencionada, ni citada, ni
recomendada.

Cuando eso ocurre, la pregunta natural es *«¿en qué paso nos hemos perdido?»*. ¿Faltaba el contenido? ¿Nunca se
recuperó? ¿Se recuperó, pero quedó demasiado abajo? ¿Se encontró, pero tal como está escrito no sirve?

Desde fuera, **esa pregunta no se puede responder.** Nadie ajeno al proveedor puede observar el índice de un motor, sus
embeddings, la reescritura de la consulta, el chunking, la recuperación interna, los pesos del ranking, la selección
del contexto o la generación. El sector suele llenar ese hueco con diagnósticos seguros de sí mismos («la recuperación
del motor ha fallado», «el reranker te penaliza») que ninguna observación externa puede sostener.

## La idea: una caja de cristal junto a la caja negra

Glassbox AI Search hace lo contrario. En lugar de adivinar qué pasa dentro de un sistema que no se puede abrir,
**construye un pipeline de búsqueda en el que cada paso se puede abrir**: un pequeño buscador propio, con un corpus cuyo
contenido se conoce frase a frase, una verdad de referencia que dice qué frases son evidencia válida para qué necesidad,
y recuperadores cuyas puntuaciones se pueden recalcular a mano.

![Dos pipelines: un motor de respuesta real como caja negra y glassbox-ai-search como pipeline controlado donde cada paso es observable](docs/assets/two-pipelines.es.svg)

Los dos pipelines **nunca se confunden**, y esa disciplina es el núcleo del proyecto:

- **El pipeline A** es el motor de respuesta real. Solo se puede observar su entrada (una consulta) y su salida (una
  respuesta, con menciones, citas o recomendaciones).
- **El pipeline B** es el laboratorio. Su corpus, su verdad de referencia, su recuperación y su ranking son sistemas
  experimentales propios. *No* son un modelo de ChatGPT, y el laboratorio nunca afirma que lo sean.
- Los únicos vínculos entre ambos son **la misma entrada** (la necesidad de información y sus consultas) y **una
  comparación de resultados en condiciones fijadas antes de medir**.

La caja de cristal no ofrece una ventana al interior de ChatGPT. Ofrece algo más útil y más honesto: un lugar donde una
hipótesis sobre *por qué* un contenido no aparece se puede formular con precisión, probar sobre un sistema que se
entiende por completo y, solo entonces, trasladar a la caja negra — como hipótesis, nunca como hecho.

## Encontrar el paso en el que se pierde la evidencia

Dentro de la caja de cristal, «¿en qué paso nos hemos perdido?» sí tiene respuesta. El laboratorio separa cuatro capas,
cada una con su propia pregunta, sus propias métricas y su propia etiqueta epistémica:

![Capas de diagnóstico: L0 corpus y verdad de referencia, L1 recuperación controlada, L2 ranking controlado, L3 utilidad de la evidencia; después, la participación en el motor fuera de la caja de cristal y la brecha de participación de caja negra](docs/assets/diagnostic-layers.es.svg)

| Capa | Pregunta | Se mide con |
|---|---|---|
| **L0 · Corpus y verdad de referencia** | ¿Existe en el corpus evidencia verificable para esta necesidad? | Anotaciones de evidencia, cobertura por (necesidad, dimensión), soporte de la entidad derivado del corpus `S(e,n)` |
| **L1 · Recuperación controlada** | ¿*Nuestro* recuperador devuelve esa evidencia para esta consulta? | Recall@K junto a su techo, Evidence Recall@K |
| **L2 · Ranking controlado** | ¿Queda en una posición competitiva frente a las entidades pares? | nDCG@K, MRR, posición, PeerRank / PeerPct |
| **L3 · Utilidad de la evidencia** | ¿Lo recuperado sirve tal como está: vigente, condicionado, una afirmación en vez de evidencia? | Tipo de evidencia, polaridad, condiciones, vigencia |

Un ejemplo con el lenguaje del laboratorio: *para la necesidad «un viaje de negocios junto al recinto ferial», el Hotel
Alfa tiene soporte con calidad de evidencia en el corpus (L0 se cumple); LEX-1 recupera dos de sus tres celdas de
evidencia en el top 10 (L1: Evidence Recall@10 = 0,67); su mejor chunk válido queda detrás de dos pares (L2: PeerPct =
0,5). La celda que falta es una frase de ubicación que solo usa el nombre de un lugar emblemático, que el recuperador
léxico no puede casar con las palabras de la consulta: una hipótesis que se prueba reescribiendo esa frase y volviendo a
medir.* Las cifras son ilustrativas: todavía no se ha ejecutado ninguna evaluación.

Solo cuando L0–L2 son favorables **y** un motor de respuesta sigue mostrando una participación baja, medida en
condiciones pre-registradas, el laboratorio habla de una **brecha de participación de caja negra** (criterios C1–C6 de
la [carta](docs/EPISTEMIC_CHARTER.md#7-black-box-participation-gap)). Incluso entonces informa de una *discrepancia
observable*, nunca del mecanismo interno que la produce.

## Qué está construido hoy

| Componente | Estado |
|---|---|
| Modelo de datos (entidad, documento, chunk, necesidad de información, consulta, anotación de evidencia, etiqueta de relevancia) | ✅ Implementado y validado |
| Capa de verdad de referencia: tipo, alcance, polaridad y fuerza de la evidencia; clasificación de cobertura; relevancia derivada `g`, `D`, `S` | ✅ Implementada y validada |
| Dataset congelado con manifiesto de hashes byte a byte y un oráculo de tests independiente | ✅ Congelado (edición pública) |
| Interfaz de investigación estática para explorar cada registro sin abrir un JSONL | ✅ Generada |
| Recuperación controlada: `PRE-1`, `LEX-1` (BM25), `DEN-1` (densa), `HYB-1` (fusión por rango recíproco), desempate determinista | ✅ Implementada y auditada; probada con datos sintéticos |
| Métricas: Recall@K frente a su techo, nDCG@K, MRR, Evidence Recall@K, posición competitiva, casos indefinidos explícitos | ✅ Implementadas y auditadas; probadas con datos sintéticos |
| Salvaguardas: registro de pre-registro, elegibilidad del corpus, neutralidad de entidad, registros de ejecución de escritura única, política de entorno | ✅ Implementadas y probadas |
| Herramientas para un segundo dominio: captura con procedencia (respetando robots.txt), acuerdo entre anotadores (κ de Cohen y ponderado), puertas de congelación | ✅ Implementadas; probadas con datos sintéticos. Los datos del piloto son privados (ver abajo) |
| Ejecución de la evaluación sobre un dataset congelado | ⏸ No ejecutada: bloqueada por diseño hasta que se escriba el pre-registro |
| Observación de motores de respuesta reales | ⏸ Especificada como una puerta aparte; no forma parte del plan actual |
| Construcción de contexto y generación de respuestas | ✖ Fuera de alcance a propósito: fingirían reconstruir el interior de un motor |

**Tamaño:** unas 11.000 líneas de Python en `src/`, 6.700 líneas de tests (31 módulos de test, 695 tests) y 3.300
líneas de documentos de metodología y especificación.

## Cómo funciona

### 1. Un modelo de datos que separa el «por qué» del «qué»

Siete modelos pequeños y separados a propósito (`src/data/models.py`, explicados en [docs/data-model.md](docs/data-model.md)):

- **Information Need** (necesidad de información): *por qué* alguien busca («un sitio tranquilo para desconectar en
  Ibiza»), con las dimensiones observables que la satisfarían (`quiet_environment`, `wellness`, `adults_oriented`).
- **Query** (consulta): *qué palabras* escribe. Tres formulaciones controladas por necesidad, mismo contexto y solapamiento
  de palabras comprobado, para distinguir «la entidad no cubre esta necesidad» de «la entidad no cubre una forma de
  pedirla».
- **Entity · Document · Chunk**: el corpus. Los chunks se curan frase a frase, no los corta un divisor automático.
- **EvidenceAnnotation** (anotación de evidencia): un juicio regido por protocolo sobre un chunk para una necesidad y
  una dimensión: si es `evidence`, `claim` (afirmación), `inference` o `noise` (ruido); si habla del propio
  establecimiento, de su marca, de su formato o de su zona; si dice que algo existe, que falta o que es lo habitual; y
  cuán explícito es.
- **RelevanceLabel** (etiqueta de relevancia): un juicio aparte, a nivel de entidad, sobre su idoneidad; nunca se mezcla
  con la evidencia a nivel de chunk.

A partir de las anotaciones, el laboratorio **deriva** (nunca almacena) la relevancia del chunk `g(c,n)`, la del
documento `D(d,n)` y el soporte de la entidad `S(e,n)`. Así la verdad de referencia tiene una única fuente y cualquier
cifra construida encima se puede recalcular.

### 2. Una verdad de referencia que distingue «no existe» de «no está en nuestro corpus»

Cada par `(necesidad de información, dimensión)` se clasifica como `covered`, `partially_covered` o `not_covered`. Un
hueco significa *que al corpus le falta soporte con calidad de evidencia*, **no** que el hotel real carezca de esa
característica. Los huecos conocidos se documentan, no se rellenan a escondidas. Una captura fallida de una fuente se
registra como `source_unretrieved`, nunca como evidencia de ausencia.

### 3. Recuperación controlada, especificada antes de escribirse

Los recuperadores siguen una [especificación](docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md) de 900 líneas que pasó dos
rondas de auditoría antes de implementarse:

- **`PRE-1`**: Unicode NFKD, eliminación de acentos, minúsculas, tokens alfanuméricos. Sin stopwords ni stemming: es la
  misma normalización que detecta nombres de entidad en las consultas, de modo que la comprobación de neutralidad y el
  emparejamiento léxico comparten una única definición.
- **`LEX-1`**: BM25 con la IDF de Lucene, `k1 = 1.2`, `b = 0.75` (valores por defecto de la librería, elegidos a priori
  y nunca ajustados). Una implementación de referencia en Python puro, con un orden de suma fijo, para que las
  puntuaciones sean **reproducibles bit a bit** y no dependan de semillas de hash.
- **`DEN-1`**: un bi-encoder con similitud coseno, búsqueda exacta, CPU, float32, lotes de 1, pesos fijados y
  verificados por SHA-256, sin API. El modelo se elige con una regla fijada **antes de que exista ningún resultado**
  (`MSR-1`: licencia, entrenamiento multilingüe documentado, revisión inmutable, ningún chunk truncado, presupuesto de
  CPU), con un desempate determinista. Si ningún candidato cumple sobre el corpus congelado, la recuperación densa se
  declara no disponible: no se elige un sustituto a posteriori.
- **`HYB-1`**: fusión por rango recíproco de los rankings completos de LEX-1 y DEN-1, con la constante 60 del artículo
  original, pesos iguales y sin ajustar.
- **`TIE-1`**: un desempate determinista, para que dos ejecuciones nunca ordenen de forma distinta puntuaciones iguales.

### 4. Métricas que se niegan a inventar ceros

`src/retrieval/metrics.py`, `evidence.py`, `position.py`, `undefined.py`:

- **Recall@K se publica siempre junto a su techo** (con pocos chunks relevantes, ni un recuperador perfecto llega a 1).
- **nDCG@K** usa una función de ganancia definida en la especificación, sobre grados ordinales.
- **Evidence Recall@K** cuenta *celdas* distintas de evidencia de referencia `(necesidad, dimensión, sujeto)` cubiertas
  en el top K, no chunks: diez frases recuperadas que dicen lo mismo no cuentan como diez evidencias.
- **La posición competitiva** (`PeerRank`, `PeerPct`) compara una entidad solo con pares que tienen el mismo nivel de
  soporte; el conjunto de pares se calcula únicamente a partir de la verdad de referencia, nunca a partir de un ranking.
- **Trece casos indefinidos** (ningún chunk relevante, menos de dos pares, ninguna celda de evidencia, una celda solo con
  evidencia caducada…) se devuelven como *indefinidos* con un código de motivo, nunca como 0.

### 5. Salvaguardas para no engañarnos a nosotros mismos

Lo más característico del código es lo que **se niega** a hacer (`src/retrieval/harness.py`, `preregistration.py`,
`corpus.py`, `neutrality.py`, `runrecord.py`):

- **Ninguna evaluación sin pre-registro.** Una ejecución de evaluación no puede arrancar sin un registro de pre-registro
  tipado y en dos etapas (recuperadores, modelos, parámetros, K, umbrales, métricas, entidades, protocolo de comparación,
  entorno, hashes). El validador falla en cerrado ante cualquier campo ausente o sin tipo.
- **Solo son elegibles corpus congelados y verificados byte a byte.** Un dataset debe estar congelado, coincidir con su
  manifiesto SHA-256, validar sin incidencias y coincidir con la identidad que nombra el registro.
- **Neutralidad de entidad.** Se rechaza una consulta que nombre una entidad (por nombre, nombre público o alias, como
  tokens completos): un recuperador no debe recibir ayuda del nombre de la entidad.
- **Ningún camino de vuelta de un resultado a la configuración.** Una auditoría de fugas comprueba que ningún resultado
  pueda cambiar un modelo, un recuperador, K, un umbral, la ganancia, el conjunto de pares o una consulta; los dos
  riesgos que quedan a nivel de proceso están documentados.
- **Registros de ejecución de escritura única y un índice de ejecuciones solo de añadido.** Cada ejecución se registra
  antes de que exista ningún ranking, lleva el hash de su pre-registro y hay que informar de todas, no solo de las buenas.
- **Política de entorno `ENV-1`.** Solo CPU, número de hilos fijo, versiones de librerías y hardware registrados.

### 6. Una interfaz de investigación para personas

`python -m research.build` genera una web estática y filtrable (`research/index.html`, se abre desde `file://`, sin
servidor) que muestra cada necesidad, consulta, entidad, documento, chunk, anotación y hueco de cobertura. Se genera con
el mismo cargador y el mismo validador que usan los tests, así que lo que ve un revisor es exactamente lo que ve el
código.

## La carta epistemológica: qué puede y qué no puede concluir el laboratorio

La [carta epistemológica](docs/EPISTEMIC_CHARTER.md) es el documento normativo del proyecto. Cada conclusión debe
llevar una de tres etiquetas:

| Etiqueta | Significado | Ejemplos |
|---|---|---|
| **OBSERVADO** | Medido directamente, con sus condiciones registradas | Existe un chunk con este hash y esta fecha (`OBS-CORPUS`); un anotador lo juzgó evidencia (`OBS-JUDGED`); nuestro LEX-1 lo puso cuarto (`OBS-LAB`); la respuesta de un motor no mencionó la entidad en 9 de 10 ejecuciones (`OBS-ENGINE`) |
| **INFERIDO** | Una explicación que va más allá de lo observado, siempre con alternativas y con el experimento que las distinguiría | «Una posible brecha de claridad de la evidencia: la condición está lejos de la afirmación» |
| **NO OBSERVABLE** | Nunca se afirma como un hecho | El índice de un motor, sus embeddings, la reescritura de la consulta, los documentos que recuperó realmente, por qué descartó una fuente |

El laboratorio **puede** demostrar que la evidencia existe y de dónde procede, que nuestro recuperador la recupera o no,
que una intervención cambia una métrica de forma reproducible y que existe una brecha de participación pre-registrada.
**No puede** demostrar qué embedding usa un motor, que «un documento no está en ChatGPT» ni que la ausencia de una cita
signifique ausencia de recuperación. Las reglas de lenguaje son explícitas: *«el ranking del motor ha fallado»* está
prohibido; *«existe una brecha de participación de caja negra en las condiciones C1–C6; el mecanismo no se observa»* es
la forma permitida.

La carta también descarta una «puntuación de visibilidad en IA» o cualquier índice agregado: preguntas distintas
reciben métricas distintas, que se publican por separado.

## El dataset (edición pública)

`data/hospitality/v0.3.2/`: una verdad de referencia pequeña, curada a mano, congelada y verificada byte a byte.

| Registros | Cantidad | Notas |
|---|---|---|
| Entidades | 10 | Hoteles de Madrid e Ibiza |
| Documentos | 60 | Seis por hotel: información general, ubicación, habitaciones, servicios, un tema específico y otro tangencial a propósito |
| Chunks | 181 | Una frase por chunk, curada a mano |
| Necesidades de información | 5 | Viaje de negocios junto al recinto ferial, desconexión, escapada romántica, vacaciones en familia, estancia junto al aeropuerto |
| Consultas | 15 | Exactamente tres formulaciones en español por necesidad, mismo contexto y solapamiento comprobado |
| Anotaciones de evidencia | 62 | A nivel de chunk; con tipo, alcance y polaridad |
| Etiquetas de relevancia | 50 | Un juicio de idoneidad a nivel de entidad por cada par (hotel, necesidad) |

**Seudonimización.** En esta edición pública, los nombres de hoteles, grupos hoteleros, personas, direcciones,
restaurantes y URLs se han sustituido por etiquetas neutras (`Hotel Alfa` … `Hotel Lambda`, `Grupo Alfa`,
`https://hotel-alfa.example/`). Es una única sustitución determinista, aplicada una vez; todo lo demás es el dataset
congelado. El manifiesto de hashes y el oráculo de tests fijan los bytes de la edición pública, y los hashes de los
originales privados se conservan como procedencia en `tests/hospitality_baseline.py`.

**Un segundo dominio es privado.** La metodología del laboratorio se está aplicando a un segundo dominio, regulado, con
un corpus capturado más grande. Los datos, las hojas de anotación y los documentos de protocolo de ese piloto no forman
parte de este repositorio; las herramientas genéricas que usa sí están incluidas y probadas con datos sintéticos. Su
primera pasada de anotación la redactó un modelo de lenguaje, por lo que exige una **segunda anotación humana
independiente**, con umbrales de acuerdo (κ ≥ 0,70) fijados antes de medir. No se evaluará la recuperación sobre él
hasta que la supere y se congele.

## Puntos técnicos destacados

| Área | Qué mirar |
|---|---|
| Reproducibilidad | BM25 reproducible bit a bit con orden de suma fijo; desempate determinista; manifiestos SHA-256 para datos y pesos de modelos; un test ejecuta el pipeline sintético con distintos `PYTHONHASHSEED` y exige resultados idénticos |
| Rigor metodológico | Especificación escrita y auditada (dos rondas, 13 criterios) antes del código; auditoría de fugas; pre-registro impuesto en el código, no solo en el texto |
| Métricas honestas | Recall publicado con su techo; la evidencia se cuenta por celdas, no por chunks; 13 casos indefinidos que nunca se convierten en 0 |
| Integridad de datos | Dataset congelado verificado byte a byte; un oráculo de tests independiente que *no* se deriva del manifiesto que comprueba |
| Separación de responsabilidades | Necesidad frente a consulta; evidencia frente a afirmación y ruido; evidencia de chunk frente a idoneidad de entidad; captura frente a recuperación; métricas del laboratorio frente a métricas del motor |
| Tests | 695 tests, unitarios y de regresión, más un pipeline sintético completo de extremo a extremo (24 chunks, 3 consultas, vectores inventados) que recorre cada etapa sin tocar datos reales |
| Pocas dependencias | El núcleo y la recuperación léxica funcionan con la librería estándar más Pydantic; las dependencias de la recuperación densa son opcionales y se fijan en el pre-registro |

## Cómo se planifica y se gobierna el trabajo

- **Especificación antes que código.** Cada fase empieza con una especificación escrita, una lista de decisiones que
  solo puede tomar el propietario y una auditoría. La implementación empieza solo cuando esa puerta se aprueba de forma
  explícita.
- **Registro de decisiones.** Las decisiones del propietario se registran con un identificador y se aplican al pie de la
  letra (por ejemplo, la regla de selección del modelo denso se aplicó exactamente como estaba escrita, aunque una
  lectura más laxa habría sido más cómoda).
- **Auditorías como documentos.** [docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md](docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md)
  y [docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md](docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md) recogen los
  criterios comprobados, los errores encontrados y corregidos, y las ambigüedades que se dejaron abiertas a propósito.
- **Los umbrales nunca se relajan para encajar un resultado.** Un criterio fallido se resuelve revisando los datos o el
  protocolo, no la cifra.
- **Asistido por IA, decidido por personas.** La implementación y la redacción se hicieron con un agente de programación
  con IA (Claude Code) bajo estas reglas escritas; las decisiones metodológicas, las aprobaciones y la anotación humana
  son del propietario. Cuando una IA ha producido un juicio (la primera pasada de anotación del segundo dominio), el
  protocolo exige una verificación humana independiente antes de darlo por bueno.

Los documentos de `docs/` son registros de trabajo fechados y están en inglés (salvo
`METHODOLOGICAL_DIAGNOSTIC_BLACKBOX.md`): algunos describen el estado del momento en que se escribieron (por ejemplo,
las primeras secciones de la carta todavía dicen que la recuperación «no está implementada», y algunos remiten a
documentos privados del segundo dominio). La tabla de [Qué está construido hoy](#qué-está-construido-hoy) es el estado
actual.

## Recorrido de 10 minutos para revisores

1. **Primero, las reglas**: [docs/EPISTEMIC_CHARTER.md](docs/EPISTEMIC_CHARTER.md), secciones 1–7 (dos pipelines, tres
   etiquetas, la brecha de caja negra).
2. **El contrato de recuperación**: [docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md](docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md),
   secciones 8 (recuperadores), 12 (Evidence Recall) y 14 (posición competitiva).
3. **El BM25 de referencia**: [`src/retrieval/lex.py`](src/retrieval/lex.py) y, después, la salvaguarda que rechaza
   ejecuciones no registradas en [`src/retrieval/harness.py`](src/retrieval/harness.py).
4. **La ejecución sintética de extremo a extremo**: [`tests/synthetic_pipeline.py`](tests/synthetic_pipeline.py) y
   [`tests/test_retrieval_integration.py`](tests/test_retrieval_integration.py).
5. **Los datos**: abre `research/index.html` en el navegador, o lee [`data/hospitality/v0.3.2/`](data/hospitality/v0.3.2/)
   junto a su [modelo de datos](docs/data-model.md).
6. **Cómo se auditó el código**: [docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md](docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md),
   secciones B (errores encontrados) y F (auditoría de fugas).

## Inicio rápido

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q                            # 695 tests, unos segundos, sin red

# Las CLI necesitan src en la ruta: export PYTHONPATH=src   (PowerShell: $env:PYTHONPATH="src")
python -m data.integrity verify data/hospitality/v0.3.2   # comprobación byte a byte del dataset congelado
python -m data.report                                      # estadísticas y auditoría de calidad de documentos
python -m research.build --allow-frozen                    # regenera la interfaz de investigación
```

Ningún paso descarga modelos ni llama a un servicio externo. La recuperación densa necesita el extra opcional
`retrieval-dense` y solo se ejecuta dentro de una evaluación pre-registrada.

## Mapa del repositorio

```text
glassbox-ai-search/
├── src/
│   ├── data/        modelos, cargador, manifiesto, integridad, validación, derivación (g, D, S), informe;
│   │                herramientas del segundo dominio (fs_*): reglas, captura, acuerdo, revisión, congelación
│   ├── retrieval/   PRE-1, LEX-1, DEN-1, HYB-1, desempate, métricas, Evidence Recall, posición, casos indefinidos,
│   │                pre-registro, elegibilidad, neutralidad, registros e índice de ejecuciones, entorno
│   ├── research/    generador estático de la interfaz de investigación
│   └── config/      registro de datasets y configuración
├── data/hospitality/v0.3.2/   dataset congelado (edición pública) + dataset.json + MANIFEST.sha256
├── research/        interfaz de investigación generada (abre research/index.html)
├── docs/            carta epistemológica, metodología, modelo de datos, arquitectura, especificación, auditorías
│   └── assets/      diagramas
├── tests/           31 módulos de test (695 tests), incluido un pipeline sintético completo
├── experiments/     reservado para experimentos pre-registrados
└── results/         reservado; las salidas de las ejecuciones no se suben por defecto
```

## Hoja de ruta

| Paso | Contenido | Estado |
|---|---|---|
| 1 | Base de datos y verdad de referencia congelada | ✅ Hecho |
| 2 | Recuperación y ranking controlados: especificación, auditoría, implementación | ✅ Hecho (aún sin ejecutar) |
| 3 | Piloto del segundo dominio: segunda anotación humana, acuerdo (κ), adjudicación, congelación | 🔄 En curso (privado) |
| 4 | Pre-registro y primera ejecución de evaluación (diagnóstico L0–L3 sobre un corpus congelado) | Planificado |
| 5 | Experimentos pre-registrados: cambiar una variable del corpus, volver a medir, comparar con un control | Planificado |
| 6 | Opcional y aparte: un protocolo de observación de motores reales, comparado con el laboratorio solo en condiciones pre-registradas | Especificado como puerta, sin fecha |

## Proyectos relacionados

- **[Agentic SEO Toolkit](https://github.com/seo-as-code/agentic-seo-toolkit)**: un toolkit guiado por especificaciones
  y basado en evidencia para auditorías de SEO, GEO y visibilidad en IA que se puedan auditar.
- **[AI Visibility Benchmark](https://github.com/seo-as-code/ai-visibility-benchmark)**: el lado de la caja negra, un
  protocolo reproducible para medir cómo aparece una marca en las respuestas de motores de IA reales (mención, cita,
  recomendación, exactitud).

Juntos cubren los dos lados: el benchmark observa la caja negra desde fuera; este laboratorio estudia una caja de
cristal desde dentro; ninguno puede hacerse pasar por el otro.

## Autor y licencia

Diseñado y construido por **Emanuel (SEO as Code)**.

Copyright © 2026 Emanuel (SEO as Code). Todos los derechos reservados. El código se publica para su lectura y
evaluación; ver [LICENSE](LICENSE).
