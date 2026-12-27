"""Merge evidence-audited AI feature discoveries into the visible checklist."""


def include_discovered_features(requirements, analysis):
    """Keep novel AI-extracted features visible without trusting unchecked text.

    The canonical brief remains field-based for readiness calculations. This
    companion checklist preserves each distinct feature candidate and its own
    evidence, including features unknown to the local keyword catalogue.
    """
    result = list(requirements)
    seen = {
        (entry.get("name", "").casefold(), history.get("source"),
         history.get("reply_index"), history.get("quote"))
        for entry in result
        for history in entry.get("history", [])
    }

    for group in ("confirmed", "unclear"):
        for field in getattr(analysis, group, []):
            if field.field != "core_features":
                continue
            for evidence in field.evidence:
                value = (evidence.value or "").strip()
                quote = (evidence.quote or "").strip()
                if not value or not quote:
                    continue
                # A field may be Unclear because two individually supported candidates conflict.
                # Never promote either candidate to Confirmed.
                status = "confirmed" if group == "confirmed" and evidence.supported and evidence.active else "unclear"
                key = (value.casefold(), evidence.source, evidence.reply_index, quote)
                if key in seen:
                    continue
                seen.add(key)
                result.append({
                    "name": value,
                    "status": status,
                    "history": [{
                        "status": status,
                        "quote": quote,
                        "source": evidence.source,
                        "reply_index": evidence.reply_index,
                    }],
                })
    return result
