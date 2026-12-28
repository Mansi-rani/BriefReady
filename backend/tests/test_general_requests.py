from app.config import Settings
from app.schemas import Candidate
from app.services.ai_extractor import FallbackExtractor, LocalExtractor, create_extractor
from app.services.field_rules import field_matches, project_fields
from app.services.quote_checker import build_analysis


def analyse(client_text, reply_text="", project="web"):
    extractor = LocalExtractor()
    return build_analysis(
        client_text,
        reply_text,
        project,
        extractor.extract(client_text, project),
        extractor.extract(reply_text, project) if reply_text else [],
        {},
    )


def by_field(analysis):
    return {
        item.field: item
        for group in (analysis.confirmed, analysis.unclear, analysis.missing)
        for item in group
    }


def test_unfinalized_approximate_budget_is_unclear():
    result = analyse(
        "I need a portfolio website. The budget is around ₹15,000, "
        "but I have not finalized it."
    )
    fields = by_field(result)
    assert "budget" in fields
    assert fields["budget"] in result.unclear
    assert "₹15,000" in fields["budget"].value
    assert any("not finalized" in evidence.statement.lower()
               for evidence in fields["budget"].evidence)


def test_explicit_budget_reply_resolves_prior_estimate():
    client = (
        "I need a portfolio website. The budget is around ₹15,000, "
        "but I have not finalized it."
    )
    reply = "My budget is ₹20,000."
    extractor = LocalExtractor()
    result = build_analysis(
        client, reply, "web",
        extractor.extract(client, "web"),
        extractor.extract(reply, "web"),
        {},
    )
    budget = by_field(result)["budget"]
    assert budget in result.confirmed
    assert budget.value == "₹20,000"
    assert any(e.source == "client" and e.active is False for e in budget.evidence)
    assert any(e.source == "reply" and e.active is True for e in budget.evidence)


def test_four_named_pages_are_extracted_as_page_count():
    text = "I need Home, About, Services and Contact pages."
    matches = list(field_matches("page_count", text))
    assert matches
    result = analyse(text)
    page_count = by_field(result)["page_count"]
    assert page_count in result.confirmed
    assert page_count.value == matches[0].group()


def test_browse_products_and_contact_are_individually_evidenced():
    text = "Customers should be able to browse products and contact us."
    result = analyse(text)
    features = by_field(result)["core_features"]
    assert features in result.confirmed
    quotes = [entry.statement for entry in features.evidence]
    assert any("browse products" in quote.lower() for quote in quotes)
    assert any("contact us" in quote.lower() for quote in quotes)



def test_unlisted_feature_and_non_english_quote_are_preserved_for_review():
    source = "ग्राहक ऑर्डर की स्थिति लाइव देख सकेंगे।"
    candidate = Candidate(
        field="core_features",
        value="ऑर्डर की स्थिति लाइव देख सकेंगे",
        quote=source,
    )
    result = build_analysis(source, "", "web", [candidate], [], {})
    feature = by_field(result)["core_features"]
    assert feature in result.unclear
    assert feature.evidence[0].quote == source
    assert feature.evidence[0].supported is False


def test_tentative_candidate_stays_unclear_without_engine_specific_flags():
    source = "The client may include live delivery tracking."
    candidate = Candidate(
        field="core_features",
        value="delivery tracking",
        quote=source,
        tentative=True,
    )
    result = build_analysis(source, "", "web", [candidate], [], {})
    feature = by_field(result)["core_features"]
    assert feature in result.unclear



def test_auto_mode_uses_local_extractor_when_provider_is_not_configured():
    extractor = create_extractor(Settings(
        extraction_mode="auto",
        anthropic_api_key="",
        claude_model="",
    ))
    assert isinstance(extractor, FallbackExtractor)
    assert extractor.providers == []
    assert extractor.active_engine == "local"



def test_software_and_business_projects_have_supported_requirement_templates():
    assert "platform" in project_fields("software")
    assert "scope" in project_fields("business")
    assert "scope" in project_fields("other")



def test_unapproved_approximate_budget_is_unclear():
    result = analyse(
        "A fitness studio wants a mobile app and website. Their budget is around ₹50,000, "
        "although the owner has not approved it."
    )
    budget = by_field(result)["budget"]
    assert budget in result.unclear
    assert "₹50,000" in budget.value


def test_class_booking_and_attendance_tracking_are_extracted_individually():
    source = (
        "They need user registration, class booking, online payments and attendance tracking."
    )
    result = analyse(source, project="mobile")
    features = by_field(result)["core_features"]
    evidence_values = {entry.value.casefold() for entry in features.evidence}
    assert "class booking" in evidence_values
    assert "attendance tracking" in evidence_values


def test_split_content_responsibilities_are_captured():
    source = (
        "They will provide the logo but expect us to create all other graphics."
    )
    result = analyse(source)
    content = by_field(result)["content_owner"]
    assert content in result.confirmed or content in result.unclear
    assert any("logo" in entry.value.casefold() for entry in content.evidence)
    assert any("graphics" in entry.value.casefold() for entry in content.evidence)


def test_fitness_studio_request_keeps_all_features_budget_and_split_asset_ownership():
    source = (
        "A fitness studio wants a mobile app and website. Initially they requested "
        "delivery in 15 days, but later mentioned 30 days. Their budget is around "
        "₹50,000, although the owner has not approved it. They need user registration, "
        "class booking, online payments and attendance tracking. They will provide "
        "the logo but expect us to create all other graphics."
    )
    result = analyse(source, project="mobile")
    fields = by_field(result)
    budget = fields["budget"]
    assert budget in result.unclear
    assert "₹50,000" in budget.value
    features = fields["core_features"]
    feature_values = {entry.value.casefold() for entry in features.evidence}
    assert {"user registration", "class booking", "online payments", "attendance tracking"} <= feature_values
    content = fields["content_owner"]
    content_values = " ".join(entry.value.casefold() for entry in content.evidence)
    assert "logo" in content_values
    assert "graphics" in content_values



def test_mobile_app_capabilities_and_first_version_ready_deadline_are_extracted():
    source = (
        "I want to build a mobile app for a college library. "
        "Students should be able to search books, check availability and reserve books. "
        "It should support Android and iOS. "
        "We need the first version ready in 6 weeks."
    )
    result = analyse(source, project="mobile")
    fields = by_field(result)

    assert fields["core_features"] in result.confirmed
    feature_values = {
        entry.value.casefold()
        for entry in fields["core_features"].evidence
        if entry.active and entry.supported
    }
    assert {"search books", "check availability", "reserve books"} <= feature_values

    assert fields["launch_date"] in result.confirmed
    assert "6 weeks" in fields["launch_date"].value.casefold()
    assert any("first version ready in 6 weeks" in entry.statement.casefold()
               for entry in fields["launch_date"].evidence)
