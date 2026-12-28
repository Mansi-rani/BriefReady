from fastapi.testclient import TestClient
from types import SimpleNamespace
import pytest

from app import main
from app.config import Settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_local_extraction(monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(extraction_mode="local"))


def test_health_and_example():
    assert client.get("/health").status_code == 200
    example = client.get("/example").json()
    assert example["engine"] == "local"
    assert example["analysis"]["readiness"] == {
        "confirmed": 2, "total": 7, "unclear": 2, "missing": 3, "percentage": 28.6}


def test_analyse_preserves_source_and_returns_structured_fields():
    text = "  We need a bakery website with online ordering.\nLaunch in two weeks.  "
    response = client.post("/analyse", json={"client_text": text, "project_type": "web"})
    assert response.status_code == 200
    data = response.json()
    assert data["client_text"] == text
    assert data["analysis"]["readiness"]["confirmed"] == 3
    assert all(evidence["quote"] in text for field in data["analysis"]["confirmed"] for evidence in field["evidence"])


def test_reply_and_reviewed_fields():
    response = client.post("/analyse", json={"client_text": "We need a website. Launch in two weeks; launch in two months.",
        "reply_text": "Launch in three weeks.", "reviewed_fields": {"budget": "$5,000"}})
    assert response.status_code == 200
    confirmed = {item["field"]: item for item in response.json()["analysis"]["confirmed"]}
    assert any(entry["source"] == "reply" for entry in confirmed["launch_date"]["evidence"])
    assert any(entry["source"] == "client" and not entry["active"] for entry in confirmed["launch_date"]["evidence"])
    unclear = {item["field"]: item for item in response.json()["analysis"]["unclear"]}
    assert unclear["budget"]["reviewed"] and unclear["budget"]["verification"] == "unsupported"


def test_invalid_inputs():
    for payload in ({"client_text": " "}, {"client_text": "x", "project_type": "unknown"},
                    {"client_text": "x", "reviewed_fields": {"platform": "iOS"}},
                    {"client_text": "x", "reviewed_fields": {"budget": "x" * 501}}):
        assert client.post("/analyse", json=payload).status_code == 422


def test_frontend_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "Turn requests into clear briefs" in response.text


def test_round3_bakery_mixed_scope_regression():
    text = ("We need a website for our bakery. Customers should be able to browse cakes and place orders online. "
            "We may add delivery tracking later. We want to launch in three weeks. "
            "Our budget is around ₹40,000, but the owner also mentioned ₹60,000. "
            "We can provide product photos, but we are not sure who will write the website content. "
            "The website should not include a mobile application.")
    response = client.post("/analyse", json={"client_text": text, "project_type": "web"})
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]
    fields = {item["field"]: item for group in ("confirmed", "unclear", "missing") for item in analysis[group]}
    assert analysis["readiness"] == {"confirmed": 3, "total": 7, "unclear": 2, "missing": 2, "percentage": 42.9}
    assert fields["deliverable"]["verification"] == "supported"
    assert "website" in fields["deliverable"]["value"].casefold()
    assert "mobile application" not in fields["deliverable"]["value"].casefold()
    assert fields["core_features"]["verification"] == "supported"
    assert "browse cakes" in fields["core_features"]["value"].casefold()
    assert "place orders" in fields["core_features"]["value"].casefold()
    assert "delivery tracking" not in fields["core_features"]["value"].casefold()
    assert fields["launch_date"]["verification"] == "supported"
    assert fields["budget"]["verification"] == "unsupported" and fields["budget"]["conflict"]
    assert fields["content_owner"]["verification"] == "unsupported"
    assert fields["content_owner"] in analysis["unclear"]
    assert "not sure who will write" in fields["content_owner"]["value"].casefold()
    assert "product photos" not in fields["content_owner"]["value"].casefold()
    assert fields["design_style"]["verification"] == "missing"
    assert fields["page_count"]["verification"] == "missing"
    assert not any("mobile application" in item["value"].casefold() for item in fields.values())
    assert {question["field"] for question in analysis["questions"]} == {"budget", "content_owner", "design_style", "page_count"}


def test_ai_agent_refines_only_questions_for_unresolved_fields():
    class SuggestedExtractor:
        question_suggestions = [
            SimpleNamespace(field="budget", text="What budget range has been approved?"),
            SimpleNamespace(field="deliverable", text="What should we build?"),
        ]

        def extract_many(self, sources, project_type):
            from app.services.ai_extractor import LocalExtractor
            return [LocalExtractor().extract(source, project_type) for source in sources]

    result = main.analyse_request(
        main.AnalyseRequest(client_text="We need a bakery website."),
        SuggestedExtractor(),
        "claude",
    )
    questions = {item.field: item for item in result.analysis.questions}
    assert questions["budget"].text == "What budget range has been approved?"
    assert questions["budget"].generated_by == "ai"
    assert "deliverable" not in questions  # AI cannot create questions for confirmed fields.



def test_realistic_mobile_brief_reply_resolves_everything_consistently():
    original = (
        "We need a mobile app for Android and iOS. "
        "Users should be able to browse products and track orders. "
        "The budget is approximately ₹50,000, but it is not final. "
        "We want to launch in 4 weeks, although my business partner thinks 6 weeks. "
        "We may add loyalty points later. "
        "We will provide product images, but need help writing descriptions."
    )
    reply = (
        "We have agreed on a 6-week launch. Our maximum budget is ₹60,000. "
        "Include loyalty points in the first release. "
        "We will provide the images, and your team will write the descriptions."
    )
    response = client.post("/analyse", json={
        "client_text": original, "reply_text": reply, "project_type": "mobile",
    })
    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]
    fields = {
        item["field"]: (status, item)
        for status in ("confirmed", "unclear", "missing")
        for item in analysis[status]
    }

    assert fields["launch_date"][0] == "confirmed"
    assert "6" in fields["launch_date"][1]["value"]
    assert fields["budget"][0] == "confirmed"
    assert "60,000" in fields["budget"][1]["value"]
    assert fields["content_owner"][0] == "confirmed"
    assert fields["core_features"][0] == "confirmed", repr(fields["core_features"])

    questions = {item["field"] for item in analysis["questions"]}
    assert "launch_date" not in questions
    assert "budget" not in questions
    assert "content_owner" not in questions
    assert "core_features" not in questions

    feature_rows = {item["name"].casefold(): item for item in analysis["requirements"]}
    assert any("browse products" in name and row["status"] == "confirmed"
               for name, row in feature_rows.items())
    assert any("loyalty points" in name and row["status"] == "confirmed"
               for name, row in feature_rows.items())

    content_history = [
        entry for entry in fields["content_owner"][1]["evidence"]
        if entry["source"] == "reply"
    ]
    assert content_history
    assert len(content_history) == len({
        (entry["quote"], entry["value"], entry["reply_index"])
        for entry in content_history
    })
