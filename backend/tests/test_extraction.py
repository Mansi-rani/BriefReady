import json
from types import SimpleNamespace

import pytest

from app.schemas import BriefField, Candidate, Evidence
from app.services.ai_extractor import ClaudeExtractor, ExtractionError, LocalExtractor
from app.services.field_rules import TEMPLATES
from app.services.quote_checker import build_analysis, merge_reply, quote_span
from app.services.dynamic_requirements import requirements_from_analysis
from tests.benchmark import DATASET, evaluate


def analyse(text, reply="", project="web", reviewed=None):
    extractor = LocalExtractor()
    return build_analysis(text, reply, project, extractor.extract(text, project),
                          extractor.extract(reply, project) if reply else [], reviewed or {})


def test_literal_quote_matching():
    assert quote_span("We need a\n bakery website.", "a bakery website").group() == "a\n bakery website"
    assert quote_span("A bakery website", "a bakery website") is None


def test_claude_adapter_validates_provider_output_without_a_live_call():
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.model, extractor.max_tokens = "test-model", 100
    response = SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps({"candidates": [
        {"field": "deliverable", "value": "website", "quote": "website"}]}))])
    extractor.client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: response))
    assert extractor.extract("We need a website.", "web")[0].field == "deliverable"
    response.content[0].text = "not valid JSON"
    with pytest.raises(ExtractionError):
        extractor.extract("We need a website.", "web")


@pytest.mark.parametrize(
    "provider_status, expected_status",
    [(429, 429), (401, 502), (403, 502), (500, 503)],
)
def test_claude_provider_failures_return_safe_actionable_errors(
    monkeypatch, provider_status, expected_status
):
    from app.services import ai_extractor

    monkeypatch.setattr(ai_extractor, "_CLAUDE_REQUESTS_USED", 0)

    class ProviderError(Exception):
        status_code = provider_status

    def fail_request(**kwargs):
        raise ProviderError("private provider detail")

    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.max_requests = 10
    extractor.client = SimpleNamespace(messages=SimpleNamespace(create=fail_request))
    extractor.model, extractor.max_tokens = "test-model", 100

    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")

    assert error.value.status_code == expected_status
    assert "private provider detail" not in str(error.value)
    assert "Claude" in str(error.value)


def test_unverified_and_unsupported_candidates_are_not_confirmed():
    text = "We need a bakery website."
    candidates = [Candidate(field="budget", value="$5,000", quote="$5,000"),
                  Candidate(field="launch_date", value="two weeks", quote="bakery website"),
                  Candidate(field="budget", value="website", quote="bakery website")]
    analysis = build_analysis(text, "", "web", candidates, [], {})
    assert not analysis.confirmed
    assert {item.field for item in analysis.unclear} == {"budget", "launch_date"}


def test_tentative_and_negated_statements_are_unclear():
    analysis = analyse("Maybe we need a website. We don't need online ordering.")
    assert {item.field for item in analysis.unclear} == {"deliverable", "core_features"}

    
def test_bakery_discovery_separates_tentative_excluded_and_unknown_scope():
    text = (
        "We need a website for our bakery. Customers should be able to browse cakes "
        "and place orders online. We may add delivery tracking later. "
        "We want to launch in three weeks. Our budget is around ₹40,000, "
        "but the owner also mentioned ₹60,000. We can provide product photos, "
        "but we are not sure who will write the website content. "
        "The website should not include a mobile application."
    )
    analysis = analyse(text)
    confirmed = {item.field: item for item in analysis.confirmed}
    unclear = {item.field: item for item in analysis.unclear}

    assert "website" in confirmed["deliverable"].value.casefold()
    assert "mobile application" not in confirmed["deliverable"].value.casefold()
    assert "deliverable" not in unclear

    features = confirmed["core_features"]
    assert "browse cakes" in features.value.casefold()
    assert "place orders" in features.value.casefold()
    assert "delivery tracking" not in features.value.casefold()

    assert "launch_date" in confirmed
    assert "budget" in unclear and unclear["budget"].conflict
    assert "content_owner" in unclear
    assert "not sure who will write" in unclear["content_owner"].value.casefold()

    question_fields = {question.field for question in analysis.questions}
    assert {"budget", "content_owner"} <= question_fields
    assert "deliverable" not in question_fields


