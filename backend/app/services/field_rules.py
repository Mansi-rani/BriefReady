"""Project templates and conservative text patterns used by both extractors."""

import re
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class FieldRule:
    label: str
    question: str
    priority: int
    pattern: str
    context: str = ""


NUMBER = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve)"
MONEY_AMOUNT = r"(?:[$£€₹]\s*\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?|\b(?:USD|GBP|EUR|INR|Rs\.?)\s*\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?|\b\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?\s*(?:INR|USD|GBP|EUR)\b)"
RANGE_END = r"(?:(?:[$£€₹]|USD|GBP|EUR|INR)\s*)?\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?"
RULES = {
    "deliverable": FieldRule("Deliverable", "What exactly should we deliver?", 1,
        r"\b(?:(?:modern|responsive|working|new|simple|online|e-commerce|ecommerce|bakery|restaurant|booking|portfolio|business|retail|educational|healthcare|logistics|mobile|brand)\s+){0,3}(?:web[- ]based system|web[- ]based platform|dental clinic site|clinic website|clinic site|website|web site|web app(?:lication)?|web portal|landing page|online store|admin dashboard|software platform|SaaS product|internal tool|business workflow|operations system|API service|CRM|ERP|MVP(?:\s+(?:web|mobile)\s+app)?|mobile app(?:lication)?|(?!(?:we|i|want|need|to|develop|build|create|design|deliver|make|include|includes|including|please|the|a|an|should|must|can|will|launch|first|version)\b)(?:[a-z][a-z0-9-]*\s+){1,3}app(?:lication)?|app(?:lication)?|logo|brand identity|branding kit|source code(?: handover| delivery)?)\b"),
    "core_features": FieldRule("Core features", "Which features or assets are required for the first release?", 1,
        r"\b(?:download invoices?|invoice downloads?|compare supplier invoices? with purchase orders?|reconcile supplier invoices? against purchase orders?|flag (?:invoice )?mismatches?|role[- ]based access|different access permissions|staff permissions|see products|view products|browse products|contact us|contact the store|contact the business|online ordering|online payments?|payment(?: processing)?|real[- ]time (?:truck )?tracking|track(?:ing)? trucks in real time|standard reporting|reporting dashboard|analytics dashboard|user (?:login|registration|accounts?)|log[- ]?in|booking system|appointment booking|class bookings?|attendance tracking|attendance management|shopping cart|product search|add items? to (?:their|the) cart|add (?:products?|items?) to (?:their|the) cart|push notifications?|maps?|logo design|business cards?|social media templates?|menu management|search functionality|search(?: for)? (?:products?|items?)|inventory management|manage inventory|customer accounts?|file uploads?|browse (?:products?|cakes?|items?)|homepage|home page|product catalog(?:ue)?|product browsing|add (?:items? )?to (?:the )?cart|place orders?|order placement|track deliveries|delivery tracking|order status notifications?|order confirmation notifications?|update order status|manage delivery information|delivery information management|notifications?|product management|order management|manage products|manage orders|inventory|customer login|restaurant listings|(?:basic\s+)?order tracking|track(?:ing)? (?:their |the )?orders?|(?:UPI\s+)?payment integration|upi|cash on delivery|card payments?|debit cards?|credit cards?|(?:search|check|reserve|book|track|manage|view|browse|download|upload|compare|filter|sort|create|edit|update|delete|send|receive|schedule|cancel|approve|submit|generate|export|import|share|save|calculate|monitor|report|notify|register|login|log in|sign in|pay|purchase|order|contact)\s+(?:(?!(?:and|or)\b)[a-z][a-z0-9-]*\s+){0,2}(?!(?:and|or)\b)[a-z][a-z0-9-]*)\b"),
    "design_style": FieldRule("Design style", "Can you share brand guidelines or a design reference?", 3,
        r"\b(?:modern|minimalist|minimal|sleek|clean|bold|elegant|beautiful|friendly|professional|playful|luxury|traditional|simple design|simple|(?:brand|design) guidelines|https?://[^\s,;]+)\b"),
    "launch_date": FieldRule("Launch date", "What launch date or deadline should we plan for?", 1,
        rf"\b(?:soon|asap|as soon as possible|urgently|{NUMBER}[- ](?:business[- ])?(?:days?|weeks?|months?)|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:,?\s+\d{{4}})?|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?|\d{{4}})(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b",
        r"\b(?:launch|deadline|deliver(?:y)?|due|finish|complete|completed|completion|go live|go-live|release|ready|within|by|need(?:s)?(?:\s+it)?\s+in|chahiye|soon|asap|urgently)\b"),
    "budget": FieldRule("Budget", "What budget or budget range should we work within?", 1,
        rf"(?:(?:not sure about|unsure about|undecided about|haven't decided on|have not decided on)\s+(?:the\s+)?budget|budget\s+(?:is\s+)?(?:not sure|undecided|not decided|not finali[sz]ed)|(?:(?:around|about|approximately|up to|under|at most)\s+)?(?:\bbetween\s+{MONEY_AMOUNT}\s+and\s+{RANGE_END}|{MONEY_AMOUNT}(?:\s*(?:to|[-–—])\s*{RANGE_END})?))",
        r"\b(?:budget|cost|costs|spend|spending|price|pricing|funding|allocate|allocated|cap|maximum|max)\b"),
    "content_owner": FieldRule("Content ownership", "Who will supply the copy, images, and brand assets?", 2,
        r"\bnot sure who will (?:write|provide|supply|create|prepare)\s+(?:the\s+)?(?:website\s+)?(?:content|copy|text|descriptions?|product information)\b|\b(?:we|I|you|they|our team|your team|the client|client|the agency|agency|the designer|designer)\s+(?:will|shall|must|should|can|need to|are to)\s+(?:provide|supply|write|create|produce|deliver|own|handle|prepare|be responsible for)\s+[^,.;!?]+|\b(?:content|copy|text|photos?|images?|assets?)\s+(?:I|we|hum|client|agency)\s+(?:will\s+)?(?:provide|supply|write|create|produce|deliver|handle)(?:\s+kar(?:enge|unga|ungi))?\b|\b(?:we|our team|I|they|the client|client|owner)\s+expect(?:s)?\s+(?:us|our team|the team|your team|the agency)\s+to\s+(?:write|create|prepare|produce|provide)\s+[^,.;!?]+|\\b(?:but\s+)?expect(?:s)?\s+(?:us|our team|the team|your team|the agency)\s+to\s+(?:write|create|prepare|produce|provide)\s+[^,.;!?]+"),
    "page_count": FieldRule("Page count", "How many pages should the website include?", 2,
        rf"\b{NUMBER}\s+(?:web\s+)?pages?\b|\b(?:home|about|services|contact)(?:\s*,\s*(?:home|about|services|contact)){{1,3}}\s*,?\s+and\s+(?:home|about|services|contact)\s+pages?\b"),
    "platform": FieldRule("Target platforms", "Should the app support iOS, Android, or both?", 2,
        r"\b(?:both (?:iOS and Android|Android and iOS)|iOS and Android|Android and iOS|both platforms|iOS|Android|cross[- ]platform)\b"),
    "usage": FieldRule("Brand usage", "Where will the brand assets be used?", 2,
        r"\b(?:packaging|print materials|digital marketing|social media|website and print|retail signage|signage|product labels)\b",
        r"\b(?:for|used|usage|across|on|in)\b"),
    "scope": FieldRule("Scope", "Which work is included in and excluded from the scope?", 1,
        r"\bscope\s+(?:includes?|excludes?|is limited to|covers?)\s+[^.;!?\n]+",
        r"\bscope\b"),
}

