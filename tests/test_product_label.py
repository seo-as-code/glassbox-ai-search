"""IP-4: ``product_label`` (Financial Services 12.2, D-13).

Required **iff** ``evidence_scope = product`` and absent otherwise; two labels are the same product iff their normalised forms
are equal, with the normalisation of FS 12.2 ("case, accents, punctuation and repeated whitespace ignored, exactly as in
24.9.1") and no alternative. The rule is active only for datasets declaring ``entity_level_relevance = derived``.
"""
from __future__ import annotations

import pytest

from data.derivation import normalise_product_label, product_label_issues
from data.loader import load_dataset
from data.manifest import DatasetManifest, ValidationProfile
from data.models import EvidenceAnnotation
from data.textnorm import pre1_tokens
from data.validation import _entity_tokens, validate_dataset
from tests.retrieval_support import ann, world

LABELS = [
    "Cuenta Online", "cuenta   ONLINE", "Cuénta-Online", "«Cuenta Online»", "Cuenta Nómina", "NOVA Direct", "NOVA.",
    "Hipoteca 100 % fija", "Hipoteca 2,5 %", "Naranja—Plus", "Ñandú", "ﬁnanciación", "straße", "", "   ", "€ % ()",
]


def test_pre1_equals_entity_tokens_exactly_on_a_fixed_fixture() -> None:
    """Specification 8.2 (test requirement): PRE-1 gives exactly the tokens of ``data.validation._entity_tokens``."""
    for text in LABELS + ["Hotel Alpha, S.A.", "IFEMA 2026: ¿abierto?", "O'Brien & Sons", "mañana"]:
        assert pre1_tokens(text) == _entity_tokens(text), text


def test_the_two_definitions_are_distinct_functions() -> None:
    assert pre1_tokens is not _entity_tokens  # a separate definition, kept equal by the test above


@pytest.mark.parametrize(
    ("a", "b"),
    [("Cuenta Online", "cuenta   ONLINE"), ("Cuenta Online", "Cuénta-Online"), ("Cuenta Online", "«Cuenta Online»"),
     ("Hipoteca 2,5 %", "hipoteca 2 5")],
)
def test_labels_that_differ_only_in_case_accents_punctuation_or_whitespace_are_the_same_product(a: str, b: str) -> None:
    assert normalise_product_label(a) == normalise_product_label(b)


@pytest.mark.parametrize(("a", "b"), [("Cuenta Online", "Cuenta Nómina"), ("Cuenta Online", "Cuenta Online Plus"),
                                      ("Hipoteca 2,5 %", "Hipoteca 25 %")])
def test_different_labels_are_different_products(a: str, b: str) -> None:
    assert normalise_product_label(a) != normalise_product_label(b)


def test_normalisation_is_deterministic_and_a_tuple_of_tokens() -> None:
    assert normalise_product_label("Cuenta Online") == ("cuenta", "online")
    assert normalise_product_label("Cuenta Online") == normalise_product_label("Cuenta Online")
    assert normalise_product_label("€ %") == ()


def test_the_model_accepts_an_optional_label_and_frozen_baseline_has_none() -> None:
    a = ann("A1", "cE1", evidence_scope="product", product_label="Cuenta Online")
    assert a.product_label == "Cuenta Online"
    assert ann("A2", "cE1").product_label is None
    assert isinstance(a, EvidenceAnnotation)
    assert all(x.product_label is None for x in load_dataset().evidence_annotations)


def test_issues_require_a_label_iff_the_scope_is_product() -> None:
    ds, _ = world([
        ann("A1", "cE1", evidence_scope="product"),                                     # missing
        ann("A2", "cE1b", evidence_scope="product", product_label="Cuenta Online"),     # fine
        ann("A3", "cE2", evidence_scope="property", product_label="Cuenta Online"),     # forbidden
        ann("A4", "cP", evidence_scope="product", product_label="€ %", subject_entity_id="E1"),  # no comparable token
        ann("A5", "cR", evidence_scope="sector", evidence_polarity="typical"),          # fine, no label
    ])
    problems = dict(product_label_issues(ds))
    assert set(problems) == {"A1", "A3", "A4"}
    assert "requires product_label" in problems["A1"]
    assert "must be absent" in problems["A3"]
    assert "no comparable token" in problems["A4"]


def _manifest(derived: bool) -> DatasetManifest:
    return DatasetManifest(
        dataset_id="t", version="0.0.1", domain="t", description="d", status="draft", language="es",
        chunking_policy="condition_complete",
        entity_level_relevance="derived" if derived else "stored",
        validation=ValidationProfile(min_entities=0, min_information_needs=0, min_documents_per_entity=0,
                                     min_distinct_themes_per_entity=0, min_entities_with_distributed_evidence_share=0.0),
    )


def _rules(ds, derived: bool) -> list[str]:
    return [i.rule for i in validate_dataset(ds, _manifest(derived)) if i.rule == "product_label"]


def test_the_validation_rule_is_active_only_for_datasets_with_derived_relevance() -> None:
    ds, _ = world([ann("A1", "cE1", evidence_scope="product")])
    assert _rules(ds, derived=True) == ["product_label"]
    assert _rules(ds, derived=False) == []


def test_a_valid_product_annotation_passes_the_validation_rule() -> None:
    ds, _ = world([ann("A1", "cE1", evidence_scope="product", product_label="Cuenta Online")])
    assert _rules(ds, derived=True) == []


def test_the_frozen_baseline_still_validates_with_zero_issues() -> None:
    assert validate_dataset(load_dataset()) == []