def test_reply_resolves_conflict_and_preserves_source():
    analysis = analyse("We need a website. Launch in two weeks; launch in two months.", "Launch in two months.")
    date = next(item for item in analysis.confirmed if item.field == "launch_date")
    assert any(entry.source == "reply" and entry.active for entry in date.evidence)
    assert any(entry.source == "client" and not entry.active for entry in date.evidence)
    assert "launch_date" in analysis.changed_fields


def test_reply_keeps_existing_deliverable_and_features():
    analysis = analyse("We need a bakery website with online ordering.",
                       "Follow brand guidelines. We will provide logo assets. Add payment processing.")
    confirmed = {item.field: item for item in analysis.confirmed}
    assert "website" in confirmed["deliverable"].value
    assert "online ordering" in confirmed["core_features"].value
    assert "payment processing" in confirmed["core_features"].value
    assert confirmed["design_style"].value == "brand guidelines"


def test_budget_range_is_one_value_and_not_a_conflict():
    analysis = analyse("We need a website. Budget between $4,000 and $6,000.")
    budget = next(item for item in analysis.confirmed if item.field == "budget")
    assert "between" in budget.value and not budget.conflict


def test_unrecognized_feature_requires_human_review():
    text = "We need a website with a loyalty points programme."
    candidates = [Candidate(field="core_features", value="loyalty points programme", quote="loyalty points programme")]
    analysis = build_analysis(text, "", "web", candidates, [], {})
    assert next(item for item in analysis.unclear if item.field == "core_features").value == "loyalty points programme"


def test_manual_review_is_explicit_and_templates_differ():
    analysis = analyse("We need a mobile app for iOS and Android.", project="mobile", reviewed={"budget": "$3,000"})
    assert analysis.readiness.total == len(TEMPLATES["mobile"])
    assert next(item for item in analysis.unclear if item.field == "budget").reviewed
    assert "platform" in {item.field for item in analysis.confirmed}
    assert "page_count" not in {item.field for item in analysis.missing}


def test_reply_history_uses_latest_value():
    extractor = LocalExtractor()
    first, second, last = "Launch in two weeks.", "Launch in three weeks.", "Launch in four weeks."
    analysis = build_analysis(first, last, "web", extractor.extract(first, "web"), extractor.extract(last, "web"), {},
                              [(second, extractor.extract(second, "web"))])
    assert next(item for item in analysis.confirmed if item.field == "launch_date").value == "four weeks"


def test_dataset_is_complete_and_labels_are_valid():
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    assert len(cases) == len({case["id"] for case in cases}) == 21
    assert sum(case["group"] == "ordinary" for case in cases) == 10
    assert sum(case["group"] == "adversarial" for case in cases) == 11
    for case in cases:
        confirmed, unclear, conflicts = map(set, (case["confirmed"], case["unclear"], case["conflicts"]))
        assert not confirmed & unclear
        assert confirmed | unclear <= set(TEMPLATES["web"])
        assert conflicts <= unclear


def test_benchmark_thresholds():
    result = evaluate()
    assert result["false_confirmed_rate"] <= 0.05, result["label_differences"]
    assert result["missing_recall"] >= 0.80, result["label_differences"]
    assert result["conflict_recall"] >= 0.85, result["label_differences"]


@pytest.mark.parametrize("project,text,field", [
    ("mobile", "We need a mobile app for iOS and Android.", "platform"),
    ("branding", "We need a brand identity for packaging.", "usage"),
])
def test_project_templates(project, text, field):
    assert field in {item.field for item in analyse(text, project=project).confirmed}


def test_negated_currency_budget_is_not_confirmed():
    analysis = analyse("The website should not launch before March. Budget is not $5000.")
    assert "budget" not in {item.field for item in analysis.confirmed}
    budget = next(item for item in analysis.unclear if item.field == "budget")
    assert "$5000" in budget.value