TEMPLATES = {
    "web": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "page_count"),
    "mobile": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "platform"),
    "branding": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "usage"),
    "software": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "platform"),
    "business": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner"),
    "other": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner"),
}
OPTIONAL_FIELDS = ("scope",)

PROJECT_COPY = {
    "mobile": {
        "core_features": ("App features", "Which features are essential for the first app release?"),
        "design_style": ("App design direction", "What visual style or design reference should the app follow?"),
        "content_owner": ("Content and assets", "Who will provide the app copy, images, and other assets?"),
    },
    "branding": {
        "core_features": ("Brand assets", "Which brand assets are needed: logo, colours, typography, guidelines, or templates?"),
        "design_style": ("Brand personality and style", "What brand personality and visual direction should the identity convey?"),
        "content_owner": ("Existing brand materials", "Who will provide existing brand materials, copy, and reference assets?"),
        "usage": ("Brand usage", "Where will the identity be used: digital, print, packaging, signage, or social media?"),
    },
}


def rule_for(field, project_type):
    """Return project-specific labels and clarification prompts."""
    rule = RULES[field]
    label, question = PROJECT_COPY.get(project_type, {}).get(field, (rule.label, rule.question))
    return replace(rule, label=label, question=question)


def project_fields(project_type):
    return TEMPLATES[project_type] + OPTIONAL_FIELDS

