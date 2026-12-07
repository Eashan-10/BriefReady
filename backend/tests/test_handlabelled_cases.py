import json
from pathlib import Path

import pytest

from app.rules import analyse_request
from app.schemas import ProjectType

FIXTURE = Path(__file__).parent / "fixtures" / "handlabelled_requests.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_handlabelled_request_expectations(case):
    project_type, items, _ = analyse_request(case["text"], ProjectType(case["type"]))
    assert project_type.value == case["type"]
    for expected in case["checks"]:
        matches = [item for item in items if
                   (not expected.get("label_contains") or expected["label_contains"].casefold() in item.label.casefold()) and
                   (not expected.get("key") or item.key == expected["key"]) and
                   (not expected.get("kind") or item.kind == expected["kind"])]
        assert matches, f"{case['id']}: expected an item matching {expected}"
        assert any(item.status.value == expected["status"] for item in matches), (
            f"{case['id']}: expected {expected['status']} for {expected}, got {[item.status.value for item in matches]}"
        )
        if expected.get("flag"):
            assert any(any(flag.type == expected["flag"] for flag in item.flags) for item in matches), (
                f"{case['id']}: expected a {expected['flag']} flag for {expected}"
            )
