# Changelog

## 0.1.0 — 2026-12-02 (first public release)

- First public edition of the lab, extracted from a private research project. Hotel names, hotel groups, people,
  street addresses, restaurant names and URLs are pseudonymised (`Hotel Alfa` … `Hotel Lambda`); data of the private
  second-domain pilot is not included.
- Data foundation: data model (entity, document, chunk, information need, query, evidence annotation, relevance label)
  and ground-truth layer (evidence typing, scope, polarity and strength; coverage classification; derived relevance).
- Frozen dataset `data/hospitality/v0.3.2/` (10 entities, 60 documents, 181 chunks, 5 information needs, 15 queries,
  62 evidence annotations, 50 relevance labels) with a byte-level hash manifest and an independent test oracle.
- Controlled retrieval, specified and audited before implementation: `PRE-1`, `LEX-1` (BM25), `DEN-1` (dense) and
  `HYB-1` (reciprocal rank fusion) with a deterministic tie-break; metrics with explicit undefined cases.
- Guards: pre-registration record, corpus eligibility, entity neutrality, write-once run records and environment
  policy. Generic second-domain tooling (provenance-first capture, annotation agreement, freeze gates).
- Static research interface, methodology documents and epistemic charter. 695 tests; CI on Linux and Windows.
- No evaluation has been run yet: it is blocked by design until a pre-registration record is written.
- Same-day documentation updates: Spanish README as default (`README.md`, English in `README.en.md`), static
  test-count badge removed (the CI badge shows the status) and methodology document titles renamed to the published
  project name.

## 0.1.0 — 2026-12-02 (primera publicación)

- Primera edición pública del laboratorio, extraída de un proyecto de investigación privado. Los nombres de hoteles,
  grupos hoteleros, personas, direcciones, restaurantes y URLs están seudonimizados (`Hotel Alfa` … `Hotel Lambda`);
  los datos del piloto privado del segundo dominio no se incluyen.
- Base de datos: modelo de datos (entidad, documento, chunk, necesidad de información, consulta, anotación de
  evidencia, etiqueta de relevancia) y capa de verdad de referencia (tipo, alcance, polaridad y fuerza de la evidencia;
  clasificación de cobertura; relevancia derivada).
- Dataset congelado `data/hospitality/v0.3.2/` (10 entidades, 60 documentos, 181 chunks, 5 necesidades de información,
  15 consultas, 62 anotaciones de evidencia, 50 etiquetas de relevancia) con manifiesto de hashes byte a byte y un
  oráculo de test independiente.
- Recuperación controlada, especificada y auditada antes de implementarse: `PRE-1`, `LEX-1` (BM25), `DEN-1` (densa) y
  `HYB-1` (fusión por rango recíproco) con desempate determinista; métricas con casos indefinidos explícitos.
- Salvaguardas: registro de pre-registro, elegibilidad del corpus, neutralidad de entidades, registros de ejecución de
  escritura única y política de entorno. Herramientas genéricas para un segundo dominio (captura con procedencia,
  acuerdo entre anotadores, puertas de congelación).
- Interfaz de investigación estática, documentos de metodología y carta epistemológica. 695 tests; CI en Linux y
  Windows.
- Todavía no se ha ejecutado ninguna evaluación: está bloqueada por diseño hasta que exista un registro de
  pre-registro.
- Actualizaciones de documentación del mismo día: README en español por defecto (`README.md`, inglés en
  `README.en.md`), eliminado el badge fijo con el número de tests (el badge de CI muestra el estado) y títulos de los
  documentos de metodología con el nombre publicado del proyecto.
