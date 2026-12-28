from types import SimpleNamespace

from app.services.dynamic_requirements import include_discovered_features, requirements_from_analysis


def evidence(value, quote, *, supported=True, active=True, source="client", reply_index=None):
    return SimpleNamespace(
        value=value, quote=quote, statement=quote, supported=supported,
        active=active, source=source, reply_index=reply_index,
    )


def brief_field(field, evidence_items, *, conflict=False):
    return SimpleNamespace(field=field, evidence=evidence_items, conflict=conflict)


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



def test_checklist_projection_uses_same_audited_status_and_source_history():
    supported = evidence(
        "online ordering", "We need online ordering.", source="client"
    )
    conflicting = evidence(
        "launch in four weeks", "We can launch in four weeks.",
        source="reply", reply_index=0,
    )
    excluded = evidence(
        "customer login", "We do not need customer login.",
    )
    inactive = evidence(
        "weekly report", "We first asked for a weekly report.",
        active=False, source="reply", reply_index=0,
    )
    result = requirements_from_analysis(analysis(
        confirmed=[brief_field("core_features", [supported, excluded])],
        unclear=[
            brief_field("core_features", [conflicting], conflict=True),
            brief_field("core_features", [inactive]),
        ],
    ))

    by_name = {item["name"]: item for item in result}
    assert by_name["online ordering"]["status"] == "confirmed"
    assert by_name["online ordering"]["history"][0]["quote"] == "We need online ordering."
    assert by_name["launch in four weeks"]["status"] == "unclear"
    assert by_name["customer login"]["status"] == "excluded"
    assert by_name["weekly report"]["status"] == "unclear"
    assert by_name["weekly report"]["history"][0]["active"] is False


def test_checklist_does_not_mark_unsupported_active_evidence_confirmed():
    unsupported = evidence(
        "AI forecasting", "Maybe add AI forecasting later.", supported=False
    )
    result = requirements_from_analysis(analysis(
        unclear=[brief_field("core_features", [unsupported])]
    ))

    assert result[0]["status"] == "unclear"
    assert result[0]["history"][0]["quote"] == "Maybe add AI forecasting later."
