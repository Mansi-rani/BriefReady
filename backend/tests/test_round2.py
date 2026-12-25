"""Regression tests for the complete review and clarification workflow."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.schemas import Candidate
from app.services.ai_extractor import ClaudeExtractor, ExtractionError, LocalExtractor
from app.services.quote_checker import build_analysis, quote_span


def analyse(text, reply="", prior=(), reviewed=None, evidence=None, reviewed_at=None):
    extractor = LocalExtractor()
    return build_analysis(
        text, reply, "web", extractor.extract(text, "web"), extractor.extract(reply, "web"),
        reviewed or {}, [(source, extractor.extract(source, "web")) for source in prior],
        evidence or {}, reviewed_at or {},
    )


def find(analysis, field):
    for status in ("confirmed", "unclear", "missing"):
        for item in getattr(analysis, status):
            if item.field == field:
                return status, item
    raise AssertionError(f"Missing field {field}")


def test_portfolio_include_my_features_are_confirmed_with_source_evidence():
    source = (
        "I need a modern and attractive portfolio website. "
        "It should look premium, be professional and impress visitors. "
        "Include my projects, skills and contact information."
    )
    result = analyse(source)
    status, features = find(result, "core_features")
    assert status == "confirmed"
    assert all(value in features.value for value in ("projects", "skills", "contact information"))
    assert features.verification == "supported"
    assert not features.question



def test_portfolio_feature_list_recovers_request_context_when_extractor_quote_is_fragment():
    source = (
        "I need a modern and attractive portfolio website. "
        "It should look premium, be professional and impress visitors. "
        "Include my projects, skills and contact information."
    )
    # Simulate an AI extractor that cites only the noun list and omits "Include my".
    candidates = [
        Candidate(field="deliverable", value="portfolio website",
                  quote="I need a modern and attractive portfolio website."),
        Candidate(field="core_features", value="projects, skills and contact information",
                  quote="projects, skills and contact information."),
    ]
    result = build_analysis(source, "", "web", candidates, [], {})
    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    assert all(value in features.value for value in (
        "projects", "skills", "contact information"
    ))
    assert all(
        item.supported and "Include my" in item.quote
        for item in features.evidence if item.active
    )


def test_test05_portfolio_reply_confirms_design_and_keeps_reference_missing():
    original = (
        "I need a modern and attractive portfolio website. "
        "It should look premium, be professional and impress visitors. "
        "Include my projects, skills and contact information."
    )
    reply = (
        "I prefer a minimalist design with a dark theme, purple highlights "
        "and smooth animations. I will share a reference website later."
    )
    result = analyse(original, reply)

    assert find(result, "deliverable")[0] == "confirmed"
    status, features = find(result, "core_features")
    assert status == "confirmed"
    assert all(value in features.value for value in (
        "projects", "skills", "contact information"
    ))

    style_status, style = find(result, "design_style")
    assert style_status == "confirmed"
    assert all(value in style.value.casefold() for value in (
        "minimalist", "dark theme", "purple highlights", "smooth animations"
    ))
    assert all(
        entry.source == "reply" and entry.supported
        for entry in style.evidence if entry.active
    )

    reference_status, reference = find(result, "design_reference")
    assert reference_status == "missing"
    assert reference.verification == "missing"

def test_grocery_reference_and_exclusion_do_not_contaminate_requested_brief():
    text = (
        "I need a grocery shopping website with product search, a shopping cart and online payments. "
        "We may add delivery tracking later. Launch date is not decided. "
        "The reference store has customer accounts, but we don't need accounts for our website."
    )
    result = analyse(text)

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed", deliverable.reason
    assert "website" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    values = features.value.casefold()
    assert "product search" in values
    assert "shopping cart" in values
    assert "online payments" in values
    assert "customer accounts" not in values

    assert find(result, "launch_date")[0] == "missing"
    assert find(result, "budget")[0] == "missing"
    assert find(result, "page_count")[0] == "missing"


def test_clear_missing_and_ambiguous_requirements():
    result = analyse("We need a website with online ordering. Maybe a modern design.")
    assert find(result, "deliverable")[0] == "confirmed"
    assert find(result, "core_features")[1].verification == "supported"
    assert find(result, "design_style")[0] == "unclear"
    assert find(result, "budget")[0] == "missing"
    assert result.readiness.confirmed == 2
    assert result.readiness.unclear == 1
    assert result.readiness.missing == 4
    assert result.readiness.percentage == 28.6


@pytest.mark.parametrize("field,text", [
    ("launch_date", "Launch in two weeks; launch in two months."),
    ("budget", "Budget $4,000; budget $8,000."),
    ("deliverable", "We need a website or a mobile app."),
    ("core_features", "We need online ordering. We do not need online ordering."),
    ("scope", "Scope includes online ordering. Scope excludes online ordering."),
])
def test_conflicts_preserve_both_statements(field, text):
    status, item = find(analyse(text), field)
    assert status == "unclear" and item.conflict
    assert len(item.evidence) >= 2
    assert all(entry.statement in text for entry in item.evidence)
    assert item.question


def test_quote_matching_and_semantic_support_are_separate():
    assert quote_span("We need a bakery, website.", "We need a bakery website").group() == "We need a bakery, website"
    assert quote_span("Budget $5.000.", "Budget $5,000.") is None
    text = "Our competitor's budget was $5,000. We need a website."
    candidates = [
        Candidate(field="budget", value="$5,000", quote="$5,000"),
        Candidate(field="launch_date", value="two weeks", quote="website"),
        Candidate(field="page_count", value="5 pages", quote="5 pages"),
    ]
    result = build_analysis(text, "", "web", candidates, [], {})
    assert not result.confirmed
    assert all(find(result, field)[0] == "unclear" for field in ("budget", "launch_date", "page_count"))
    assert all(item.verification != "supported" for item in result.unclear)


def test_existing_website_and_tentative_budget_are_not_confirmed():
    result = analyse("Our website with online ordering is outdated. Budget could be $5,000.")
    assert not result.confirmed
    assert find(result, "budget")[0] == "unclear"


@pytest.mark.parametrize(("text", "value"), [
    ("Online ordering is available on our current website.", "Online ordering"),
    ("Our competitor offers online ordering and customer accounts.", "online ordering"),
    ("The reference store includes a shopping cart.", "shopping cart"),
])
def test_descriptive_feature_mentions_are_not_confirmed_as_new_requirements(text, value):
    candidate = Candidate(field="core_features", value=value, quote=text)
    result = build_analysis(text, "", "web", [candidate], [], {})
    status, features = find(result, "core_features")
    assert status == "unclear"
    assert features.verification == "unsupported"


@pytest.mark.parametrize(("text", "value"), [
    ("We need a shopping cart for the new store.", "shopping cart"),
    ("Please include a shopping cart in the new store.", "shopping cart"),
    ("We need a shopping cart like the one in the reference store.", "shopping cart"),
])
def test_explicit_feature_requests_remain_confirmed(text, value):
    candidate = Candidate(field="core_features", value=value, quote=text)
    result = build_analysis(text, "", "web", [candidate], [], {})
    status, features = find(result, "core_features")
    assert status == "confirmed"
    assert features.verification == "supported"


def test_work_duration_is_not_a_launch_deadline():
    result = analyse("Testing takes two weeks before launch.")
    assert find(result, "launch_date")[0] == "unclear"


def test_named_features_and_their_exclusions_are_checked():
    result = analyse("We need a website. Features include loyalty points and gift cards.")
    status, features = find(result, "core_features")
    assert status == "confirmed" and "loyalty points" in features.value and "gift cards" in features.value
    conflict = analyse("Features include loyalty points. We do not need loyalty points.")
    assert find(conflict, "core_features")[1].conflict


def test_malformed_model_response_is_reported_as_invalid():
    from types import SimpleNamespace

    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test", 100
    extractor.client = SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(content=[SimpleNamespace(type="text", text='{"candidates": "invalid"}')])
    ))
    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")
    assert error.value.status_code == 502


def test_reply_fills_gap_and_retains_original_evidence():
    result = analyse("We need a website.", "Budget $5,000.")
    status, budget = find(result, "budget")
    assert status == "confirmed"
    assert budget.evidence[0].source == "reply" and budget.evidence[0].reply_index == 0
    assert find(result, "deliverable")[1].evidence[0].source == "client"
    assert any(change.field == "budget" and change.previous_status == "missing" for change in result.history)


def test_reply_resolves_conflict_without_erasing_it():
    result = analyse("Launch in two weeks; launch in two months.", "The final launch is in three weeks.")
    status, date = find(result, "launch_date")
    assert status == "confirmed" and date.value == "three weeks"
    assert any(not entry.active and entry.source == "client" for entry in date.evidence)
    assert any(entry.active and entry.source == "reply" for entry in date.evidence)
    assert result.history[-1].previous_status == "unclear"


def test_new_contradiction_stays_unclear_until_resolved():
    result = analyse("Launch in two weeks.", "Launch in three weeks.")
    assert find(result, "launch_date")[1].conflict
    result = analyse("Launch in two weeks.", "Maybe launch in four weeks.", prior=["Launch in three weeks."])
    status, date = find(result, "launch_date")
    assert status == "unclear" and date.conflict
    assert len(result.history) >= 1


def test_changed_fields_accumulate_across_multiple_replies():
    original = "We need a website."
    first_reply = "Budget $5,000."
    second_reply = "Launch in two weeks."
    final_reply = "Launch in three weeks."
    extractor = LocalExtractor()
    result = build_analysis(
        original, final_reply, "web",
        extractor.extract(original, "web"),
        extractor.extract(final_reply, "web"),
        {},
        [
            (first_reply, extractor.extract(first_reply, "web")),
            (second_reply, extractor.extract(second_reply, "web")),
        ],
    )
    assert set(result.changed_fields) == {"budget", "launch_date"}
    assert {change.field for change in result.history} >= {"budget", "launch_date"}


def test_review_requires_matching_support_and_does_not_count_optional_fields():
    from app.schemas import Evidence

    text = "We need a website. Budget $5,000. Scope includes online ordering."
    invalid = analyse(text, reviewed={"budget": "$9,000"},
                      evidence={"budget": Evidence(source="client", quote="Budget $5,000.")})
    assert find(invalid, "budget")[0] == "unclear"
    valid = analyse(text, reviewed={"budget": "$5,000"},
                    evidence={"budget": Evidence(source="client", quote="Budget $5,000.")})
    assert find(valid, "budget")[0] == "confirmed"
    assert find(valid, "scope")[1].required is False
    assert valid.readiness.total == 7


def test_new_reply_can_supersede_an_unsupported_review_draft():
    result = analyse("We need a website.", "Budget $5,000.", reviewed={"budget": "$9,000"},
                     reviewed_at={"budget": 0})
    assert find(result, "budget")[1].value == "$5,000"
    assert find(result, "budget")[0] == "confirmed"


def test_review_endpoint_validates_edits_without_provider_calls(monkeypatch):
    monkeypatch.setattr(main, "create_extractor", lambda _: pytest.fail("Provider should not be called"))
    client = TestClient(main.app)
    response = client.post("/review", json={"field": "budget", "request": {
        "client_text": "We need a website. Budget $5,000.",
        "reviewed_fields": {"budget": "$5,000"},
        "reviewed_evidence": {"budget": {"source": "client", "quote": "Budget $5,000."}},
    }})
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


@pytest.mark.parametrize("status", [502, 503])
def test_provider_failure_is_not_reported_as_success(monkeypatch, status):
    class FailingExtractor:
        def extract(self, *_):
            raise ExtractionError("Analysis unavailable.", status)

    monkeypatch.setattr(main, "create_extractor", lambda _: FailingExtractor())
    response = TestClient(main.app).post("/analyse", json={"client_text": "We need a website."})
    assert response.status_code == status
    assert "analysis" not in response.json()

def test_clarification_question_cannot_become_confirmed_evidence():
    text = "Can you share brand guidelines or a design reference?"
    candidate = Candidate(field="design_style", value="brand guidelines", quote=text)
    result = build_analysis(text, "", "web", [candidate], [], {})
    status, style = find(result, "design_style")
    assert status == "unclear"
    assert style.verification == "unsupported"
    assert "question" in style.reason.lower()


def test_overlapping_deliverable_candidates_are_not_a_conflict_or_duplicate():
    text = "I need a modern bakery website."
    candidates = [
        Candidate(field="deliverable", value="modern bakery website", quote=text),
        Candidate(field="deliverable", value="website", quote=text),
    ]
    result = build_analysis(text, "", "web", candidates, [], {})
    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert not deliverable.conflict
    assert deliverable.value == "modern bakery website"

def test_bakery_reply_preserves_original_requirements_and_resolves_deadline():
    original = (
        "I need a modern bakery website with online ordering. "
        "Launch in two weeks; we can launch after two months."
    )
    reply = (
        "We prefer the two-week launch timeline. Our budget is ₹50,000. "
        "We will provide the images and written content. "
        "The website should have five pages."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, reply, "web",
        extractor.extract(original, "web"),
        extractor.extract(reply, "web"),
        {},
    )

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert deliverable.value == "modern bakery website"
    assert any(entry.source == "client" and entry.active for entry in deliverable.evidence)

    status, features = find(result, "core_features")
    assert status == "confirmed" and "online ordering" in features.value

    status, launch = find(result, "launch_date")
    assert status == "confirmed"
    assert "two-week" in launch.value
    assert any(entry.source == "reply" and entry.active for entry in launch.evidence)
    assert any(entry.source == "client" and not entry.active for entry in launch.evidence)

    assert find(result, "budget")[0] == "confirmed"
    assert find(result, "content_owner")[0] == "confirmed"
    assert find(result, "page_count")[0] == "confirmed"


def test_reply_replaces_deliverable_instead_of_creating_conflict():
    original = "We need a website."
    reply = "Actually, we want a mobile app instead of a website."
    result = analyse(original, reply)
    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert deliverable.value == "mobile app"
    assert not deliverable.conflict
    assert deliverable.verification == "supported"
    assert any(entry.source == "client" and not entry.active for entry in deliverable.evidence)
    assert any(entry.source == "reply" and entry.active for entry in deliverable.evidence)


def test_day_first_calendar_dates_are_extracted_and_updated():
    original = "We need a website with a launch date of 1 March 2027."
    reply = "Actually, the launch date is 1 April 2027."
    result = analyse(original, reply)
    status, launch = find(result, "launch_date")
    assert status == "confirmed"
    assert launch.value == "1 April 2027"
    assert any(e.source == "client" and e.value == "1 March 2027" and not e.active for e in launch.evidence)
    assert any(e.source == "reply" and e.value == "1 April 2027" and e.active for e in launch.evidence)
    assert not any(question.field == "launch_date" for question in result.questions)


def test_project_specific_clarification_questions_and_labels():
    from app.services.field_rules import rule_for
    assert rule_for("platform", "mobile").question == "Should the app support iOS, Android, or both?"
    assert rule_for("core_features", "branding").label == "Brand assets"
    assert "brand personality" in rule_for("design_style", "branding").question.lower()
    assert "brand materials" in rule_for("content_owner", "branding").question.lower()
    assert "packaging" in rule_for("usage", "branding").question.lower()



def test_unresolved_deliverable_suppresses_dependent_questions_until_resolved():
    unresolved = analyse("We need both a website and a mobile app.")
    assert [question.field for question in unresolved.questions] == ["deliverable"]

    resolved = analyse(
        "We need both a website and a mobile app.",
        "Correction: we only need a website.",
    )
    assert find(resolved, "deliverable")[0] == "confirmed"
    assert find(resolved, "deliverable")[1].value == "website"
    assert any(question.field == "page_count" for question in resolved.questions)


def test_project_type_follows_clear_deliverable_replacement():
    assert main.infer_project_type(
        ["We need a website.", "Actually, we want a mobile app instead of a website."], "web"
    ) == "mobile"
    assert main.infer_project_type(
        ["We need a mobile app.", "Correction: we need a website instead of a mobile app."], "mobile"
    ) == "web"
    assert main.infer_project_type(
        ["We need a website.", "Correction: we need a brand identity instead of a website."], "web"
    ) == "branding"
    assert main.infer_project_type(["We need both a website and a mobile app."], "web") == "web"


def test_analyse_endpoint_uses_inferred_template_after_reply(monkeypatch):
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    response = TestClient(main.app).post("/analyse", json={
        "client_text": "We need a website for our business.",
        "project_type": "web",
        "reply_text": "Actually, we want a mobile app instead of a website.",
        "reviewed_fields": {"page_count": "5"},
    })
    assert response.status_code == 200
    result = response.json()
    assert result["project_type"] == "mobile"
    assert any(item["field"] == "platform" for item in result["analysis"]["missing"])
    assert not any(item["field"] == "page_count" for group in ("confirmed", "unclear", "missing")
                   for item in result["analysis"][group])
    assert any(question["field"] == "platform" for question in result["analysis"]["questions"])
    assert not any(question["field"] == "page_count" for question in result["analysis"]["questions"])


@pytest.mark.parametrize(("project_type", "message", "expected_missing", "excluded"), [
    ("web", "We need a website.", "page_count", {"platform", "usage"}),
    ("mobile", "We need a mobile app.", "platform", {"page_count", "usage"}),
    ("branding", "We need a brand identity.", "usage", {"page_count", "platform"}),
])
def test_each_project_template_returns_only_its_own_required_fields(
    monkeypatch, project_type, message, expected_missing, excluded
):
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    response = TestClient(main.app).post("/analyse", json={
        "client_text": message, "project_type": project_type,
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["project_type"] == project_type
    fields = {
        item["field"]
        for group in ("confirmed", "unclear", "missing")
        for item in payload["analysis"][group]
    }
    assert expected_missing in fields
    assert fields.isdisjoint(excluded)
    assert payload["analysis"]["readiness"]["total"] == 7


def test_reverse_and_branding_project_type_switches_use_new_template(monkeypatch):
    monkeypatch.setattr(main, "create_extractor", lambda _: LocalExtractor())
    client = TestClient(main.app)
    cases = [
        ("We need a mobile app.", "mobile",
         "Correction: we need a website instead of a mobile app.", "web", "page_count", "platform"),
        ("We need a website.", "web",
         "Correction: we need a brand identity instead of a website.", "branding", "usage", "page_count"),
    ]
    for original, selected, reply, expected, required, excluded in cases:
        response = client.post("/analyse", json={
            "client_text": original, "project_type": selected, "reply_text": reply,
        })
        assert response.status_code == 200
        payload = response.json()
        assert payload["project_type"] == expected
        all_fields = {
            item["field"]
            for group in ("confirmed", "unclear", "missing")
            for item in payload["analysis"][group]
        }
        assert required in all_fields
        assert excluded not in all_fields


def test_claude_extractor_rejects_empty_provider_content():
    from types import SimpleNamespace

    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test", 100
    extractor.client = SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(content=[])
    ))
    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")
    assert error.value.status_code == 502


def test_claude_extract_many_keeps_evidence_attached_to_each_source():
    from types import SimpleNamespace

    response_text = (
        '{"candidates": ['
        '{"field": "budget", "value": "$5,000", "quote": "Budget $5,000."},'
        '{"field": "launch_date", "value": "two weeks", "quote": "Launch in two weeks."}'
        ']}'
    )
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test", 100
    extractor.client = SimpleNamespace(messages=SimpleNamespace(
        create=lambda **_: SimpleNamespace(content=[SimpleNamespace(type="text", text=response_text)])
    ))
    results = extractor.extract_many(
        ["Budget $5,000.", "Launch in two weeks."], "web"
    )
    assert any(item.field == "budget" and item.quote == "Budget $5,000." for item in results[0])
    assert not any(item.field == "launch_date" for item in results[0])
    assert any(item.field == "launch_date" and item.quote == "Launch in two weeks." for item in results[1])
    assert not any(item.field == "budget" for item in results[1])


def test_grocery_multi_reply_preserves_requirements_and_additive_deliverables():
    original = (
        "We want to develop a mobile application for our online grocery business. "
        "Customers should be able to browse products, add items to their cart, place orders, "
        "and track deliveries. We want payment options, but we haven't decided whether to "
        "support UPI, cards, or cash on delivery. The app should work on Android and iOS. "
        "Our estimated budget is ₹2 lakh. We want to launch as soon as possible. "
        "We will provide product photos, but we are not sure who will write the product descriptions. "
        "We also want an admin dashboard to manage orders and inventory."
    )
    first = (
        "We have decided to launch the app on Android first. iOS support can be added in a later phase. "
        "For payments, we want UPI and cash on delivery; card payments are not necessary for now. "
        "We need the first version launched within 3 months. Our team will provide product photos, "
        "but we expect your team to write the product descriptions. The admin dashboard should be "
        "a separate web application so our staff can manage products, orders, and inventory. "
        "We also want customers to receive order status notifications."
    )
    second = (
        "After discussing with our management, we have changed our mind. We now want both Android "
        "and iOS apps in the first release instead of Android only. The budget remains ₹2 lakh, "
        "but we can extend the deadline to 5 months. We also want card payments along with UPI "
        "and cash on delivery. Everything else remains unchanged."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, second, "mobile",
        extractor.extract(original, "mobile"),
        extractor.extract(second, "mobile"),
        {},
        [(first, extractor.extract(first, "mobile"))],
    )

    status, budget = find(result, "budget")
    assert status == "confirmed"
    assert "₹2 lakh" in budget.value.casefold() or "₹2 lakh" in budget.value

    status, platform = find(result, "platform")
    assert status == "confirmed"
    assert "Android and iOS" in platform.value

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed" and not deliverable.conflict
    assert "mobile application" in deliverable.value.casefold()
    assert "web application" in deliverable.value.casefold() or "admin dashboard" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    for expected in ("browse products", "add items to their cart", "place orders",
                     "track deliveries", "upi", "cash on delivery", "card payments",
                     "order status notifications", "manage products", "inventory"):
        assert expected in features.value.casefold(), expected

    status, content = find(result, "content_owner")
    assert status == "confirmed"
    assert "product photos" in content.value.casefold()
    assert "product descriptions" in content.value.casefold()

    status, launch = find(result, "launch_date")
    assert status == "confirmed" and "5 months" in launch.value
    assert any(e.source == "reply" and e.value == "3 months" and not e.active for e in launch.evidence)
    assert any(e.source == "reply" and e.value == "5 months" and e.active for e in launch.evidence)


def test_deliverable_alternatives_remain_a_conflict_but_separate_dashboard_is_additive():
    alternatives = analyse("We need a website or a mobile app.")
    assert find(alternatives, "deliverable")[0] == "unclear"
    assert find(alternatives, "deliverable")[1].conflict

    bundled = analyse(
        "We need a mobile application and a separate web application for the admin dashboard."
    )
    status, deliverable = find(bundled, "deliverable")
    assert status == "confirmed"
    assert not deliverable.conflict


def test_mobile_grocery_request_and_reply_handles_tentative_payments_and_exclusions():
    original = (
        "I need a grocery shopping mobile app for my business. "
        "Customers should be able to browse products, search for items, add products to their cart, "
        "place orders and track deliveries. I also need an admin dashboard to manage products, "
        "inventory and customer orders. The app should work on both Android and iOS. "
        "Our total budget is ₹2 lakh. We will provide product photos and product descriptions. "
        "We want a clean, modern design that is easy for everyone to use. "
        "We are planning to launch in June 2027. "
        "We may include UPI, debit cards and cash on delivery as payment methods, "
        "but we have not decided yet."
    )
    reply = (
        "We have discussed the payment options with our team. We have now confirmed that "
        "UPI and cash on delivery must be included. Debit and credit card payments are not required. "
        "We also want customers to receive order confirmation notifications. The admin should be able "
        "to update order status and manage delivery information. The budget remains ₹2 lakh, "
        "and the June 2027 launch target is unchanged. We will continue providing all product photos "
        "and descriptions."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        original, reply, "mobile",
        extractor.extract(original, "mobile"),
        extractor.extract(reply, "mobile"),
        {},
    )

    def field_status(name):
        return find(result, name)

    status, launch = field_status("launch_date")
    assert status == "confirmed"
    assert "June 2027" in launch.value

    status, features = field_status("core_features")
    assert status == "confirmed", f"{features.reason}; evidence={[(e.value, e.supported, e.active, e.statement) for e in features.evidence]}"
    expected = (
        "browse products", "search for items", "add products to their cart",
        "place orders", "track deliveries", "upi", "cash on delivery",
        "order confirmation notifications", "update order status",
        "manage delivery information",
    )
    for value in expected:
        assert value in features.value.casefold(), value

    assert "debit card" not in features.value.casefold()
    assert "credit card" not in features.value.casefold()

    status, budget = field_status("budget")
    assert status == "confirmed" and "₹2 lakh" in budget.value

    status, platform = field_status("platform")
    assert status == "confirmed"

    status, deliverable = field_status("deliverable")
    assert status == "confirmed"
    assert "mobile app" in deliverable.value.casefold()
    assert "admin dashboard" in deliverable.value.casefold()

    status, design = field_status("design_style")
    assert status == "unclear"


def test_portfolio_page_count_survives_a_later_design_reply():
    original = "I need a portfolio website with a contact form and gallery."
    first_reply = "It should have five pages: Home, About, Portfolio, Services, and Contact."
    second_reply = "The website should have a clean, minimalist design with a white background and blue accents."

    first = analyse(original, first_reply)
    assert find(first, "deliverable")[0] == "confirmed"
    assert find(first, "page_count")[0] == "confirmed"
    assert find(first, "page_count")[1].value == "five pages"

    second = analyse(original, second_reply, prior=(first_reply,))
    status, deliverable = find(second, "deliverable")
    assert status == "confirmed"
    assert "portfolio website" in deliverable.value.casefold()
    assert any(item.source == "client" for item in deliverable.evidence)

    status, page_count = find(second, "page_count")
    assert status == "confirmed"
    assert page_count.value == "five pages"
    assert any(item.source == "reply" and item.reply_index == 0 for item in page_count.evidence)

    status, design = find(second, "design_style")
    assert status == "unclear"
    assert "clean" in design.value.casefold() or "minimalist" in design.value.casefold()


def test_month_and_year_is_extracted_as_launch_date():
    result = analyse("We are planning to launch in June 2027.")
    status, launch = find(result, "launch_date")
    assert status == "confirmed"
    assert launch.value == "June 2027"


def test_tentative_payment_does_not_downgrade_separate_confirmed_features():
    text = (
        "We need a mobile app. Customers must be able to browse products. "
        "We may include UPI later."
    )
    extractor = LocalExtractor()
    result = build_analysis(
        text, "", "mobile",
        extractor.extract(text, "mobile"), [], {},
    )
    status, features = find(result, "core_features")
    assert status == "unclear"
    assert any(
        evidence.value == "browse products" and evidence.supported
        for evidence in features.evidence
    )
    assert any(
        evidence.value == "UPI" and not evidence.supported
        for evidence in features.evidence
    )

def test_test04_reply_loop_confirms_mvp_deadline_and_preserves_feature_qualifiers():
    client = (
        "I want a food delivery application. It should have customer login, restaurant listings, "
        "order tracking and payment integration. My budget is ₹1 lakh. "
        "However, my finance department has approved only ₹60,000."
    )
    reply = (
        "The final approved budget is ₹60,000. Please develop an MVP with customer login, "
        "restaurant listings, basic order tracking and UPI payment integration. "
        "We want the first version delivered within 45 days. "
        "We will provide the restaurant details and food images."
    )
    # Exercise the same API orchestration used by the deployed app, not only
    # the lower-level merge function. This catches omissions by AI extractors.
    request = main.AnalyseRequest(client_text=client, project_type="web", reply_text=reply)
    result = main.analyse_request(request, LocalExtractor(), "local").analysis

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed", deliverable.reason
    assert "MVP" in deliverable.value
    assert "food delivery application" in deliverable.value.casefold()

    status, deadline = find(result, "launch_date")
    assert status == "confirmed", deadline.reason
    assert "45 days" in deadline.value

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    values = {value.strip().casefold() for value in features.value.split(";")}
    assert "customer login" in values
    assert "restaurant listings" in values
    assert "basic order tracking" in values
    assert "upi payment integration" in values
    assert "order tracking" not in values
    assert "payment integration" not in values

    assert find(result, "budget")[0] == "confirmed"
    assert "₹60,000" in find(result, "budget")[1].value
    assert find(result, "content_owner")[0] == "confirmed"

    history_fields = {change.field for change in result.history}
    assert {"deliverable", "launch_date", "core_features", "budget", "content_owner"} <= history_fields



@pytest.mark.parametrize("project_type", ["web", "mobile"])
def test_domain_qualified_application_is_confirmed_as_deliverable(project_type):
    text = "I want a food delivery application. It should have customer login and restaurant listings."
    extractor = LocalExtractor()
    result = build_analysis(
        text, "", project_type,
        extractor.extract(text, project_type), [], {},
    )

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed", deliverable.reason
    assert "food delivery application" in deliverable.value.casefold()
    assert any(
        evidence.supported and "food delivery application" in evidence.quote.casefold()
        for evidence in deliverable.evidence
    )
    assert not any(question.field == "deliverable" for question in result.questions)


def test_test04_initial_budget_conflict_always_generates_direct_client_question():
    client = (
        "I want a food delivery application. It should have customer login, restaurant listings, "
        "order tracking and payment integration. My budget is ₹1 lakh. "
        "However, my finance department has approved only ₹60,000."
    )
    result = analyse(client)

    status, budget = find(result, "budget")
    assert status == "unclear"
    assert budget.conflict
    question = next((item for item in result.questions if item.field == "budget"), None)
    assert question is not None, "An unclear budget conflict must generate a budget clarification question."
    assert "₹1 lakh" in question.text
    assert "₹60,000" in question.text
    assert question.text.rstrip().endswith("?")


@pytest.mark.parametrize(("field", "values", "project_type"), [
    ("budget", ["₹1 lakh", "₹60,000"], "web"),
    ("launch_date", ["30 days", "45 days"], "mobile"),
    ("page_count", ["five pages", "eight pages"], "web"),
    ("platform", ["Android", "iOS"], "mobile"),
    ("deliverable", ["website", "mobile app"], "web"),
    ("design_style", ["minimalist", "bold"], "branding"),
    ("content_owner", ["client provides copy", "agency writes copy"], "web"),
    ("usage", ["digital only", "print and packaging"], "branding"),
    ("scope", ["basic MVP", "full platform"], "web"),
])
def test_conflict_questions_are_dynamic_for_any_field(field, values, project_type):
    from app.services.quote_checker import conflict_question

    question = conflict_question(field, values, project_type)
    assert question.endswith("?")
    assert all(value in question for value in values)
    assert question.startswith(("Which", "Who", "What", "Where", "When", "How"))


@pytest.mark.parametrize(("project_type", "deliverable", "confirmed_feature"), [
    ("web", "website", "online ordering"),
    ("mobile", "mobile app", "customer login"),
    ("branding", "brand identity", "logo design"),
])
def test_tentative_feature_reply_uses_the_selected_project_type_question(
    project_type, deliverable, confirmed_feature
):
    from app.services.field_rules import rule_for

    extractor = LocalExtractor()
    original = f"We need a {deliverable} with {confirmed_feature}."
    reply = "We may include social media templates later."
    result = build_analysis(
        original, reply, project_type,
        extractor.extract(original, project_type),
        extractor.extract(reply, project_type),
        {},
    )

    status, features = find(result, "core_features")
    assert status == "unclear"
    assert features.question == rule_for("core_features", project_type).question


def test_ambiguous_clothing_website_extracts_clear_requirements_and_isolates_payment_uncertainty():
    text = (
        "I need a website for my clothing business. Customers should be able to view products "
        "and contact us. I also want an online shopping option, but I am not sure whether "
        "payments should happen on the website or through WhatsApp. I need it soon, and my "
        "budget is around ₹50,000. I already have a logo, but I have not decided on the design."
    )
    result = analyse(text)

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed", deliverable.reason
    assert deliverable.value.casefold() == "website"
    assert any(entry.supported and "website for my clothing business" in entry.statement.casefold()
               for entry in deliverable.evidence)

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    feature_values = features.value.casefold()
    assert "view products" in feature_values
    assert "contact us" in feature_values
    assert "online shopping" in feature_values
    assert any(entry.supported and "view products" in entry.value.casefold() for entry in features.evidence)
    assert any(entry.supported and "online shopping" in entry.value.casefold() for entry in features.evidence)

    status, budget = find(result, "budget")
    assert status == "confirmed" and "₹50,000" in budget.value
    status, owner = find(result, "existing_assets")
    assert status == "confirmed" and "logo" in owner.value.casefold()
    assert find(result, "launch_date")[0] == "unclear"
    assert "vague timing" in find(result, "launch_date")[1].reason.casefold()
    assert find(result, "design_style")[0] == "unclear"
    assert find(result, "design_style")[1].evidence[0].supported
    assert find(result, "page_count")[0] == "missing"
    feature_evidence = find(result, "core_features")[1].evidence
    assert any(item.value.casefold() == "view products" and item.supported for item in feature_evidence)
    assert any(item.value.casefold() == "contact us" and item.supported for item in feature_evidence)
    assert not any(item.value.casefold() == "payments" for item in feature_evidence)
    assert "payments" not in find(result, "core_features")[1].value.casefold()
    payment_status, payment_channel = find(result, "payment_channel")
    assert payment_status == "unclear"
    assert "website or through WhatsApp" in payment_channel.value
    assert payment_channel.evidence and payment_channel.evidence[0].supported
    assert payment_channel.question == "Should payments be processed on the website or through WhatsApp?"
    payment_questions = [q for q in result.questions if "payment" in q.text.casefold()]
    assert len(payment_questions) == 1
    assert payment_questions[0].field == "payment_channel"
    assert "payments" not in features.value.casefold()
    assert any("product photos" in q.text.casefold() for q in result.questions)


def test_clothing_reply_resolves_payment_design_and_keeps_assets_separate():
    client = (
        "I need a website for my clothing business. Customers should be able to view products "
        "and contact us. I also want an online shopping option, but I am not sure whether "
        "payments should happen on the website or through WhatsApp. I have not decided on the "
        "design yet. I need it soon, and my budget is around ₹50,000. I already have a logo, "
        "but I will provide product photos."
    )
    reply = (
        "We want to launch within 1 month. Payments should be processed through the website, "
        "but customers should also be able to place orders through WhatsApp. The website should "
        "have 5 pages: Home, About Us, Products, Contact and Cart. I will provide all product "
        "photos and descriptions. Please suggest a modern and simple design. Our budget is "
        "around ₹50,000, and we can increase it slightly if required."
    )
    result = analyse(client, reply)
    assert find(result, "payment_channel")[0] == "confirmed"
    assert find(result, "payment_channel")[1].value.casefold() == "website"
    assert find(result, "design_style")[0] == "confirmed"
    assert "modern" in find(result, "design_style")[1].value.casefold()
    assert find(result, "existing_assets")[0] == "confirmed"
    assert "logo" in find(result, "existing_assets")[1].value.casefold()
    assert find(result, "content_owner")[0] == "confirmed"
    assert "descriptions" in find(result, "content_owner")[1].value.casefold()
    assert not any("payment" in q.text.casefold() for q in result.questions)
    assert not any("design" in q.text.casefold() for q in result.questions)
    assert find(result, "budget")[1].value.rstrip().endswith(",") is False

def test_food_delivery_reply_tracks_deferred_scope_without_removing_v1_features():
    original = (
        "I want a food delivery application. It should have customer login, restaurant listings, "
        "order tracking and payment integration. My budget is ₹1 lakh. "
        "However, my finance department has approved only ₹60,000."
    )
    reply = (
        "Our final approved budget is ₹60,000. All four features are required, "
        "but we can postpone advanced features until the next version."
    )
    result = analyse(original, reply)

    assert find(result, "budget")[0] == "confirmed"
    assert find(result, "budget")[1].value == "₹60,000"
    feature_status, features = find(result, "core_features")
    assert feature_status == "confirmed", features.reason
    for feature in ("customer login", "restaurant listings", "order tracking", "payment integration"):
        assert feature in features.value.casefold()
    deferred_status, deferred = find(result, "deferred_scope")
    assert deferred_status == "unclear"
    assert deferred.value.casefold() == "advanced features"
    assert deferred.evidence and deferred.evidence[0].supported
    assert "not identified which features" in deferred.reason
    assert any(question.field == "deferred_scope" and "Which specific advanced features" in question.text
               for question in result.questions)
    assert not any(word in deferred.value.casefold() for word in (
        "customer login", "restaurant listings", "order tracking", "payment integration"
    ))



def test_test06_midway_portfolio_changes_add_blog_admin_and_preserve_history():
    client = (
        "I need a portfolio website with Home, About, Projects and Contact pages. "
        "It should include a downloadable resume. The deadline is 20 days."
    )
    reply = (
        "I now want a blog section and an admin panel to publish articles and update projects. "
        "I can extend the deadline to 30 days."
    )
    result = analyse(client, reply)

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert "portfolio website" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    feature_text = features.value.casefold()
    for expected in (
        "home", "about", "projects", "contact",
        "downloadable resume", "blog section", "admin panel",
        "publish articles", "update projects",
    ):
        assert expected in feature_text, (expected, features.value)

    status, deadline = find(result, "launch_date")
    assert status == "confirmed", deadline.reason
    assert "30 days" in deadline.value
    assert any(
        item.source == "client" and "20 days" in item.value and not item.active
        for item in deadline.evidence
    )
    assert any(
        item.source == "reply" and "30 days" in item.value and item.active
        for item in deadline.evidence
    )

    # The original portfolio scope remains in the audit trail, not as a current
    # competing requirement after the client adds the new capabilities.
    feature_history = [change for change in result.history if change.field == "core_features"]
    deadline_history = [change for change in result.history if change.field == "launch_date"]
    assert feature_history, "Original and newly added feature scope must be recorded."
    assert deadline_history, "The 20-to-30-day deadline change must be recorded."
    assert any("20 days" in item.value for item in deadline.evidence)


def test_test07_hinglish_boutique_request_and_reply_resolve_all_expected_fields():
    client = (
        "Mujhe apne boutique ke liye ek website chahiye. "
        "Customers products dekh sakein aur online order kar sakein. "
        "Payment online bhi hona chahiye. "
        "Website mobile mein bhi properly work karni chahiye. "
        "Budget abhi decide nahi kiya hai."
    )
    reply = (
        "Budget n35,000 hai. Website 25 days mein chahiye. "
        "Haan, mujhe admin panel bhi chahiye jisse main products aur prices update kar sakun."
    )
    extractor = LocalExtractor()
    request = main.AnalyseRequest(client_text=client, reply_text=reply)
    result = main.analyse_request(request, extractor, "local").analysis

    assert find(result, "deliverable")[0] == "confirmed"
    assert "website" in find(result, "deliverable")[1].value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    feature_text = features.value.casefold()
    for expected in (
        "products dekh sakein",
        "online order kar sakein",
        "payment online",
        "mobile mein bhi properly work",
        "admin panel",
        "products aur prices update",
    ):
        assert expected in feature_text, (expected, features.value)

    budget_status, budget = find(result, "budget")
    assert budget_status == "confirmed", budget.reason
    assert "35,000" in budget.value

    deadline_status, deadline = find(result, "launch_date")
    assert deadline_status == "confirmed", deadline.reason
    assert "25 days" in deadline.value

    assert any(change.field == "budget" and change.previous_status == "missing"
               for change in result.history)
    assert any(change.field == "launch_date" and change.previous_status == "missing"
               for change in result.history)


def test_hinglish_client_gets_dynamic_hinglish_questions_for_unresolved_fields():
    source = (
        "Mujhe apne boutique ke liye ek website chahiye. "
        "Customers products dekh sakein aur online order kar sakein. "
        "Payment online bhi hona chahiye. Website mobile mein bhi properly work karni chahiye. "
        "Budget abhi decide nahi kiya hai."
    )
    result = analyse(source)
    questions = {item.field: item.text for item in result.questions}
    assert "budget" in questions
    assert "launch_date" in questions
    assert "page_count" in questions
    assert "content_owner" in questions
    assert "budget" in questions["budget"].casefold()
    assert "kab tak" in questions["launch_date"].casefold()
    assert "pages" in questions["page_count"].casefold()
    assert "kaun" in questions["content_owner"].casefold()
    assert all(not text.startswith(("What ", "Who ", "How ", "Which ", "Do you "))
               for text in questions.values())


def test_english_client_keeps_existing_english_question_format():
    result = analyse("I need a website with online ordering.")
    questions = {item.field: item.text for item in result.questions}
    assert questions["budget"] == "What budget or budget range should we work within?"
    assert questions["launch_date"] == "What launch date or deadline should we plan for?"



def test_test08_travel_agency_extracts_tour_packages_and_simple_style():
    source = (
        "I want a website for my travel agency. Customers should be able to view tour packages "
        "and contact us. I want something simple."
    )
    result = analyse(source)

    status, deliverable = find(result, "deliverable")
    assert status == "confirmed"
    assert "website" in deliverable.value.casefold()

    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    assert "tour packages" in features.value.casefold()
    assert "contact us" in features.value.casefold()
    assert any(
        evidence.supported and "tour packages" in evidence.value.casefold()
        for evidence in features.evidence
    )

    status, style = find(result, "design_style")
    assert status == "confirmed", style.reason
    assert "simple" in style.value.casefold()
    assert any(evidence.supported and "simple" in evidence.value.casefold()
               for evidence in style.evidence)

    question_texts = [question.text for question in result.questions]
    assert "Should customers be able to book packages online?" in question_texts
    assert "Do you require online payment?" in question_texts
    assert "What budget or budget range should we work within?" in question_texts
    assert "What launch date or deadline should we plan for?" in question_texts
    assert not any("content" in text.casefold() or "how many pages" in text.casefold()
                   for text in question_texts)


def test_test08_travel_agency_reply_preserves_features_and_marks_partial_answers():
    original = (
        "I want a website for my travel agency. Customers should be able to view tour packages "
        "and contact us. I want something simple."
    )
    reply = (
        "Yes, booking should be available. I am not sure about online payment. "
        "I haven't decided the budget yet. We need the website sometime next month."
    )
    result = analyse(original, reply)

    booking = [entry for entry in find(result, "core_features")[1].evidence
               if "booking" in entry.value.casefold()]
    assert booking and any(entry.source == "reply" and entry.supported for entry in booking)

    status, features = find(result, "core_features")
    assert status == "confirmed", (features.reason, [(e.value, e.supported, e.statement, e.source) for e in features.evidence])
    assert "view tour packages" in features.value.casefold()
    assert "contact us" in features.value.casefold()
    assert "booking" in features.value.casefold()
    assert features.verification == "supported"
    assert not any("online payment" in entry.value.casefold() for entry in features.evidence)
    assert any("online payment" in question.text.casefold() for question in result.questions)
    feature_changes = [change for change in result.history if change.field == "core_features"]
    assert not any(change.previous_status == "confirmed" and change.status == "unclear"
                   for change in feature_changes)

    assert find(result, "budget")[0] == "missing"
    deadline_status, deadline = find(result, "launch_date")
    assert deadline_status == "unclear"
    assert "sometime next month" in deadline.value.casefold()
    assert any(entry.source == "reply" and not entry.supported for entry in deadline.evidence)


def test_test07_hinglish_reply_confirms_budget_deadline_and_admin_panel():
    original = (
        "Mujhe apne boutique ke liye ek website chahiye. "
        "Customers products dekh sakein aur online order kar sakein. "
        "Payment online bhi hona chahiye. "
        "Website mobile mein bhi properly work karni chahiye. "
        "Budget abhi decide nahi kiya hai."
    )
    reply = (
        "Budget ₹35,000 hai. Website 25 days mein chahiye. "
        "Haan, mujhe admin panel bhi chahiye jisse main products aur "
        "prices update kar sakun."
    )
    result = analyse(original, reply)

    for field in ("deliverable", "core_features"):
        assert find(result, field)[0] == "confirmed"

    budget_status, budget = find(result, "budget")
    assert budget_status == "confirmed", budget.reason
    assert "35000" in budget.value.replace(",", "")
    assert any(
        entry.source == "reply" and entry.supported and "35000" in entry.quote.replace(",", "")
        for entry in budget.evidence
    )

    deadline_status, deadline = find(result, "launch_date")
    assert deadline_status == "confirmed", deadline.reason
    assert "25 days" in deadline.value.casefold()
    assert any(entry.source == "reply" and entry.supported for entry in deadline.evidence)

    feature_status, features = find(result, "core_features")
    assert feature_status == "confirmed", features.reason
    assert "admin panel" in features.value.casefold()
    assert any(
        entry.source == "reply" and entry.supported and "admin panel" in entry.quote.casefold()
        for entry in features.evidence
    )
    assert not any(q.field in {"budget", "launch_date"} for q in result.questions)


def test_library_reply_keeps_browse_public_and_requires_account_for_transactions():
    original = (
        "I need a website for my library. Users should be able to create accounts "
        "and borrow books online. I do not want users to create accounts or log in. "
        "They should also be able to reserve books."
    )
    reply = (
        "Users should be able to browse without logging in, but they must create "
        "an account to borrow or reserve books"
    )
    result = analyse(original, reply)
    status, features = find(result, "core_features")
    assert status == "confirmed", features.reason
    values = features.value.casefold()
    assert "browse without logging in" in values
    # The reply extractor normalizes the action to "borrow books"; original
    # "borrow books online" wording remains in the retained client evidence.
    assert "borrow books" in values
    assert any(
        item.source == "client" and "borrow books online" in item.quote.casefold()
        for item in features.evidence
    )
    assert "reserve books" in values
    assert "must create an account to borrow or reserve books" in values
    assert not any(question.field == "core_features" for question in result.questions)
    assert any(change.field == "core_features" and change.status == "confirmed"
               for change in result.history)


def test_vague_business_request_generates_complete_discovery_questions():
    source = (
        "I need something digital for my business. I want more customers, "
        "better sales and a modern online presence. I don't know exactly "
        "what should be built."
    )
    result = analyse(source)
    status, style = find(result, "design_style")
    assert status == "unclear"
    assert style.value == "modern"
    assert [question.text for question in result.questions] == [
        "What type of business do you operate?",
        "Are you looking for a website, mobile application or another digital solution?",
        "Who are your target customers?",
        "What is the main goal you want the digital solution to achieve?",
        "Do you have an estimated budget or deadline?",
    ]
    assert {question.field for question in result.questions} == {
        "business_type", "deliverable", "target_audience", "business_goal", "budget"
    }

def test_test10_vague_business_request_is_resolved_by_client_reply():
    original = (
        "I need something digital for my business. I want more customers, "
        "better sales and a modern online presence. I don't know exactly "
        "what should be built."
    )
    reply = (
        "I own a small clothing store. I think a website would help customers "
        "see our products. My main goal is to get more online orders. I have "
        "a budget of ₹40,000, but I haven't decided the deadline."
    )
    initial = analyse(original)
    assert {question.field for question in initial.questions} == {
        "business_type", "deliverable", "target_audience", "business_goal", "budget"
    }
    result = analyse(original, reply)
    assert find(result, "business_type")[0] == "confirmed"
    assert "small clothing store" in find(result, "business_type")[1].value.casefold()
    assert find(result, "deliverable")[0] == "confirmed"
    assert find(result, "deliverable")[1].value.casefold() == "website"
    assert find(result, "business_goal")[0] == "confirmed"
    assert "more online orders" in find(result, "business_goal")[1].value.casefold()
    assert find(result, "budget")[0] == "confirmed"
    assert "40,000" in find(result, "budget")[1].value
    assert find(result, "launch_date")[0] == "missing"
    remaining = {question.field for question in result.questions}
    assert remaining == {"target_audience", "launch_date"}
