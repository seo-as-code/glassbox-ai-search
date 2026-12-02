"""Independent oracle for the FROZEN Hospitality v0.3.2 baseline (public edition).

The constants are copied, verbatim, from the frozen baseline — the validation
thresholds of ``src/data/validation.py`` and the sha256 of each dataset file. It
is deliberately NOT derived from ``data/hospitality/v0.3.2/dataset.json`` or
``MANIFEST.sha256``: a test that compares the manifest against itself proves
nothing. If a test built on this module fails, either the frozen dataset
changed (which is forbidden) or the manifest-driven validation stopped
behaving like v0.3.2 — both are reasons to stop and investigate, never to
update the expected values here.

Public edition. The repository is published with a pseudonymised copy of the
frozen files (hotel names, hotel groups, people, street addresses, restaurant
names and URLs replaced by neutral labels; one deterministic substitution, applied
once). The hashes below pin the bytes of that public edition. The hashes of the
original private files are kept in ``PRIVATE_ORIGINAL_SHA256`` for provenance:
the two files that the substitution did not touch (information needs and
queries) are identical in both.
"""
from __future__ import annotations

from pathlib import Path

BASELINE_DIR = Path(__file__).resolve().parents[1] / "data" / "hospitality" / "v0.3.2"
BASELINE_REF = "hospitality_es_hotels@0.3.2"

DIMENSIONS_BY_NEED: dict[str, set[str]] = {
    "IN_001": {"IFEMA_proximity", "meeting_facilities", "quiet_room", "airport_access"},
    "IN_002": {"quiet_environment", "wellness", "adults_oriented"},
    "IN_003": {"privacy", "design", "beachfront_or_scenic"},
    "IN_004": {"kids_club", "pool", "room_size", "safety"},
    "IN_005": {"airport_proximity", "shuttle_or_transfer"},
}

TANGENTIAL_THEMES = {"dining", "local_attractions", "hotel_history", "brand_identity"}

THRESHOLDS = {
    "min_entities": 10,
    "min_information_needs": 5,
    "min_queries_per_need": 3,
    "exact_queries_per_need": 3,
    "required_query_language": "es",
    "min_documents_per_entity": 5,
    "min_distinct_themes_per_entity": 5,
    "min_chunks_per_document": 3,
    "min_dimensions_per_need": 3,
    "min_entities_with_relevance_per_need": 5,
    "min_meaningful_entities_per_need": 3,
    "min_partial_entities_per_need": 2,
    "max_single_document_chunk_share": 0.5,
    "min_entities_with_distributed_evidence_share": 0.5,
    "max_query_token_jaccard_within_need": 0.6,
}

#: sha256 of the eight files of the public edition (seven dataset files plus the manifest file).
SHA256: dict[str, str] = {
    "chunks/chunks.jsonl": "64f2f3921ea5b46b2c46d03b879ab264104687b81010e8ea47c0f289ba2eda38",
    "documents/documents.jsonl": "664bd51bfd0b9109d35f30c71f2f9263503821d3678294c9273ec29c40f8195e",
    "entities/entities.jsonl": "14ddf839b55fed4655b9306d569fc8de285f1b700437248ef7c290c2fc553e38",
    "evidence_annotations/evidence_annotations.jsonl": "dbd34ed393967ad2b490c2b2beeba67f87a5e021acbd26b481f95d51cc30f576",
    "information_needs/information_needs.jsonl": "ae1d4981bb1f7dd94dc00f899ab9db2898bd7b3b17ad920a84af92b314021a1b",
    "queries/queries.jsonl": "43abd6920174a0d11aaab64ec47a1c65f0781417e5ed722a03863eee59fcb666",
    "relevance_labels/relevance_labels.jsonl": "d391846da85e8723da2e853c6f9fac53d031b9ce90d6107c2541abc0e4dbd638",
    "dataset.json": "6e23e7098bd69faed8bf2a18f2e9baae8cc7976c03edf0fc3b0f66203b767e82",
}

#: sha256 of the original private files of the frozen baseline (provenance only).
PRIVATE_ORIGINAL_SHA256: dict[str, str] = {
    "chunks/chunks.jsonl": "d57737cd003bf1debe2e7243a982bab90c425a7d24dc8df7cb95c38be5ceb85d",
    "documents/documents.jsonl": "76f00fb8fb49038dbbec191433e2d14702ad634cad282c818ab212e7c858da68",
    "entities/entities.jsonl": "4150670ab78b3beaab6f03a46b9f4154832e3b77555660fc0296ad78d5eef3a5",
    "evidence_annotations/evidence_annotations.jsonl": "aa4efb4ba6ad585413733dd2c0044aad2d993c1ad6f544a9340e4b9841db817a",
    "information_needs/information_needs.jsonl": "ae1d4981bb1f7dd94dc00f899ab9db2898bd7b3b17ad920a84af92b314021a1b",
    "queries/queries.jsonl": "43abd6920174a0d11aaab64ec47a1c65f0781417e5ed722a03863eee59fcb666",
    "relevance_labels/relevance_labels.jsonl": "780dfa23f17db6ced1bbcf52c44800e809dbd75508a378a0fd6213dc859bb350",
    "dataset.json": "fb73d0b46c91678b60bdcc8f779efd411f15e052e9d8eebe99a25537853a6877",
}

#: Record counts of the frozen dataset.
COUNTS = {"entities": 10, "documents": 60, "chunks": 181, "information_needs": 5, "queries": 15,
          "relevance_labels": 50, "evidence_annotations": 62}