def test_bare_reply_resolves_an_unanswered_launch_date_question():
    analysis = analyse(
        "We need a bakery website. Launch in two weeks; launch after two months.",
        "two weeks",
    )
    launch = next(item for item in analysis.confirmed if item.field == "launch_date")
    assert launch.value == "two weeks"
    assert any(item.source == "reply" and item.active for item in launch.evidence)
    assert "launch_date" in analysis.changed_fields


def test_approximate_inr_budget_is_unclear_and_content_owner_is_confirmed():
    analysis = analyse(
        "We need a dental clinic website. Budget around 40k INR. I will provide the content."
    )
    fields = {
        item.field: item
        for group in (analysis.confirmed, analysis.unclear, analysis.missing)
        for item in group
    }
    assert "40k INR" in fields["budget"].value
    assert fields["budget"] in analysis.unclear
    assert "I will provide the content" in fields["content_owner"].value
    assert fields["content_owner"] in analysis.confirmed

def test_claude_request_cap_blocks_provider_calls(monkeypatch):
    from app.services import ai_extractor

    monkeypatch.setattr(ai_extractor, "_CLAUDE_REQUESTS_USED", 1)
    extractor = ClaudeExtractor.__new__(ClaudeExtractor)
    extractor.max_requests = 1
    with pytest.raises(ExtractionError) as error:
        extractor.extract("We need a website.", "web")
    assert error.value.status_code == 429
    assert "request cap" in str(error.value).lower()

def test_exploratory_dental_site_and_reversed_content_owner_are_extracted():
    analysis = analyse("Need a dental clinic site. Content I will provide. Budget approx 40k INR.")
    confirmed = {item.field: item.value for item in analysis.confirmed}
    assert "dental clinic site" in confirmed["deliverable"].lower()
    assert "content" in confirmed["content_owner"].lower()


def test_launch_restriction_is_not_misreported_as_launch_date():
    analysis = analyse("Website should not go live before 15 March.")
    assert "launch_date" not in {item.field for item in analysis.confirmed}
    assert "launch_date" in {item.field for item in analysis.unclear}


def test_hindi_negation_excludes_ios_but_keeps_android():
    analysis = analyse("Need an Android app, iOS bilkul nahi.", project="mobile")
    platform = next(item for item in analysis.confirmed if item.field == "platform")
    assert "Android" in platform.value
    assert "iOS" not in platform.value


def test_hinglish_content_owner_phrase_is_detected():
    analysis = analyse("haan 40k ke aas paas, INR. Content hum provide karenge.")
    content = next(item for item in analysis.confirmed if item.field == "content_owner")
    assert "hum provide karenge" in content.value.lower()


def test_vague_soon_deadline_and_undecided_budget_are_unclear():
    analysis = analyse(
        "I need a website for my bakery. I want it soon, but I'm not sure about the budget yet."
    )
    unclear = {item.field: item for item in analysis.unclear}
    assert "soon" in unclear["launch_date"].value.casefold()
    assert "not sure about the budget" in unclear["budget"].value.casefold()
    assert {question.field for question in analysis.questions} >= {"launch_date", "budget"}
    assert "launch_date" not in {item.field for item in analysis.missing}
    assert "budget" not in {item.field for item in analysis.missing}


def test_local_extractor_recognises_web_based_system_and_wholesale_features():
    from app.services.ai_extractor import LocalExtractor

    source = (
        "I need a web-based system for retailers. The system should allow retailers to place orders, "
        "track their order status, and download invoices. I also want it to automatically compare "
        "supplier invoices with purchase orders and flag mismatches. Staff should have different "
        "access permissions from administrators. We may need email notifications."
    )
    candidates = LocalExtractor().extract(source, "software")
    by_field = {}
    for candidate in candidates:
        by_field.setdefault(candidate.field, []).append(candidate.value.casefold())

    assert any("web-based system" in value for value in by_field.get("deliverable", []))
    assert any("download invoices" in value for value in by_field.get("core_features", []))
    assert any("compare supplier invoices" in value for value in by_field.get("core_features", []))
    assert any("flag mismatches" in value for value in by_field.get("core_features", []))
    assert any("access permissions" in value for value in by_field.get("core_features", []))



