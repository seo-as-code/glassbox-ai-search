"""Dataset registry and manifest model.

The public repository ships one dataset (the frozen Hospitality baseline); the registry
itself is generic and discovers every ``data/<domain>/v<version>/dataset.json``.
"""
from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from config.settings import DATASETS_ROOT, discover_dataset_dirs, settings_for
from data.loader import load_dataset
from data.manifest import DEFAULT_ID_PATTERNS, DatasetManifest, load_manifest
from research.build import default_site_dir, main as build_main, render_chooser

HOSPITALITY_REF = "hospitality_es_hotels@0.3.2"


def _manifest(**overrides) -> dict:
    base = {
        "dataset_id": "example_domain",
        "version": "1.2.3",
        "domain": "example_domain",
        "description": "d",
        "status": "draft",
        "language": "es",
        "chunking_policy": "condition_complete",
    }
    base.update(overrides)
    return base


def test_manifest_accepts_a_minimal_draft_and_exposes_a_canonical_ref() -> None:
    m = DatasetManifest.model_validate(_manifest())
    assert m.ref == "example_domain@1.2.3"
    assert m.relative_dir == "example_domain/v1.2.3"
    assert m.id_patterns == DEFAULT_ID_PATTERNS
    assert m.validation.min_entities == 10


@pytest.mark.parametrize(
    "bad",
    [
        {"dataset_id": "Bad-Id"},
        {"version": "v1"},
        {"status": "released"},
        {"chunking_policy": "paragraph"},
        {"unexpected_field": 1},
        {"id_patterns": {"entity": "("}},
        {"id_patterns": {"entity": "^E_\\d+$"}},  # incomplete: other record types missing
    ],
)
def test_manifest_rejects_invalid_definitions(bad: dict) -> None:
    with pytest.raises(ValidationError):
        DatasetManifest.model_validate(_manifest(**bad))


def test_registry_discovers_the_published_dataset_with_an_unambiguous_ref() -> None:
    # The second-domain pilot dataset is private and not part of the public repository.
    dirs = discover_dataset_dirs()
    assert set(dirs) == {HOSPITALITY_REF}
    assert dirs[HOSPITALITY_REF] == DATASETS_ROOT / "hospitality" / "v0.3.2"


def test_every_registered_dataset_lives_where_its_manifest_says() -> None:
    for ref, directory in discover_dataset_dirs().items():
        manifest = load_manifest(directory / "dataset.json")
        assert manifest.ref == ref
        assert directory == DATASETS_ROOT / manifest.relative_dir


def test_unknown_dataset_is_rejected() -> None:
    with pytest.raises(KeyError):
        settings_for("nope@0.0.1")


def test_load_dataset_requires_a_manifest(tmp_path) -> None:
    from config.settings import Settings

    with pytest.raises(FileNotFoundError):
        load_dataset(Settings(data_dir=tmp_path))


def test_site_directories_are_versioned_per_dataset() -> None:
    hosp = load_manifest(DATASETS_ROOT / "hospitality" / "v0.3.2" / "dataset.json")
    assert default_site_dir(hosp).name == "hospitality-v0.3.2"
    assert default_site_dir(hosp).is_dir()  # the frozen snapshot is committed


def test_chooser_lists_the_dataset_and_marks_the_frozen_one() -> None:
    html = render_chooser()
    assert HOSPITALITY_REF in html
    assert "CONGELADO" in html
    assert "hospitality-v0.3.2/index.html" in html


def test_build_refuses_to_overwrite_the_frozen_snapshot(capsys) -> None:
    assert build_main(["--dataset", HOSPITALITY_REF]) == 1
    assert "CONGELADO" in capsys.readouterr().out
