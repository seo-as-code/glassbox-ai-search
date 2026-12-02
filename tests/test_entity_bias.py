"""Entity-mention detection (specification 24.9, methodology "Entity-mention detection").

The previous rule was ``entity_name.lower() in query.lower()``: with an entity
called "NOVA" it flagged any query containing "novedades". Matching is now by
whole tokens over name, public_name and aliases.
"""
from __future__ import annotations

import pytest

from data.loader import Dataset, load_dataset
from data.manifest import DatasetManifest, ValidationProfile
from data.models import Entity, Query
from data.validation import find_entity_mentions, validate_dataset


@pytest.mark.parametrize(
    "text",
    [
        "Quiero abrir una cuenta en NOVA",
        "NOVA",
        "nova",  # case-insensitive
        "Quiero una cuenta en NOVA.",  # trailing punctuation
        'La cuenta de "NOVA" es gratis',  # quotes
        "¿Qué ofrece NOVA?",
        "Cuenta (NOVA) sin comisiones",
        "NOVA, Openweb y otros",
        "mi cuenta en NOVA Direct",  # the name is a whole token inside the longer one
        "NOVA-Direct",  # hyphen is a separator
    ],
)
def test_nova_is_detected_as_a_whole_token(text: str) -> None:
    assert find_entity_mentions(text, ["NOVA"]) == ["NOVA"]


def test_apostrophes_are_separators() -> None:
    assert find_entity_mentions("ACME's account", ["ACME"]) == ["ACME"]


@pytest.mark.parametrize(
    "text",
    [
        "requisitos hipoteca novedades",
        "novedades mínimos para una hipoteca",
        "Ingreso de nómina",
        "estoy ahorrando para una vivienda",
        "marketing bancario",
        "dinero en la cuenta",
        "",
    ],
)
def test_nova_is_not_detected_inside_longer_words(text: str) -> None:
    assert find_entity_mentions(text, ["NOVA"]) == []


def test_the_old_substring_rule_was_wrong() -> None:
    """Documents the defect that motivated the change."""
    assert "nov" in "requisitos hipoteca novedades".lower()  # old rule: false positive
    assert find_entity_mentions("requisitos hipoteca novedades", ["NOVA"]) == []


@pytest.mark.parametrize(
    "text",
    [
        "Banco Toledo",
        "banco toledo",
        "BANCO TOLEDO",
        "Banco   Toledo",  # repeated whitespace
        "Banco-Toledo",
        "¿Y el Banco Toledo?",
        "banco, toledo",  # punctuation between tokens is still a separator
    ],
)
def test_multi_word_names_match_as_contiguous_token_runs(text: str) -> None:
    assert find_entity_mentions(text, ["Banco Toledo"]) != []


@pytest.mark.parametrize("text", ["el banco más antiguo de toledo", "banco de toledo"])
def test_multi_word_names_do_not_match_when_the_run_is_interrupted(text: str) -> None:
    assert find_entity_mentions(text, ["Banco Toledo"]) == []


def test_matching_is_accent_insensitive() -> None:
    assert find_entity_mentions("cuenta en webalía", ["Webalia"]) == ["Webalia"]
    assert find_entity_mentions("cuenta en Webalia", ["Webalía"]) == ["Webalía"]


def test_a_partial_mention_is_detected_only_if_it_is_a_listed_alias() -> None:
    """Documented limitation: variants must be declared as aliases."""
    assert find_entity_mentions("cuenta en Open Web", ["Openweb"]) == []
    assert find_entity_mentions("cuenta en Open Web", ["Openweb", "Open Web"]) == ["Open Web"]
    assert find_entity_mentions("cuenta en NOVA Direct", ["NOVA Direct"]) == ["NOVA Direct"]


def test_a_name_that_is_also_an_ordinary_word_is_flagged_for_human_review() -> None:
    """'Toledo' is also a city: the check flags it (the safe direction)."""
    assert find_entity_mentions("hoteles en Toledo", ["Toledo"]) == ["Toledo"]


# --- through validate_dataset ----------------------------------------------------


def _dataset(queries: list[str], entities: list[Entity]) -> Dataset:
    return Dataset(
        entities=entities, documents=[], chunks=[], information_needs=[],
        queries=[Query(id=f"Q_{i:03d}", information_need_id="IN_101", text=t, language="es", context="c")
                 for i, t in enumerate(queries, start=1)],
        relevance_labels=[], evidence_annotations=[],
    )


def _manifest() -> DatasetManifest:
    return DatasetManifest(
        dataset_id="t", version="0.0.1", domain="t", description="d", status="draft", language="es",
        chunking_policy="condition_complete",
        validation=ValidationProfile(min_entities=0, min_information_needs=0, min_documents_per_entity=0,
                                     min_distinct_themes_per_entity=0,
                                     min_entities_with_distributed_evidence_share=0.0),
    )


def _bias_issues(queries: list[str], entities: list[Entity]) -> list[str]:
    return [i.message for i in validate_dataset(_dataset(queries, entities), _manifest()) if i.rule == "query_no_entity_bias"]


def test_validation_accepts_novedades_and_flags_ing() -> None:
    ing = Entity(id="WEB_008", name="NOVA", category="bank", location="España")
    assert _bias_issues(["requisitos hipoteca novedades"], [ing]) == []
    flagged = _bias_issues(["¿Qué ofrece NOVA?"], [ing])
    assert len(flagged) == 1 and "WEB_008" in flagged[0]


def test_validation_uses_public_name_and_aliases() -> None:
    ent = Entity(id="WEB_009", name="Openweb", category="bank", location="España",
                 public_name="Open Web España", aliases=["Open Web"])
    assert _bias_issues(["cuenta en Open Web"], [ent]) != []  # via alias
    assert _bias_issues(["cuenta en Open Web España"], [ent]) != []  # via public_name
    bare = Entity(id="WEB_009", name="Openweb", category="bank", location="España")
    assert _bias_issues(["cuenta en Open Web"], [bare]) == []  # undeclared variant: documented limitation


def test_entity_variants_default_to_empty() -> None:
    ent = Entity(id="WEB_001", name="ACME", category="bank", location="España")
    assert ent.public_name is None and ent.aliases == []


def test_the_frozen_baseline_is_unaffected_by_the_new_rule() -> None:
    ds = load_dataset()
    assert [i for i in validate_dataset(ds) if i.rule == "query_no_entity_bias"] == []
    assert validate_dataset(ds) == []
