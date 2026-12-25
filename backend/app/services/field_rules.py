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
MONEY_AMOUNT = r"(?:(?:n\s*|[$£€₹]\s*)\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?|\b(?:USD|GBP|EUR|INR|Rs\.?)\s*\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?|\b\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?\s*(?:INR|USD|GBP|EUR)\b)"
RANGE_END = r"(?:(?:[$£€₹]|USD|GBP|EUR|INR)\s*)?\d[\d,]*(?:\.\d+)?\s*(?:[kK]|lakhs?|lacs?)?"
RULES = {
    "business_type": FieldRule("Business type", "What type of business do you operate?", 1,
        r"\b(?:(?:small|local|online)\s+)?(?:clothing|fashion|grocery|bakery|restaurant|travel|retail|book|flower|jewellery|electronics|beauty|salon|fitness|education|healthcare)\s+(?:store|shop|business|agency|studio|clinic)\b"),
    "target_audience": FieldRule("Target customers", "Who are your target customers?", 2,
        r"\b(?:target customers?|target audience|customers? aged [^,.;!?]+|students|parents|children|tourists|business owners|professionals|local residents)\b"),
    "business_goal": FieldRule("Business goal", "What is the main goal you want the digital solution to achieve?", 1,
        r"\b(?:more online orders|increase online orders|online orders|more bookings|increase bookings|generate more leads)\b"),
    "deliverable": FieldRule("Deliverable", "What exactly should we deliver?", 1,
        r"\b(?:(?:modern|responsive|new|simple|online|e-commerce|ecommerce|bakery|restaurant|booking|portfolio|business|retail|educational|healthcare|logistics|mobile|brand)\s+){0,3}(?:dental clinic site|clinic website|clinic site|website|web site|web app(?:lication)?|web portal|landing page|online store|admin dashboard|MVP(?:\s+(?:web|mobile)\s+app)?|mobile app(?:lication)?|(?:(?!(?:i|we|you|they|he|she|want|need|would|could|should|please|the|a|an|to|for|and|or|with|our|my|your|their|this|that)\b)[a-z][a-z0-9-]*\s+){1,3}app(?:lication)?|app(?:lication)?|logo|brand identity|branding kit)\b"),
    "core_features": FieldRule("Core features", "Which features or assets are required for the first release?", 1,
        r"\b(?:products aur prices update|update products|update prices|products update|products dekh sakein|products dekh sakte hain|product dekh sakein|online order kar sakein|online order|payment online|mobile mein bhi properly work|mobile support|mobile friendly|update projects|blog section|admin panel|publish articles|downloadable resume|home page|about page|projects page|contact page|home|about|projects?|contact information|contact (?:us|the business|the store)|contact|skills?|online shopping(?: option)?|shopping online|view products?|view (?:the )?products?|view tour packages?|tour packages?|book(?:ing)? (?:the )?(?:tour )?packages? online|booking should be available|contact (?:us|the business|the store)|payment processing|online ordering|online payments?|real[- ]time (?:truck )?tracking|track(?:ing)? trucks in real time|standard reporting|reporting dashboard|analytics dashboard|create (?:(?:a|an)\s+)?(?:user\s+)?accounts?|user (?:login|registration|accounts?)|browse without logging in|logging in|log[- ]?in|borrow(?:ing)? books?(?: online)?|reserve(?:d|s|ing)? books?|book reservations?|booking system|appointment booking|shopping cart|product search|add items? to (?:their|the) cart|add (?:products?|items?) to (?:their|the) cart|push notifications?|maps?|logo design|business cards?|social media templates?|menu management|search functionality|search(?: for)? (?:products?|items?)|inventory management|manage inventory|customer accounts?|file uploads?|browse products?|product browsing|view products?|view (?:the )?products?|contact (?:us|the business|the store)|online shopping(?: option)?|shopping online|payments? (?:on|through|via) (?:the )?website|add (?:items? )?to (?:the )?cart|place orders?|order placement|track deliveries|delivery tracking|order status notifications?|order confirmation notifications?|update order status|manage delivery information|delivery information management|notifications?|product management|order management|manage products|manage orders|inventory|customer login|restaurant listings|(?:basic\s+)?order tracking|(?:UPI\s+)?payment integration|upi|cash on delivery|card payments?|debit cards?|credit cards?)\b"),
    "design_style": FieldRule("Design style", "Which visual direction should we use (for example, minimalist, colourful, or corporate), and do you prefer a light or dark theme?", 3,
        r"\b(?:modern|simple|minimalist|minimal|sleek|clean|bold|elegant|beautiful|friendly|professional|playful|luxury|traditional|dark theme|light theme|dark|light|purple highlights|smooth animations|(?:brand|design) guidelines|https?://[^\s,;]+)\b|\b(?:not decided on|have not decided on|haven't decided on)\s+(?:the\s+)?design\b"),
    "design_reference": FieldRule("Design reference", "Do you have a reference website or design example to share?", 2,
        r"https?://[^\s,;]+"),
    "launch_date": FieldRule("Launch date", "What launch date or deadline should we plan for?", 1,
        rf"\b(?:(?:soon|ASAP|as soon as possible|urgently|sometime next month|{NUMBER}[- ](?:business[- ])?(?:days?|weeks?|months?))|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:,?\s+\d{{4}})?|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?|\d{{4}})(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b",
        r"\b(?:launch|deadline|deliver(?:y)?|due|finish|complete|go live|go-live|release|within|by|need it (?:soon|urgently)|as soon as possible|sometime next month)\b|\b(?:website|project)\b.{0,40}\b(?:days?|din)\b.{0,30}\b(?:mein|me)\s+chahiye\b"),
    "budget": FieldRule("Budget", "What budget or budget range should we work within?", 1,
        rf"(?:(?:around|about|approximately|up to|under|at most)\s+)?(?:\bbetween\s+{MONEY_AMOUNT}\s+and\s+{RANGE_END}|{MONEY_AMOUNT}(?:\s*(?:to|[-–—])\s*{RANGE_END})?)",
        r"\b(?:budget|cost|costs|spend|spending|price|pricing|funding|allocate|allocated|cap)\b"),
    "content_owner": FieldRule("Content ownership", "Who will supply the copy, images, and product descriptions?", 2,
        r"\b(?:we|I|you|our team|your team|the client|client|the agency|agency|the designer|designer)\s+(?:will|shall|must|should|can|need to|are to)\s+(?:provide|supply|write|create|produce|deliver|own|handle|prepare|be responsible for)\s+[^,.;!?]+|\b(?:content|copy|text|photos?|images?|assets?)\s+(?:I|we|hum|client|agency)\s+(?:will\s+)?(?:provide|supply|write|create|produce|deliver|handle)(?:\s+kar(?:enge|unga|ungi))?\b|\b(?:we|our team|I)\s+expect\s+(?:your|the)\s+team\s+to\s+(?:write|create|prepare|produce|provide)\s+[^,.;!?]+"),
    "existing_assets": FieldRule("Existing assets", "Which existing assets do you already have?", 2,
        r"\b(?:we|I)\s+(?:already\s+)?have\s+(?:a\s+)?(?:company\s+)?(?:logo|brand guidelines|brand assets)\b"),
    "page_count": FieldRule("Page count", "How many pages should the website include?", 2,
        rf"\b{NUMBER}\s+(?:web\s+)?pages?\b"),
    "platform": FieldRule("Target platforms", "Should the app support iOS, Android, or both?", 2,
        r"\b(?:both (?:iOS and Android|Android and iOS)|iOS and Android|Android and iOS|both platforms|iOS|Android|cross[- ]platform)\b"),
    "usage": FieldRule("Brand usage", "Where will the brand assets be used?", 2,
        r"\b(?:packaging|print materials|digital marketing|social media|website and print|retail signage|signage|product labels)\b",
        r"\b(?:for|used|usage|across|on|in)\b"),
    "scope": FieldRule("Scope", "Which work is included in and excluded from the scope?", 1,
        r"\bscope\s+(?:includes?|excludes?|is limited to|covers?)\s+[^.;!?\n]+",
        r"\bscope\b"),
    "deferred_scope": FieldRule("Deferred scope", "Which specific advanced features should be postponed to the next version?", 1,
        r"\badvanced features\b"),
    "payment_channel": FieldRule("Payment channel", "Should payments be processed on the website or through WhatsApp?", 1,
        r"\b(?:website|WhatsApp)\s+or\s+(?:through\s+)?(?:WhatsApp|the\s+website|website)\b|\bpayments?\s+(?:should\s+be\s+)?(?:processed|made|taken)\s+(?:on|through|via)\s+(?:the\s+)?(?:website|WhatsApp)\b"),
}

