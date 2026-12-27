from types import SimpleNamespace

from app.services.dynamic_requirements import include_discovered_features


def evidence(value, quote, *, supported=True, active=True, source="client", reply_index=None):
    return SimpleNamespace(
        value=value, quote=quote, statement=quote, supported=supported,
        active=active, source=source, reply_index=reply_index,
    )


def brief_field(field, evidence_items):
    return SimpleNamespace(field=field, evidence=evidence_items)


def analysis(confirmed=(), unclear=()):
    return SimpleNamespace(confirmed=list(confirmed), unclear=list(unclear))


def test_unknown_ai_feature_is_preserved_with_exact_evidence():
    source_quote = "automatically reconcile supplier invoices against purchase orders"
    result = include_discovered_features(
        [],
        analysis(confirmed=[brief_field("core_features", [
            evidence(source_quote, source_quote),
        ])]),
    )

    assert result == [{
        "name": source_quote,
        "status": "confirmed",
        "history": [{
            "status": "confirmed",
            "quote": source_quote,
            "source": "client",
            "reply_index": None,
        }],
    }]


def test_unverified_or_inactive_discovery_is_never_marked_confirmed():
    result = include_discovered_features(
        [],
        analysis(unclear=[brief_field("core_features", [
            evidence("AI demand forecasting", "maybe add AI demand forecasting", supported=False),
            evidence("legacy data migration", "legacy data migration", active=False),
        ])]),
    )

    assert [item["status"] for item in result] == ["unclear", "unclear"]


def test_duplicate_evidence_is_not_added_twice():
    quote = "send a daily stock reconciliation report"
    item = {
        "name": "Daily stock report",
        "status": "confirmed",
        "history": [{
            "status": "confirmed", "quote": quote,
            "source": "client", "reply_index": None,
        }],
    }
    result = include_discovered_features(
        [item],
        analysis(confirmed=[brief_field("core_features", [
            evidence("Daily stock report", quote),
        ])]),
    )

    assert len(result) == 1


def test_non_feature_fields_are_not_added_to_discovery_checklist():
    result = include_discovered_features(
        [],
        analysis(confirmed=[brief_field("budget", [
            evidence("₹40,000", "budget is ₹40,000"),
        ])]),
    )

    assert result == []



def test_conflicting_but_individually_supported_candidates_stay_unclear():
    result = include_discovered_features(
        [],
        analysis(unclear=[brief_field("core_features", [
            evidence("weekly supplier report", "weekly supplier report"),
            evidence("daily supplier report", "daily supplier report"),
        ])]),
    )

    assert [item["status"] for item in result] == ["unclear", "unclear"]
