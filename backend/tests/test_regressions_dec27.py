"""Regression coverage for the client-discovery cases reported on 2026-12-27."""

from pydantic import ValidationError
import pytest

from app.schemas import AnalyseRequest
from app.services.ai_extractor import LocalExtractor
from app.services.checklist import build_checklist
from app.services.quote_checker import build_analysis


def analyse(client_text: str, reply_text: str = ""):
    extractor = LocalExtractor()
    return build_analysis(
        client_text,
        reply_text,
        "web",
        extractor.extract(client_text, "web"),
        extractor.extract(reply_text, "web") if reply_text else [],
        {},
    )


def by_field(analysis, status, field):
    return next(item for item in getattr(analysis, status) if item.field == field)


def test_product_browsing_and_contact_are_separate_supported_features():
    result = analyse(
        "I want an online shopping website for my clothing store. "
        "Customers should see products and contact us."
    )
    features = by_field(result, "confirmed", "core_features")
    assert "see products" in features.value.casefold()
    assert "contact us" in features.value.casefold()
    assert len([e for e in features.evidence if e.supported]) >= 2


def test_unfinalized_budget_estimate_is_unclear_with_full_sentence_evidence():
    source = (
        "I need a portfolio website completed in 10 days. "
        "Actually, I may need 3 weeks. "
        "The budget is around ₹15,000, but I have not finalized it."
    )
    result = analyse(source)
    budget = by_field(result, "unclear", "budget")
    assert "15,000" in budget.value
    assert "not finalized" in budget.reason.casefold() or "tentative" in budget.reason.casefold()
    assert any("not finalized" in evidence.quote.casefold() for evidence in budget.evidence)


def test_explicit_budget_reply_resolves_unfinalized_estimate():
    source = (
        "I need a portfolio website completed in 10 days. "
        "Actually, I may need 3 weeks. "
        "The budget is around ₹15,000, but I have not finalized it."
    )
    result = analyse(source, "My budget is ₹20,000.")
    budget = by_field(result, "confirmed", "budget")
    assert "20,000" in budget.value
    assert any(e.source == "reply" and e.supported and e.active for e in budget.evidence)
    assert any(e.source == "client" and not e.active for e in budget.evidence)


def test_named_page_list_is_recognized_as_page_count_evidence():
    result = analyse("I need Home, About, Services and Contact pages.")
    pages = by_field(result, "confirmed", "page_count")
    assert "home" in pages.value.casefold()
    assert "about" in pages.value.casefold()
    assert "services" in pages.value.casefold()
    assert "contact" in pages.value.casefold()
    assert pages.evidence[0].supported


def test_reply_updates_budget_and_page_count_without_erasing_deliverable():
    source = (
        "I need a portfolio website completed in 10 days. "
        "Actually, I may need 3 weeks. "
        "The budget is around ₹15,000, but I have not finalized it."
    )
    reply = (
        "The final deadline is 3 weeks. My budget is ₹20,000. "
        "I need Home, About, Services and Contact pages."
    )
    result = analyse(source, reply)
    assert "portfolio" in by_field(result, "confirmed", "deliverable").value.casefold()
    assert "3 weeks" in by_field(result, "confirmed", "launch_date").value.casefold()
    assert "20,000" in by_field(result, "confirmed", "budget").value
    assert "contact" in by_field(result, "confirmed", "page_count").value.casefold()


def test_blank_client_message_is_rejected_by_api_schema():
    with pytest.raises(ValidationError):
        AnalyseRequest(client_text="   ")


def test_checklist_tracks_product_browsing_contact_and_all_named_pages():
    source = "Customers should see products and contact us. I need Home, About, Services and Contact pages."
    items = build_checklist(source, [])
    names = {item["name"] for item in items}
    assert "Product listings" in names
    assert "Contact" in names
    assert "Home page" in names
    assert "About page" in names
    assert "Services page" in names
