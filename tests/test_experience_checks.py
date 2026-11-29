from app.workbench.demo import cafe_candidate
from app.workbench.experience_checks import experience_checks
from app.workbench.models import Project


def cafe_project() -> Project:
    project = Project(name="Experience check fixture")
    data = {**project.model_dump(mode="json"), **cafe_candidate(project)["patch"]}
    data["profile_snapshot"] = {
        "height_mm": 1720, "sitting_height_mm": 900,
        "hip_width_mm": 380, "posture": "upright",
    }
    return Project.model_validate(data)


def test_experience_checks_never_claim_load_pass_without_engineering_evidence():
    results = {item["key"]: item for item in experience_checks(cafe_project())}
    assert set(results) == {"collision", "load", "comfort"}
    assert results["load"]["status"] == "pending"
    assert "不能给出受力结论" in results["load"]["summary"]
    assert results["comfort"]["status"] in {"pass", "fail"}


def test_comfort_check_is_pending_when_body_profile_is_missing():
    project = cafe_project().model_copy(update={"profile_snapshot": None})
    result = next(item for item in experience_checks(project) if item["key"] == "comfort")
    assert result["status"] == "pending"
    assert result["suggestions"]