TEMPLATES = {
    "web": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "page_count"),
    "mobile": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "platform"),
    "branding": ("deliverable", "core_features", "design_style", "launch_date", "budget", "content_owner", "usage"),
}
OPTIONAL_FIELDS = ("business_type", "target_audience", "business_goal", "scope", "deferred_scope", "payment_channel", "existing_assets", "design_reference")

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
CONTENT_WORDS = re.compile(r"\b(?:content|copy|text|photos?|photography|images?|assets?|logo|branding|menu|descriptions?)\b", re.I)
FEATURE_LIST = re.compile(r"\b(?:(?:features?|functionality)\s*(?:will include|includes?|are|:)|include(?:\s+(?:my|our))?|must include|should include)\s*([^.;!?\n]+)", re.I)


def explicit_features(text: str):
    """Yield clean feature names from an explicitly requested feature list.

    Stop at a contrastive clause (for example, "..., but we have not decided
    yet") so uncertainty commentary is not mistaken for another feature.
    """
    for match in FEATURE_LIST.finditer(text):
        list_text = re.split(r"\s+but\s+", match.group(1), maxsplit=1, flags=re.I)[0]
        for value in re.split(r",\s*|\s+and\s+", list_text):
            value = re.sub(r"^(?:my|our|the)\s+", "", value.strip(), flags=re.I)
            value = value.strip(" .,:;")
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
        # "Modern online presence" describes the client's broad business goal,
        # not a selected visual direction for the website.
        if field == "design_style" and match.group().casefold() == "modern":
            following_text = text[match.start():match.end() + 32]
            if re.match(r"modern\\s+online\\s+presence\\b", following_text, re.I):
                continue
        if field == "core_features" and match.group().casefold() in {"payment", "payments"}:
            left = max(text.rfind(mark, 0, match.start()) for mark in ".!?;\n") + 1
            ends = [text.find(mark, match.end()) for mark in ".!?;\n" if text.find(mark, match.end()) >= 0]
            clause = text[left:min(ends) if ends else len(text)]
            if re.search(r"\bnot sure\b[\s\S]{0,100}\bpayments?\b[\s\S]{0,100}\b(?:website|WhatsApp)\b[\s\S]{0,60}\bor\b", clause, re.I):
                continue
        if field == "core_features" and re.search(r"\bWhatsApp\b", match.group(), re.I):
            continue
        if field == "core_features" and match.group().casefold() in {"payment", "payments"}:
            if re.match(r"\s+(?:methods?|options?)\b", text[match.end():], re.I):
                continue
        if field == "deliverable" and match.group().casefold() in {"website", "web site"}:
            left = max(text.rfind(mark, 0, match.start()) for mark in ".!?;\n") + 1
            ends = [text.find(mark, match.end()) for mark in ".!?;\n" if text.find(mark, match.end()) >= 0]
            clause = text[left:min(ends) if ends else len(text)]
            if re.search(r"\bpayments?\b", clause, re.I) and re.search(r"\bWhatsApp\b", clause, re.I) and re.search(r"\bor\b", clause, re.I):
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
        if field == "content_owner" and not CONTENT_WORDS.search(match.group()):
            continue
        if field == "platform" and match.group().casefold() in {"android", "ios"}:
            if re.search(r"\b(?:android\s+and\s+ios|ios\s+and\s+android|both\s+platforms)\b", text, re.I):
                continue
        yield match