def test_tentative_duplicate_reply_does_not_downgrade_confirmed_features():
    original_evidence = [
        Evidence(
            quote="Customers should be able to place orders online.",
            statement="Customers should be able to place orders online.",
            value="place orders",
            source="client",
            supported=True,
        ),
        Evidence(
            quote="Customers should be able to place orders and pay online.",
            statement="Customers should be able to place orders and pay online.",
            value="online payments",
            source="client",
            supported=True,
        ),
    ]
    original = BriefField(
        field="core_features",
        label="Core features",
        value="place orders; online payments",
        evidence=original_evidence,
        verification="supported",
    )
    # A later reply can mention the same payment requirement in a preference
    # sentence. If that extraction is tentative, it must not erase stronger
    # evidence already present in the original client request.
    reply = BriefField(
        field="core_features",
        label="Core features",
        value="online payments",
        evidence=[
            Evidence(
                quote="For online payments, I prefer Razorpay.",
                statement="For online payments, I prefer Razorpay.",
                value="online payments",
                source="reply",
                reply_index=0,
                supported=False,
            )
        ],
        verification="unsupported",
    )

    status, merged = merge_reply(
        "core_features",
        ("confirmed", original),
        ("unclear", reply),
    )

    assert status == "confirmed"
    assert "place orders" in merged.value
    assert "online payments" in merged.value
    assert any(item.source == "client" and item.supported and item.active
               for item in merged.evidence)


def test_explicit_client_reply_resolves_deadline_and_budget_conflicts():
    analysis = analyse(
        "We need a website. Complete it within 10 days. "
        "The budget is around ₹25,000, but it is not finalised.",
        "Let's finalise the deadline as 3 weeks. My maximum budget is ₹30,000.",
    )
    confirmed = {item.field: item for item in analysis.confirmed}
    assert confirmed["launch_date"].value == "3 weeks"
    assert confirmed["budget"].value == "₹30,000"
    assert all(
        not (entry.source == "client" and entry.active)
        for field in ("launch_date", "budget")
        for entry in confirmed[field].evidence
    )
    assert "launch_date" in analysis.changed_fields
    assert "budget" in analysis.changed_fields
    assert not any(item.field in {"launch_date", "budget"} for item in analysis.unclear)



def test_candidate_contract_has_no_engine_specific_verification_flag():
    assert "semantic" not in Candidate.model_fields
    candidate = Candidate(
        field="core_features",
        value="online ordering",
        quote="We need a website with online ordering.",
    )
    assert Candidate.model_validate(candidate.model_dump()) == candidate


def test_same_candidate_contract_produces_same_audit_across_extractor_paths():
    source = "We need a website with online ordering."
    local_candidates = LocalExtractor().extract(source, "web")
    normalized_ai_candidates = [
        Candidate(field="deliverable", value="website", quote=source),
        Candidate(field="core_features", value="online ordering", quote=source),
    ]
    local_result = build_analysis(source, "", "web", local_candidates, [], {})
    ai_result = build_analysis(source, "", "web", normalized_ai_candidates, [], {})

    def snapshot(result):
        return {
            status: {
                item.field: (
                    item.value,
                    item.verification,
                    [(entry.quote, entry.value, entry.supported) for entry in item.evidence],
                )
                for item in getattr(result, status)
            }
            for status in ("confirmed", "unclear", "missing")
        }

    assert snapshot(local_result) == snapshot(ai_result)


