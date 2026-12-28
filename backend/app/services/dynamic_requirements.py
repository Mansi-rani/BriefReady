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



def requirements_from_analysis(analysis):
    """Build the feature checklist from the audited brief, never from a second parser.

    The brief is the source of truth: checklist status and evidence history are
    projections of the same verified Evidence records used for readiness/questions.
    """
    import re

    excluded = re.compile(
        r"\\b(?:not|no|without|remove|cancel|exclude|excludes|excluded|excluding|"
        r"don['’]t|doesn['’]t|won['’]t|nahi)\\b",
        re.I,
    )
    rows = {}
    for group_name in ("confirmed", "unclear"):
        for field in getattr(analysis, group_name, []):
            if field.field != "core_features":
                continue
            for evidence in field.evidence:
                name = (evidence.value or "").strip()
                if not name:
                    continue
                key = " ".join(name.casefold().split())
                row = rows.setdefault(key, {"name": name, "history": [], "_active": []})
                is_excluded = bool(excluded.search(evidence.statement or evidence.quote))
                if not evidence.active:
                    status = "superseded"
                elif is_excluded:
                    status = "excluded"
                elif field.conflict or not evidence.supported:
                    status = "unclear"
                else:
                    status = "confirmed"
                row["history"].append({
                    "status": status,
                    "quote": evidence.quote,
                    "source": evidence.source,
                    "reply_index": evidence.reply_index,
                    "active": evidence.active,
                })
                if evidence.active:
                    row["_active"].append(status)

    result = []
    for row in rows.values():
        active = row.pop("_active")
        if not active:
            row["status"] = "superseded"
        elif "unclear" in active:
            row["status"] = "unclear"
        elif "confirmed" in active:
            row["status"] = "confirmed"
        elif "excluded" in active:
            row["status"] = "excluded"
        else:
            row["status"] = active[-1]
        result.append(row)
    return result
