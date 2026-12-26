"""Verify the public BriefReady page and analysis route without an account session."""

import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

base = sys.argv[1].rstrip("/")
host = urlparse(base).netloc


def fetch(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    started = time.perf_counter()
    with urlopen(Request(base + path, data=data, headers=headers), timeout=50) as response:
        if urlparse(response.url).netloc != host:
            raise RuntimeError(f"{path} redirected away from the application")
        body = response.read()
        elapsed = (time.perf_counter() - started) * 1000
        print(f"{path} {response.status} {len(body)} bytes {elapsed:.1f} ms")
        return body


try:
    assert b"BriefReady" in fetch("/"), "The workspace page was not returned."
    fetch("/app.js")
    fetch("/cached-example.js")
    health = json.loads(fetch("/health"))
    print("Health:", health)
    if health.get("build_commit") == "unknown":
        print("Warning: hosting platform did not expose a build commit.")
    result = json.loads(fetch("/analyse", {"client_text": "We need a bakery website with online ordering. Launch in two weeks; launch in two months.", "project_type": "web"}))
    print("Readiness:", result["analysis"]["readiness"])
    assert "percentage" in result["analysis"]["readiness"]
    bakery = json.loads(fetch("/analyse", {"client_text": "We need a website for our bakery. Customers should be able to browse cakes and place orders online. We may add delivery tracking later. We want to launch in three weeks. Our budget is around ₹40,000, but the owner also mentioned ₹60,000. We can provide product photos, but we are not sure who will write the website content. The website should not include a mobile application.", "project_type": "web"}))
    bakery_analysis = bakery["analysis"]
    bakery_fields = {field["field"]: field for group in ("confirmed", "unclear", "missing") for field in bakery_analysis[group]}
    assert bakery_analysis["readiness"] == {"confirmed": 3, "total": 7, "unclear": 2, "missing": 2, "percentage": 42.9}
    assert bakery_fields["deliverable"]["verification"] == "supported"
    assert "delivery tracking" not in bakery_fields["core_features"]["value"].casefold()
    assert bakery_fields["deliverable"]["verification"] == "supported"
    assert "mobile application" not in bakery_fields["deliverable"]["value"].casefold()
    assert bakery_fields["budget"]["conflict"] and bakery_fields["budget"]["verification"] == "unsupported"
    assert bakery_fields["content_owner"]["verification"] == "unsupported"
    assert "not sure who will write" in bakery_fields["content_owner"]["value"].casefold()
    assert "product photos" not in bakery_fields["content_owner"]["value"].casefold()
    assert {question["field"] for question in bakery_analysis["questions"]} == {"budget", "content_owner", "design_style", "page_count"}
    assert bakery_fields["design_style"]["verification"] == "missing"
    assert bakery_fields["page_count"]["verification"] == "missing"
    assert not any("mobile application" in field["value"].casefold() for field in bakery_fields.values())
    updated = json.loads(fetch("/analyse", {
        "client_text": result["client_text"], "project_type": "web",
        "reply_text": "Launch in two months. Budget $5,000.",
    }))
    assert any(field["field"] == "budget" for field in updated["analysis"]["confirmed"])
    assert updated["analysis"]["history"]
    reviewed = json.loads(fetch("/review", {"field": "budget", "request": {
        "client_text": "Budget $5,000.", "reviewed_fields": {"budget": "$5,000"},
        "reviewed_evidence": {"budget": {"source": "client", "quote": "Budget $5,000."}},
    }}))
    assert reviewed["status"] == "confirmed"
except (HTTPError, URLError, RuntimeError, AssertionError, ValueError) as error:
    print("Verification failed:", error)
    sys.exit(1)