def test_bare_budget_reply_is_attached_to_conversation_and_resolves_conflict():
    analysis = analyse(
        "We need a website. Budget ₹20,000; budget ₹30,000.",
        "₹35,000",
    )
    budget = next(item for item in analysis.confirmed if item.field == "budget")
    assert budget.value == "₹35,000"
    assert any(
        entry.source == "reply" and entry.reply_index == 0 and entry.active
        for entry in budget.evidence
    )
    assert "budget" in analysis.changed_fields
    change = next(item for item in analysis.history if item.field == "budget")
    assert any(entry.source == "reply" for entry in change.evidence)


def test_change_history_records_new_evidence_even_when_status_is_unchanged():
    analysis = analyse(
        "We need a website with online ordering.",
        "We also need email notifications.",
    )
    feature_change = next(item for item in analysis.history if item.field == "core_features")
    assert feature_change.previous_status == "confirmed"
    assert feature_change.status == "confirmed"
    assert any(entry.source == "reply" for entry in feature_change.evidence)


def test_checklist_is_derived_from_the_same_verified_feature_evidence():
    analysis = analyse(
        "We need a website with online ordering. We may add delivery tracking later."
    )
    checklist = requirements_from_analysis(analysis)
    by_name = {item["name"].casefold(): item for item in checklist}
    assert by_name["online ordering"]["status"] == "confirmed"
    assert by_name["delivery tracking"]["status"] == "unclear"
    assert all(item["history"] for item in checklist)


@pytest.mark.parametrize(
    "project,source",
    [
        ("web", "We need a website with online ordering."),
        ("mobile", "We need a mobile application for iOS and Android."),
        ("branding", "We need a brand identity for packaging."),
        ("software", "We need an ERP system."),
        ("business", "We need a business workflow."),
        ("other", "We need a logo."),
    ],
)
def test_shared_audit_covers_every_project_template(project, source):
    analysis = analyse(source, project=project)
    assert analysis.readiness.total == len(TEMPLATES[project])
    assert "deliverable" in {item.field for item in analysis.confirmed}
    assert not (
        {item.field for item in analysis.confirmed}
        & {item.field for item in analysis.unclear}
    )
    assert all(question.field in TEMPLATES[project] for question in analysis.questions)



def test_local_engine_surfaces_novel_capabilities_for_shared_human_review():
    source = (
        "We need a SaaS product with loyalty points, referral rewards, "
        "and an AI-generated weekly sales summary."
    )
    candidates = LocalExtractor().extract(source, "software")
    novel = {
        candidate.value.casefold()
        for candidate in candidates
        if candidate.field == "core_features"
    }
    assert {"loyalty points", "referral rewards", "ai-generated weekly sales summary"} <= novel

    analysis = build_analysis(source, "", "software", candidates, [], {})
    feature_field = next(
        item for item in analysis.unclear + analysis.confirmed
        if item.field == "core_features"
    )
    assert {"loyalty points", "referral rewards"} <= {
        entry.value.casefold() for entry in feature_field.evidence
    }
    assert all(entry.quote in source for entry in feature_field.evidence)



def test_explicit_bare_deadline_correction_uses_prior_conversation_state():
    analysis = analyse(
        "We need a website. The agreed launch deadline is 2 weeks.",
        "Actually, 3 weeks.",
    )
    launch = next(item for item in analysis.confirmed if item.field == "launch_date")
    assert launch.value == "3 weeks"
    assert any(
        entry.source == "reply" and entry.active and entry.value == "3 weeks"
        for entry in launch.evidence
    )
    assert "launch_date" in analysis.changed_fields


def test_auto_mode_prefers_gemini_then_groq_then_local(monkeypatch):
    from app.services import ai_extractor

    monkeypatch.setattr(ai_extractor, "OpenAICompatibleExtractor",
                        lambda settings, provider: SimpleNamespace(provider=provider))
    settings = SimpleNamespace(
        extraction_mode="auto", gemini_api_key="g", gemini_model="gm",
        groq_api_key="q", groq_model="qm",
        anthropic_api_key="", claude_model=""
    )
    result = ai_extractor.create_extractor(settings)
    assert [name for name, _ in result.providers] == ["gemini", "groq"]


