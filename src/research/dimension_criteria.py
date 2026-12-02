"""Machine-readable form of the "Evidence criteria" table in
docs/methodology.md.

This is a **presentation-layer promotion of existing, already-agreed
methodology text**, not a new dataset field and not new semantic
content — every string below is a Spanish rendering of the criteria
table added to docs/methodology.md in dataset v0.3.0/v0.3.1 (that
table itself stays in English, as engineering documentation; this
module exists only to drive the Spanish-language Research Interface —
see "hazlo en español de España"). If this ever drifts from
docs/methodology.md, methodology.md is the source of truth — update
this file to match, not the other way round.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DimensionCriteria:
    #: Individual checkable criteria for this dimension, split out so
    #: they can render as a bullet list (a "child" level under the
    #: dimension) — this is what stands in for the worked example's
    #: nested hierarchy (e.g. quiet_environment → location, acoustic
    #: conditions, secluded areas) without inventing a new data model.
    criteria: tuple[str, ...]
    #: Whether this criteria text was given verbatim in the brief that
    #: introduced the evidence layer, or added by the implementing
    #: engineer to cover a dimension the brief didn't spell out.
    source: str  # "given_in_brief" | "engineer_extension"


#: (information_need_id, dimension) -> DimensionCriteria. Keys are
#: exactly the observable dimensions in data.validation.DIMENSIONS_BY_NEED
#: — this module does not define its own dimension vocabulary.
DIMENSION_CRITERIA: dict[tuple[str, str], DimensionCriteria] = {
    ("IN_001", "IFEMA_proximity"): DimensionCriteria(
        ("Distancia, ubicación o relación de transporte explícita con IFEMA",), "given_in_brief"
    ),
    ("IN_001", "meeting_facilities"): DimensionCriteria(
        ("Instalaciones explícitas de reuniones/eventos/congresos",), "given_in_brief"
    ),
    ("IN_001", "quiet_room"): DimensionCriteria(
        ("Afirmación explícita sobre el silencio, insonorización o condiciones acústicas de la habitación",),
        "engineer_extension",
    ),
    ("IN_001", "airport_access"): DimensionCriteria(
        ("Distancia, ubicación o relación de transporte explícita con un aeropuerto",), "engineer_extension"
    ),
    ("IN_002", "quiet_environment"): DimensionCriteria(
        (
            "Ubicación rural o apartada explícita",
            "Distancia explícita respecto a la vida nocturna",
            "Zona o entorno tranquilo explícito",
            "Condiciones acústicas/de ruido explícitas",
        ),
        "given_in_brief",
    ),
    ("IN_002", "wellness"): DimensionCriteria(
        (
            "Instalación de spa explícita",
            "Tratamiento de bienestar explícito",
            "Actividad de yoga explícita",
            "Actividad de meditación explícita",
        ),
        "given_in_brief",
    ),
    ("IN_002", "adults_oriented"): DimensionCriteria(
        ("Afirmación explícita de solo adultos o restricción de edad",), "given_in_brief"
    ),
    ("IN_003", "privacy"): DimensionCriteria(
        ("Afirmación explícita de privacidad, discreción, aislamiento o acceso restringido a una zona/habitación",),
        "engineer_extension",
    ),
    ("IN_003", "design"): DimensionCriteria(
        ("Diseñador/arquitecto nombrado explícitamente, o descripción explícita de un diseño interior/arquitectónico distintivo",),
        "engineer_extension",
    ),
    ("IN_003", "beachfront_or_scenic"): DimensionCriteria(
        ("Ubicación explícita en primera línea de playa, frente al mar, o con vistas escénicas",), "engineer_extension"
    ),
    ("IN_004", "kids_club"): DimensionCriteria(
        ("Club infantil explícito o programa supervisado de actividades para niños",), "engineer_extension"
    ),
    ("IN_004", "pool"): DimensionCriteria(
        ("Instalación de piscina explícita (incluyendo horarios/normas de acceso específicos)",), "engineer_extension"
    ),
    ("IN_004", "room_size"): DimensionCriteria(
        ("Capacidad de habitación explícita (número de huéspedes) o categoría que dé cabida a un grupo familiar",),
        "engineer_extension",
    ),
    ("IN_004", "safety"): DimensionCriteria(
        ("Instalación o política de seguridad explícita (p. ej. zona supervisada, horarios de acceso)",),
        "engineer_extension",
    ),
    ("IN_005", "airport_proximity"): DimensionCriteria(
        ("Distancia/ubicación/relación de transporte explícita con un aeropuerto",), "given_in_brief"
    ),
    ("IN_005", "shuttle_or_transfer"): DimensionCriteria(
        ("Servicio de shuttle, traslado o coordinación de transporte mencionado explícitamente",), "engineer_extension"
    ),
}

#: Per-need, the "desired outcome" dimensions — the ones NOT in
#: DIMENSIONS_BY_NEED — are never directly observable and therefore
#: have no criteria entry above. This is intentional (see
#: docs/methodology.md, "Evidence must be observable"), not a gap.