STYLE_REFERENCE = re.compile(r"https?://[^\s,;]+|\b(?:brand|design) guidelines\b", re.I)
CONTENT_WORDS = re.compile(r"\b(?:content|copy|text|photos?|photography|images?|assets?|logo|branding|menu|descriptions?|product information)\b", re.I)
FEATURE_LIST = re.compile(r"\b(?:features?|functionality)\s*(?:will include|includes?|are|:)\s*([^.;!?\n]+)", re.I)


def explicit_features(text: str):
    """Yield named features from an explicitly labelled feature list."""
    for match in FEATURE_LIST.finditer(text):
        for value in re.split(r",\s*|\s+and\s+", match.group(1)):
            value = value.strip()
            if 1 < len(value) <= 120:
                yield value


def field_matches(field: str, text: str):
    """Find literal candidates; semantic context is audited against the full quote later.

    Do not discard negative, tentative, or reference mentions here. The quote checker
    needs those candidates to classify them as unclear/excluded rather than silently
    turning them into missing fields. In particular, it validates a candidate against
    candidate.value alone, so context-dependent filters here cause false negatives.
    """
    rule = RULES[field]
    for match in re.finditer(rule.pattern, text, re.I):
        if field == "deliverable" and re.match(r"\s+(?:content|copy|text)\b", text[match.end():], re.I):
            continue
        if field == "deliverable" and match.group().casefold() in {"website", "web site"} and re.match(r"\s+(?:should|must|does|is)\b", text[match.end():], re.I):
            clause_start = max(text.rfind(mark, 0, match.start()) for mark in ".!?;\n") + 1
            if not re.search(r"\b(?:need|want|build|create|design|develop|deliver|make|require)\b", text[clause_start:match.start()], re.I):
                continue
        if field == "deliverable" and match.group().casefold() in {"app", "application"} and text.strip().casefold() != match.group().casefold():
            if not re.search(r"\b(?:need|want|create|design|build|deliver|produce|make)\s+(?:a |an |the )?$", text[:match.start()], re.I):
                continue
        if field == "deliverable" and re.fullmatch(r"(?:[a-z][a-z0-9-]*\s+){1,3}app(?:lication)?", match.group(), re.I):
            # Domain-qualified names such as "food delivery application" are deliverables.
            pass
        if field == "deliverable" and match.group().casefold() == "logo" and text.strip().casefold() != "logo":
            if not re.search(r"\b(?:need|want|create|design|build|deliver|produce|make)\s+(?:a |an |the )?$", text[:match.start()], re.I):
                continue
        if field == "content_owner":
            if not CONTENT_WORDS.search(match.group()):
                continue
            # Supplying product photos does not resolve who will write the website copy.
            # Mirror the browser extractor so asset-only evidence cannot be mistaken
            # for confirmed ownership when the client explicitly says the writer is unknown.
            asset_only = bool(
                re.search(r"\b(?:photos?|photography|images?)\b", match.group(), re.I)
                and not re.search(
                    r"\b(?:content|copy|written text|website text|descriptions?|menu text)\b",
                    match.group(), re.I,
                )
            )
            writer_uncertain = bool(re.search(
                r"\bnot sure who will (?:write|provide|supply|create|prepare)\s+"
                r"(?:the\s+)?(?:website\s+)?(?:content|copy|text|descriptions?|product information)\b",
                text, re.I,
            ))
            if asset_only and writer_uncertain:
                continue
        if field == "platform" and match.group().casefold() in {"android", "ios"}:
            if re.search(r"\b(?:android\s+and\s+ios|ios\s+and\s+android|both\s+platforms)\b", text, re.I):
                continue
        yield match