def test_fallback_extractor_uses_groq_when_gemini_fails():
    from app.services.ai_extractor import FallbackExtractor

    class Fails:
        def extract_many(self, sources, project_type):
            raise ExtractionError("provider unavailable")

    class Works:
        question_suggestions = []
        def extract_many(self, sources, project_type):
            return [[Candidate(field="deliverable", value="website", quote="website")]]

    fallback = FallbackExtractor([("gemini", Fails()), ("groq", Works())])
    result = fallback.extract_many(["We need a website."], "web")
    assert fallback.active_engine == "groq"
    assert result[0][0].value == "website"


def test_fallback_extractor_uses_local_when_all_providers_fail():
    from app.services.ai_extractor import FallbackExtractor

    class Fails:
        def extract_many(self, sources, project_type):
            raise ExtractionError("provider unavailable")

    fallback = FallbackExtractor([("gemini", Fails()), ("groq", Fails())])
    fallback.extract_many(["We need a bakery website."], "web")
    assert fallback.active_engine == "local"



def test_style_modifier_on_requested_deliverable_is_confirmed_with_evidence():
    source = "I need a modern bakery website with online ordering."
    analysis = analyse(source)
    style = next(item for item in analysis.confirmed if item.field == "design_style")
    assert style.value.casefold() == "modern"
    assert any("modern" in evidence.quote.casefold() for evidence in style.evidence)
    assert style.verification == "supported"


def test_vague_style_preference_without_a_requested_design_remains_unclear():
    analysis = analyse("We want something clean and modern.")
    assert "design_style" not in {item.field for item in analysis.confirmed}


def test_reply_resolution_supersedes_rejected_deadline_and_preserves_specific_deliverable():
    analysis = analyse(
        "I need a modern bakery website with online ordering. "
        "Launch in two weeks; launch in two months.",
        "Launch in one month instead of two weeks.",
    )
    confirmed = {item.field: item for item in analysis.confirmed}
    launch = confirmed["launch_date"]
    deliverable = confirmed["deliverable"]

    assert launch.value == "one month"
    assert launch.conflict is False
    assert any(entry.source == "reply" and entry.active and entry.value == "one month"
               for entry in launch.evidence)
    assert not any(entry.source == "reply" and entry.active and entry.value == "two weeks"
                   for entry in launch.evidence)
    assert "modern" in deliverable.value.casefold()
    assert "website" in deliverable.value.casefold()
    assert "launch" not in deliverable.reason.casefold()


def test_clear_content_owner_reply_resolves_prior_uncertainty_and_keeps_history():
    analysis = analyse(
        "I need a modern bakery website. I am not sure who will write the website content.",
        "I will provide all product photos and my team will write the website content.",
    )
    content = next(item for item in analysis.confirmed if item.field == "content_owner")

    assert "my team will write" in content.value.casefold()
    assert content.verification == "supported"
    assert any(entry.source == "reply" and entry.active and entry.supported
               for entry in content.evidence)
    assert any(entry.source == "client" and not entry.active
               for entry in content.evidence)
    assert "assigns responsibility" in content.reason.casefold()


def test_field_specific_evidence_reasons_describe_the_supported_claim():
    analysis = analyse(
        "I need a modern bakery website with online ordering. "
        "Customers should be able to pay online. Launch in three weeks. "
        "Budget ₹50,000. I will provide the website content.",
    )
    fields = {item.field: item for item in analysis.confirmed}
    assert "deliverable" in fields["deliverable"].reason.casefold()
    assert "requested features" in fields["core_features"].reason.casefold()
    assert "launch" in fields["launch_date"].reason.casefold()
    assert "budget" in fields["budget"].reason.casefold()
    assert "responsibility" in fields["content_owner"].reason.casefold()


def test_generic_deliverable_request_is_not_a_separate_feature():
    analysis = analyse("Create a restaurant website.")
    assert "deliverable" in {item.field for item in analysis.confirmed}
    assert "core_features" not in {item.field for item in analysis.confirmed}
    feature = next(item for item in analysis.unclear if item.field == "core_features")
    assert "deliverable rather than a separate feature" in feature.reason
