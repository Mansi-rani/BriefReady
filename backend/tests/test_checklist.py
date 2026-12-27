from app.services.checklist import build_checklist


def get_item(items, name):
    return next(item for item in items if item["name"] == name)


def test_explicit_features_are_confirmed():
    result = build_checklist(
        "We need online ordering and online payments.",
        [],
    )

    assert get_item(result, "Online ordering")["status"] == "confirmed"
    assert get_item(result, "Online payment")["status"] == "confirmed"


def test_excluded_feature_is_not_confirmed():
    result = build_checklist(
        "We do not need online payments.",
        [],
    )

    assert get_item(result, "Online payment")["status"] == "excluded"


def test_uncertain_feature_is_unclear():
    result = build_checklist(
        "We might need a blog section.",
        [],
    )

    assert get_item(result, "Blog")["status"] == "unclear"


def test_deferred_feature_is_deferred():
    result = build_checklist(
        "We may add email notifications in a future version.",
        [],
    )

    assert get_item(result, "Email notifications")["status"] == "deferred"


def test_reply_history_is_preserved():
    result = build_checklist(
        "We need online ordering.",
        ["We also need order tracking."],
    )

    ordering = get_item(result, "Online ordering")
    tracking = get_item(result, "Order tracking")

    assert ordering["status"] == "confirmed"
    assert tracking["status"] == "confirmed"
    assert len(ordering["history"]) == 1
    assert len(tracking["history"]) == 1
def test_competitor_features_are_not_automatically_requested():
    result = build_checklist(
        "Our competitor has a blog section.",
        [],
    )

    assert get_item(result, "Blog")["status"] != "confirmed"


def test_negation_does_not_affect_another_feature():
    result = build_checklist(
        "We need user login but do not need online payments.",
        [],
    )

    assert get_item(result, "User accounts / login")["status"] == "confirmed"
    assert get_item(result, "Online payment")["status"] == "excluded"


def test_may_need_email_notifications_is_unclear():
    result = build_checklist("We may need email notifications, but haven't decided yet.", [])
    assert get_item(result, "Email notifications")["status"] == "unclear"


def test_wholesale_system_features_are_detected_individually():
    result = build_checklist(
        "The system should allow retailers to place orders, track their order status, and download invoices. "
        "I also want it to automatically compare supplier invoices with purchase orders and flag mismatches. "
        "Staff should have different access permissions from administrators.",
        [],
    )
    assert get_item(result, "Order tracking")["status"] == "confirmed"
