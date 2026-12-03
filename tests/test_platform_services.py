"""Tests de la couche de persistance et des services de la plateforme."""
from __future__ import annotations

import json

import pytest

from istai.database import test_cases as test_repo
from istai.database import user_stories as story_repo
from istai.services import test_case_service as case_service
from istai.services import user_story_service as story_service
from istai.services.requirements import compute_requirements_hash


@pytest.mark.unit
def test_demo_dataset_is_stable_and_complete(platform_db):
    stories = story_repo.list_user_stories(platform_db)
    cases = test_repo.list_test_cases(platform_db)
    assert len(stories) == 6
    assert len(cases) == 30
    assert len({story["id"] for story in stories}) == 6
    assert len({case["id"] for case in cases}) == 30
    for story in stories:
        assert len(test_repo.list_test_cases(platform_db, story_id=story["id"])) == 5
        assert story_repo.list_criteria(platform_db, story["id"]), "critères manquants"
        assert story_repo.list_rules(platform_db, story["id"]), "règles métier manquantes"


@pytest.mark.unit
def test_every_seeded_case_respects_mandatory_fields(platform_db):
    for case in test_repo.list_test_cases(platform_db):
        assert case["objective"].strip()
        assert case["expected_result"].strip()
        assert case["steps"], f"{case['id']} sans étapes"
        assert case["test_type"] in {"positive", "negative"}
        assert case["technique"].strip()
        assert case["acceptance_criterion"].startswith("AC-")
        assert case["suites"], f"{case['id']} sans suite"


@pytest.mark.unit
def test_seed_is_idempotent_and_preserves_human_validation(platform_db):
    from istai.database.seed import ensure_seeded

    case_service.set_status(platform_db, "TC-US01-001", "rejected", "Refusé pour la démonstration")
    platform_db.commit()
    ensure_seeded(platform_db)
    platform_db.commit()
    assert len(test_repo.list_test_cases(platform_db)) == 30
    assert test_repo.get_test_case(platform_db, "TC-US01-001")["status"] == "rejected"


@pytest.mark.unit
def test_requirements_hash_changes_when_criteria_change():
    story = {"id": "US-01", "title": "T", "description": "D"}
    first = compute_requirements_hash(
        story, [{"code": "AC-01", "description": "a"}], [{"code": "RG-01", "description": "r"}]
    )
    second = compute_requirements_hash(
        story, [{"code": "AC-01", "description": "modifié"}], [{"code": "RG-01", "description": "r"}]
    )
    assert first != second


@pytest.mark.unit
def test_updating_a_story_flags_regeneration(platform_db):
    story = story_service.get_story(platform_db, "US-03")
    changed = story_service.update_story(
        platform_db,
        "US-03",
        story["title"],
        story["description"],
        story["priority"],
        [{"code": "AC-01", "description": "Nouvelle règle de validation du titre."}],
        [{"code": "RG-01", "description": "Les espaces sont supprimés."}],
    )
    platform_db.commit()
    assert changed is True
    assert story_repo.get_user_story(platform_db, "US-03")["needs_regeneration"] == 1


@pytest.mark.unit
def test_creating_a_story_requires_criteria(platform_db):
    with pytest.raises(story_service.ValidationError):
        story_service.create_story(platform_db, "Titre", "Description", "high", [], [])


@pytest.mark.unit
def test_human_validation_workflow(platform_db):
    case_id = "TC-US02-003"
    assert test_repo.get_test_case(platform_db, case_id)["status"] == "rejected"

    case_service.set_status(platform_db, case_id, "validated", "Relecture acceptée")
    platform_db.commit()
    case = test_repo.get_test_case(platform_db, case_id)
    assert case["status"] == "validated"
    assert case["validation_comment"] == "Relecture acceptée"
    assert case["validated_at"] is not None

    case_service.set_status(platform_db, case_id, "generated", "")
    platform_db.commit()
    assert test_repo.get_test_case(platform_db, case_id)["validated_at"] is None


@pytest.mark.unit
def test_set_status_rejects_unknown_status(platform_db):
    with pytest.raises(case_service.TestCaseValidationError):
        case_service.set_status(platform_db, "TC-US01-001", "supprime")


@pytest.mark.unit
def test_update_case_rejects_unknown_automation_id(platform_db):
    case = test_repo.get_test_case(platform_db, "TC-US01-001")
    with pytest.raises(case_service.TestCaseValidationError):
        case_service.update_case(
            platform_db, "TC-US01-001", {**case, "automation_id": "SCENARIO_INEXISTANT"}
        )


@pytest.mark.unit
def test_update_case_requires_steps(platform_db):
    case = test_repo.get_test_case(platform_db, "TC-US01-001")
    with pytest.raises(case_service.TestCaseValidationError):
        case_service.update_case(platform_db, "TC-US01-001", {**case, "steps": []})


@pytest.mark.unit
def test_exports_json_and_csv_contain_mandatory_fields(platform_db):
    expected = set(case_service.EXPORT_FIELDS)
    payload = json.loads(case_service.export_json(platform_db))
    assert len(payload) == 30
    assert set(payload[0]) == expected

    csv_text = case_service.export_csv(platform_db)
    header = csv_text.splitlines()[0].split(",")
    assert set(header) == expected
    assert len(csv_text.splitlines()) == 31


@pytest.mark.unit
def test_exports_can_be_filtered_by_story(platform_db):
    payload = json.loads(case_service.export_json(platform_db, story_id="US-04"))
    assert len(payload) == 5
    assert {case["user_story_id"] for case in payload} == {"US-04"}
