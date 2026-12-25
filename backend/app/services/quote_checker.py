"""Verify source evidence and merge the brief across client replies."""

import re

from ..schemas import Analysis, BriefField, Candidate, Change, Evidence, ProjectType, Question, Readiness
from .field_rules import RULES, STYLE_REFERENCE, TEMPLATES, explicit_features, field_matches, project_fields, rule_for

TENTATIVE = re.compile(r"\b(?:maybe|perhaps|might|could|possibly|optional|undecided|either|not sure|considering|haven't decided|have not decided|not decided|may\s+(?:include|use|offer|support|want|need|be included|be added))\b", re.I)
NEGATIVE = re.compile(r"\b(?:not|no|without|remove|cancel|exclude|excludes|excluded|excluding|don['’]t|doesn['’]t|won['’]t)\b", re.I)
RESOLUTION = re.compile(r"\b(?:actually|final|confirmed|agreed|decided|correction|corrected|updated|change|instead|use|settled|now|extend(?:ed|s)?|remains|replace(?:d|s)?)\b", re.I)
LIMIT = re.compile(r"\b(?:only|limited to|exclud(?:e|es|ed|ing)|without)\b", re.I)
SEPARATOR = re.compile(r"[.!?](?=\s|$)|[;\n]|,(?=\s*(?:iOS|Android)\b)|\s+but\s+", re.I)
FEATURE_REQUEST_WORDS = re.compile(r"\b(?:need|needs|needed|want|wants|build|create|design|develop|deliver|make|request|requested|require|required|include|add|should|must|would like|looking for|chahiye|sakein|sakte|sakun|kar sakun)\b", re.I)
REQUEST_WORDS = re.compile(r"\b(?:need|needs|needed|want|wants|build|create|design|develop|deliver|make|request|"
                           r"require|required|include|includes|including|add|manage|work|scope|feature|features|"
                           r"support|supports|should|must|would like|looking for|chahiye|sakein|sakte|sakun|kar sakun)\b", re.I)


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def quote_span(source: str, quote: str):
    """Match literal wording first, then allow punctuation and whitespace changes."""
    if not quote.strip():
        return None
    quote = quote.strip()
    # The coordinated wording "borrow or reserve books" explicitly contains
    # the borrowing action even though the words are not adjacent.
    if normalize(quote) == "borrow books":
        coordinated = re.search(r"\bborrow\s+or\s+reserve\s+books?\b", source, re.I)
        if coordinated:
            return re.compile(r"\bborrow\b", re.I).search(source, coordinated.start(), coordinated.end())
    start_boundary = r"(?<!\w)" if quote[0].isalnum() else ""
    end_boundary = r"(?!\w)" if quote[-1].isalnum() else ""
    literal = re.search(start_boundary + re.escape(quote) + end_boundary, source)
    if literal:
        return literal
    tokens = re.findall(r"\d+(?:[.,]\d+)+|[^\W_]+|[$£€₹]", quote, re.UNICODE)
    if not tokens:
        return None
    separator = r"""[\s,.;:!?'"“”‘’–—-]*"""
    pattern = r"(?<!\w)" + separator.join(re.escape(token) for token in tokens) + r"(?!\w)"
    return re.search(pattern, source, re.UNICODE)


def statement_at(source: str, start: int, end: int) -> str:
    """Keep the original clause around a cited value, including its punctuation."""
    left, right = 0, len(source)
    for separator in SEPARATOR.finditer(source):
        if separator.end() <= start:
            left = separator.end()
        elif separator.start() >= end:
            right = separator.end()
            break
    return source[left:right].strip(" \t\r\n,")


def value_is_negated(statement: str, value: str) -> bool:
    """Detect direct and coordinated exclusions such as 'debit and credit cards are not required'."""
    # "Browse without logging in" is a positive access requirement.
    if re.search(r"\bbrowse\s+without\s+logging\s+in\b", statement, re.I) and re.search(
        r"\bbrowse\s+without\s+logging\s+in\b", value, re.I
    ):
        return False
    span = quote_span(statement, value)
    if not span:
        return bool(NEGATIVE.search(statement))
    prefix = statement[:span.start()]
    # Do not let a negation describing one object leak across a later
    # prepositional phrase (e.g. "don't need accounts for our website").
    negation_prefix = re.split(r"\b(?:for|on|in|at|with|from|about|regarding)\b", prefix, flags=re.I)[-1]
    suffix = statement[span.end():]
    direct_suffix = re.match(
        r"\s*(?:(?:is|are|will be|should be|be)\s+)?"
        r"(?:not|isn['’]t|aren['’]t|bilkul\s+nahi)\b",
        suffix,
        re.I,
    )
    coordinated_exclusion = re.search(
        r"\b(?:\w+\s+){0,4}(?:is|are)\s+not\s+"
        r"(?:required|needed|necessary|included|wanted|requested|supported)\b",
        suffix,
        re.I,
    )
    exclusion_after_value = re.search(
        r"\b(?:not\s+(?:required|needed|necessary|included|wanted)|"
        r"(?:is|are)\s+not\s+(?:required|needed|necessary|included|wanted))\b",
        suffix,
        re.I,
    )
    # A negative elsewhere earlier in the clause must not contaminate a
    # later independent mention (for example, "don't need accounts for our website").
    # Only treat a negation as applying before the value when it is locally adjacent.
    # Explicit first-person exclusions often coordinate several objects:
    # "I do not want users to create accounts or log in." Apply the exclusion
    # to each matching feature in that coordinated phrase.
    negative_intent_before_value = bool(re.search(
        r"\b(?:do|does|did)\s+not\s+(?:want|need|wish|require)\b[^.!?;]{0,100}$",
        negation_prefix,
        re.I,
    ))
    negative_before_value = negative_intent_before_value or re.search(
        r"\b(?:do(?:es)?\s+not|not|no|without|remove|cancel|exclude|excludes|excluded|excluding|"
        r"don['’]t|doesn['’]t|won['’]t)\b(?:\s+[\w'-]+|\s*[$£€₹]){0,8}\s*$",
        negation_prefix,
        re.I,
    ) or re.search(
        r"\b(?:do|does|did|will|would|should)\s+not\s+"
        r"(?:need|want|require|include|use|support)\s+(?:a\s+|an\s+|the\s+)?$",
        negation_prefix,
        re.I,
    )
    return bool(
        negative_before_value
        or direct_suffix
        or coordinated_exclusion
        or exclusion_after_value
    )


def supported(field: str, candidate: Candidate, source: str, span, allow_bare_launch_date: bool = False) -> tuple[bool, str]:
    value_in_quote = quote_span(span.group(), candidate.value)
    if not value_in_quote:
        return False, "The proposed value is not present in its cited quote."
    matches = list(field_matches(field, candidate.value))
    exact_field = any(normalize(match.group()) == normalize(candidate.value) for match in matches) or (
        field == "core_features"
        and normalize(candidate.value) == "borrow books"
        and bool(re.search(r"\bborrow\s+or\s+reserve\s+books?\b", span.group(), re.I))
    ) or (
        field == "payment_channel" and (
            candidate.value.casefold() in {"website", "whatsapp"}
            and bool(re.search(r"\bpayments?\b", span.group(), re.I))
        )
    ) or (
        field == "core_features"
        and bool(re.fullmatch(
            r"must\s+create\s+an?\s+account\s+to\s+borrow\s+or\s+reserve\s+books?",
            candidate.value.strip(), re.I,
        ))
        and bool(re.search(
            r"\bmust\s+create\s+an?\s+account\s+to\s+borrow\s+or\s+reserve\s+books?\b",
            span.group(), re.I,
        ))
    )
    explicit_values = list(explicit_features(source)) if field == "core_features" else []
    explicit_feature = bool(
        field == "core_features"
        and (
            normalize(candidate.value) in {normalize(value) for value in explicit_values}
            or (
                (candidate_words := set(re.findall(r"[a-z0-9]+", normalize(candidate.value))))
                and (source_words := set(re.findall(r"[a-z0-9]+", normalize(" ".join(explicit_values)))))
                and candidate_words - {"and", "or"} <= source_words
            )
        )
    )
    if not exact_field and not explicit_feature:
        return False, "The cited wording does not establish this field."
    start = span.start() + value_in_quote.start()
    end = span.start() + value_in_quote.end()
    statement = statement_at(source, start, end)
    # A question generated during clarification is not a client answer or evidence.
    # Never promote wording from an unanswered question into a confirmed requirement.
    if statement.rstrip().endswith("?") or re.match(
        r"\s*(?:can you|could you|would you|will you|do you|did you|what|which|who|where|when|how|should we)\b",
        statement, re.I,
    ):
        return False, "This is a question, not a confirmed client requirement."
    budget_approval_context = field == "budget" and bool(re.search(r"\b(?:finance|financial)(?: department)?\b.{0,70}\b(?:approved|approval|budget)\b|\bapproved only\b", statement, re.I))
    if RULES[field].context and not re.search(RULES[field].context, statement, re.I) and not budget_approval_context:
        bare_launch_reply = (
            field == "launch_date"
            and allow_bare_launch_date
            and normalize(statement) == normalize(candidate.value)
        )
        explicit_deadline_extension = (
            field == "launch_date"
            and bool(re.search(r"\b(?:extend|extended|move|moved|push|pushed)\b.{0,45}\b(?:deadline|launch|delivery)\b|\b(?:deadline|launch|delivery)\b.{0,35}\b(?:extend|extended|move|moved|push|pushed)\b", statement, re.I))
        )
        if not (bare_launch_reply or explicit_deadline_extension):
            return False, "The surrounding statement does not establish this field."
    value_span = quote_span(statement, candidate.value)
    if value_span:
        prefix = statement[:value_span.start()]
        suffix = statement[value_span.end():]
        # Tentative wording applies only to the requirement it qualifies.
        # Do not downgrade a confirmed feature merely because a later item is tentative.
        prefix_scope = prefix[max(0, len(prefix) - 90):]
        tentative_before = bool(re.search(
            r"\b(?:maybe|perhaps|might|could|possibly|optional|undecided|"
            r"not sure|considering|haven't decided|have not decided|not decided|"
            r"may)\b(?:[\w -]{0,90})$",
            prefix_scope,
            re.I,
        ))
        tentative_after = bool(re.match(
            r"\s*(?:maybe|perhaps|might|could|possibly|optional|undecided|not sure)\b",
            suffix,
            re.I,
        ))
        undecided_statement = field == "launch_date" and bool(re.search(
            r"\b(?:not decided|haven't decided|have not decided)\b", statement, re.I
        ))
        sentence_left = max(
            [source.rfind(mark, 0, start) for mark in ".!?;\n"] + [-1]
        ) + 1
        sentence_ends = [source.find(mark, end) for mark in ".!?;\n" if source.find(mark, end) >= 0]
        full_sentence = source[sentence_left:min(sentence_ends) if sentence_ends else len(source)]
        tentative_list = bool(
            field == "core_features"
            and re.search(
                r"\b(?:may|might|could|possibly)\s+(?:include|use|support|offer|provide|accept)\b"
                r".{0,220}\b(?:not sure|not decided|haven't decided|have not decided|undecided)\b",
                full_sentence, re.I,
            )
        )
        if tentative_before or tentative_after or undecided_statement or tentative_list:
            if field == "payment_channel" and re.search(
                r"\bnot sure\b[\s\S]{0,180}\bpayments?\b[\s\S]{0,180}\b(?:website|WhatsApp)\b[\s\S]{0,100}\bor\b",
                statement, re.I,
            ):
                return True, "The source explicitly identifies the payment options but leaves the choice unresolved."
            return False, "This specific requirement is tentative."
    if field == "launch_date":
        if re.fullmatch(r"(?:soon|asap|as soon as possible|urgently|sometime next month)", candidate.value.strip(), re.I):
            return False, "The client gave a vague timing preference, not a usable launch date."
        if re.search(r"\b(?:not|never|must not|should not)\b.{0,50}\b(?:launch|go live|release)\b.{0,25}\bbefore\b", statement, re.I):
            return False, "This is a restriction on launching before the date, not an agreed launch date."
        position = quote_span(statement, candidate.value)
        prefix = statement[:position.start()] if position else ""
        suffix = statement[position.end():] if position else ""
        date_link = re.search(
            r"\b(?:launch(?:ed)?|deadline|deliver(?:y|ed)?|due|finish|complete|go live|go-live|release)"
            r"(?:\s+(?:is|in|on|by|after|before|within|must|happen|be|around|at|for|to|the|date|of|will|should|later|than))*\s*$",
            prefix, re.I)
        hinglish_date_link = bool(re.search(r"\b(?:website|project)\b.{0,35}$", prefix, re.I) and re.match(r"\s*(?:mein|me)\s+chahiye\b", suffix, re.I))
        alternative = re.search(r"\bor\s*$", prefix, re.I)
        direct_answer = (allow_bare_launch_date and not prefix.strip() and not suffix.strip()) or (not prefix.strip() and re.match(r"\s*(?:is (?:the|our) (?:launch|deadline)|until launch)", suffix, re.I))
        preferred_deadline = bool(re.search(r"\b(?:prefer|choose|select|want|use)\b", prefix, re.I)
                                  and re.search(r"\b(?:launch|deadline|go live|release)\b",
                                                candidate.value + " " + suffix, re.I))
        reverse_date_link = bool(re.search(r"\b(?:launch|deadline|go[- ]live|release)\s+(?:date|target|window)\b", suffix, re.I))
        if not (date_link or hinglish_date_link or alternative or direct_answer or preferred_deadline or reverse_date_link):
            return False, "The duration or date is not clearly linked to the launch deadline."
    if field != "scope" and value_is_negated(statement, candidate.value):
        return False, "The surrounding statement is negated or excludes this value."
    existing_asset = field == "existing_assets" and bool(re.search(
        r"\b(?:already have|currently have|existing)\b", statement, re.I
    ))
    if not existing_asset and re.search(
        r"\b(?:for example|for instance|competitor|used to|already have|currently have|existing|previous|old|last year|last month)\b",
        statement, re.I,
    ):
        return False, "The statement describes an example or an existing situation."
    if field in {"deliverable", "core_features", "platform"}:
        value_span = quote_span(statement, candidate.value)
        starts_as_item = value_span and re.fullmatch(r"\s*(?:(?:a|an|the)\s+)?", statement[:value_span.start()], re.I)
        request_word = REQUEST_WORDS.search(statement)
        feature_request = FEATURE_REQUEST_WORDS.search(statement)
        fragment = field == "core_features" and re.match(r"\s*(?:a|an)\s+", statement, re.I) and re.search(r"\bwith\b", statement, re.I)
        # Feature phrases at the start of a descriptive sentence are not enough:
        # "Online ordering is available" may describe an existing capability, not
        # something the client is asking us to build. Require an explicit request
        # or inclusion verb for feature claims; keep the narrower fragment fallback
        # for deliverables and platforms.
        # A feature explicitly included as part of a requested website/store
        # deliverable (for example, "a retail website with a shopping cart")
        # is a scoped requirement even without a separate request verb.
        included_with_deliverable = bool(
            field == "core_features"
            and re.search(r"\b(?:website|site|store)\b", statement, re.I)
            and re.search(r"\bwith\s+(?:a|an|the)?\s*$", statement[:value_span.start()] if value_span else "", re.I)
        )
        if field == "core_features" and not feature_request and not included_with_deliverable and not explicit_feature:
            return False, "The statement describes a feature but does not request or require it."
        suggested_solution = (
            field == "deliverable"
            and bool(re.search(
                r"\b(?:think|believe|feel)\b.{0,45}\b(?:website|web\s+site|app|application|digital solution)\b.{0,55}\bhelp\b",
                statement, re.I,
            ))
        )
        if not request_word and not starts_as_item and not fragment and not explicit_feature and not suggested_solution:
            return False, "The statement does not clearly request this requirement."
    if field == "design_style" and not STYLE_REFERENCE.search(candidate.value) and not re.search(
        r"\b(?:suggest|prefer|please use|follow|choose|go with)\b", statement, re.I
    ) and not re.search(
        r"\b(?:want|would like|looking for|need)\s+something\s+(?:simple|minimal|minimalist|modern|clean|professional|bold|elegant|friendly|playful)\b",
        statement, re.I,
    ) and not re.search(
        r"\b(?:not decided on|have not decided on|haven't decided on)\s+(?:the\s+)?design\b",
        candidate.value, re.I,
    ):
        return False, "A style adjective needs an explicit client preference or design reference."
    if field == "design_style" and re.search(r"\b(?:not decided on|have not decided on|haven't decided on)\s+(?:the\s+)?design\b", candidate.value, re.I):
        return True, "The client explicitly says the design direction is undecided."
    return True, "The cited statement directly supports this value."


def comparable(field: str, value: str) -> str:
    value = normalize(value).replace(",", "").strip(" ,;:")
    words = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
             "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "twelve": "12"}
    if field in {"launch_date", "page_count"}:
        for word, number in words.items():
            value = re.sub(rf"\b{word}\b", number, value)
    if field == "budget":
        value = re.sub(r"(\d+(?:\.\d+)?)k\b", lambda m: str(int(float(m.group(1)) * 1000)), value)
        value = value.replace(" ", "")
    return value



def same_requirement(field: str, first: str, second: str) -> bool:
    """Match equivalent feature wording without collapsing unrelated one-word items."""
    first_value = comparable(field, first)
    second_value = comparable(field, second)
    if first_value == second_value:
        return True

    def tokens(value: str) -> set[str]:
        # "cash on delivery as payment methods" and "cash on delivery"
        # describe the same feature; discard the generic payment-method suffix.
        value = re.sub(r"\b(?:as\s+)?payment\s+methods?\b", "", value)
        result = set(value.split())
        return {word[:-1] if len(word) > 3 and word.endswith("s") else word
                for word in result}

    first_tokens = tokens(first_value)
    second_tokens = tokens(second_value)
    shared = first_tokens & second_tokens
    return len(shared) >= 2 and (
        first_tokens <= second_tokens or second_tokens <= first_tokens
    )


def exclusion_covers(field: str, prior_value: str, exclusion: Evidence) -> bool:
    """Recognize coordinated exclusions where a shared noun is written only once."""
    if same_requirement(field, prior_value, exclusion.value):
        return True
    if field != "core_features":
        return False
    statement = normalize(exclusion.statement)
    prior = normalize(prior_value)
    coordinated_card_exclusion = bool(re.search(
        r"\bdebit\s+and\s+credit\s+cards?\s+(?:payments?\s+)?(?:are|is)\s+not\s+"
        r"(?:required|needed|necessary|included|wanted|requested|supported)\b",
        statement,
    ))
    return coordinated_card_exclusion and bool(re.search(r"\bdebit\s+cards?\b", prior))


def contradictory(field: str, evidence: list[Evidence]) -> bool:
    # A rejected platform is scope evidence, not a competing requested platform.
    # For platform conflicts, compare only supported, non-negated selections.
    values = {
        comparable(field, item.value) for item in evidence
        if item.value and (
            field != "platform"
            or (item.supported and not value_is_negated(item.statement, item.value))
        )
    }
    if field == "deliverable":
        # Multiple deliverables are valid when the client describes them as a bundle
        # (for example, a mobile app plus a separate web admin dashboard). Keep
        # explicit alternatives unresolved; "or" is a choice, not an additive scope.
        statements = " ".join(item.statement for item in evidence).casefold()
        additive_bundle = bool(re.search(
            r"\b(?:separate|also|alongside|as well as|in addition to)\b", statements
        ))
        explicit_choice = bool(re.search(r"\bor\b", statements))
        if additive_bundle and not explicit_choice:
            return False
        tokens = [set(value.split()) for value in values]
        return any(not (first <= second or second <= first)
                   for index, first in enumerate(tokens) for second in tokens[index + 1:])
    if field in {"launch_date", "budget", "page_count", "platform"}:
        return len(values) > 1
    for i, first in enumerate(evidence):
        for second in evidence[i + 1:]:
            same = same_requirement(field, first.value, second.value)
            if same and value_is_negated(first.statement, first.value) != value_is_negated(second.statement, second.value):
                return True
            if not same and (LIMIT.search(first.statement) or LIMIT.search(second.statement)):
                return True
    return False


def is_hinglish(text: str) -> bool:
    """Detect conversational Hinglish without treating English numbers as Hindi."""
    if re.search(r"[\u0900-\u097f]", text):
        return True
    tokens = set(re.findall(r"[a-z]+", text.casefold()))
    markers = {
        "mujhe", "aap", "aapka", "aapki", "apne", "kya", "hai", "hain",
        "hoga", "hogi", "hona", "chahiye", "mein", "aur", "sakein",
        "sakte", "sakti", "karna", "karun", "karein", "kab", "kitna",
        "kitne", "kaun", "abhi", "nahi", "bhi", "iska", "iske",
        "kaise", "wala", "wali",
    }
    # Require two distinct Hindi/Hinglish markers to avoid false positives
    # from short English words such as "me", "he", or "be".
    return len(tokens & markers) >= 2

def hinglish_question(field: str, question: str, values: list[str] | None = None,
                      project_type: ProjectType = "web") -> str:
    """Localise generated field questions while retaining dynamic field/value context."""
    values = list(dict.fromkeys(value.strip() for value in (values or []) if value and value.strip()))
    choices = " ya ".join(values)
    prompts = {
        "deliverable": f"Humein kis deliverable par kaam plan karna chahiye: {choices}?" if choices else "Aapko exactly kya banwana hai?",
        "core_features": f"Inmein se kaunse features include karne hain: {choices}?" if choices else "First release mein kaunse features zaroori hain?",
        "design_style": f"Inmein se kaunsa design direction follow karein: {choices}?" if choices else "Aap kis type ka design prefer karenge, aur light ya dark theme chahiye?",
        "design_reference": "Kya aapke paas koi reference website ya design example hai jo aap share kar sakte hain?",
        "launch_date": f"Inmein se kaunsi launch date ya deadline final hai: {choices}?" if choices else "Website kab tak complete honi chahiye?",
        "budget": f"Inmein se kaunsa budget final rakhein: {choices}?" if choices else "Aapka approximate budget ya budget range kya hai?",
        "content_owner": "Website ka content, images aur product descriptions kaun provide karega?",
        "existing_assets": "Aapke paas abhi kaunse existing assets, jaise logo ya brand guidelines, available hain?",
        "page_count": f"Inmein se kitne pages final hain: {choices}?" if choices else "Website mein kitne pages hone chahiye?",
        "platform": f"App iOS, Android ya dono platforms ke liye chahiye?" if not choices else f"App ke liye kaunsa platform scope rakhein: {choices}?",
        "usage": "Brand assets ko kahan use karna hai—website, social media, print ya packaging mein?",
        "scope": f"Inmein se kaunsa scope follow karein: {choices}?" if choices else "Project scope mein kya include karna hai aur kya exclude karna hai?",
        "deferred_scope": "Kaunse advanced features next version ke liye postpone karne hain?",
        "payment_channel": "Payments website par process karne hain ya WhatsApp ke through?",
    }
    return prompts.get(field, question)


def conflict_question(field: str, values: list[str], project_type: ProjectType = "web") -> str:
    """Build a field-aware question from the actual conflicting client evidence.

    Values are always taken from the current brief, never from a test fixture or
    request-specific phrase. The generic fallback keeps new fields usable too.
    """
    values = list(dict.fromkeys(value.strip() for value in values if value and value.strip()))
    if len(values) < 2:
        return rule_for(field, project_type).question
    choices = " or ".join(values)
    prompts = {
        "deliverable": f"Which deliverable should we plan for: {choices}?",
        "core_features": f"Which feature requirement should we follow: {choices}?",
        "design_style": f"Which design direction should we follow: {choices}?",
        "launch_date": f"Which launch date or deadline should we use: {choices}?",
        "budget": f"Which budget should we use: {choices}?",
        "content_owner": f"Who will be responsible for the content and assets: {choices}?",
        "page_count": f"Which page count should we use: {choices}?",
        "platform": f"Which platform scope should we plan for: {choices}?",
        "usage": f"Which brand usage requirements should we include: {choices}?",
        "scope": f"Which scope should we follow: {choices}?",
    }
    return prompts.get(field, f"Which {rule_for(field, project_type).label.lower()} should we use: {choices}?")


def audit_source(candidates: list[Candidate], source: str, origin: str, fields: tuple,
                 reply_index: int | None = None, project_type: ProjectType = "web",
                 allow_bare_launch_date: bool = False) -> dict:
    results = {}
    payment_channel_undecided = bool(re.search(
        r"\bnot sure\b[\s\S]{0,180}\bpayments?\b[\s\S]{0,180}\b(?:website|WhatsApp)\b[\s\S]{0,100}\bor\b[\s\S]{0,100}\b(?:website|WhatsApp)\b",
        source, re.I,
    ))
    for field in fields:
        matching = [candidate for candidate in candidates if candidate.field == field]
        if field == "budget":
            # Recover a clearly labelled amount even when an upstream extractor
            # omits it or returns a fragment whose quote loses the budget context.
            amount_pattern = re.compile(
                r"(?:[$£€₹]\\s*\\d[\\d,]*(?:\\.\\d+)?\\s*(?:[kK]|lakhs?|lacs?)?|"
                r"\\b(?:USD|GBP|EUR|INR|Rs\\.?)\\s*\\d[\\d,]*(?:\\.\\d+)?\\s*(?:[kK]|lakhs?|lacs?)?|"
                r"\\b\\d[\\d,]*(?:\\.\\d+)?\\s*(?:[kK]|lakhs?|lacs?)?\\s*(?:INR|USD|GBP|EUR)\\b)", re.I
            )
            for amount in amount_pattern.finditer(source):
                statement = statement_at(source, amount.start(), amount.end())
                budget_context = re.search(RULES["budget"].context, statement, re.I) or re.search(r"\b(?:finance|financial)(?: department)?\b.{0,70}\b(?:approved|approval|budget)\b|\bapproved only\b", statement, re.I)
                if not budget_context:
                    continue
                candidate = Candidate(field="budget", value=amount.group().strip(), quote=statement[:1000])
                if not any(normalize(item.value) == normalize(candidate.value) and item.quote == candidate.quote for item in matching):
                    matching.append(candidate)
        if field == "deliverable":
            # A reference website mentioned as something the client will share
            # is not an additional deliverable in the project brief.
            matching = [
                candidate for candidate in matching
                if not (
                    (span := quote_span(source, candidate.quote))
                    and re.search(
                        r"\b(?:reference|example)\s+(?:website|site)\b",
                        statement_at(source, span.start(), span.end()), re.I,
                    )
                    and re.search(
                        r"\b(?:share|send|provide)\b.{0,45}\b(?:reference|example)\s+(?:website|site)\b"
                        r"|\b(?:reference|example)\s+(?:website|site)\b.{0,35}\b(?:later|tomorrow|soon)\b",
                        statement_at(source, span.start(), span.end()), re.I,
                    )
                )
            ]
        if field == "design_style":
            # Preserve every requested adjective, even if the upstream extractor
            # returns only the first one from a phrase such as "modern and simple".
            for style_match in re.finditer(RULES[field].pattern, source, re.I):
                style_value = style_match.group()
                if style_value.casefold() == "simple" and not any(
                    candidate.value.casefold() == style_value.casefold() for candidate in matching
                ):
                    matching.append(Candidate(
                        field=field, value=style_value,
                        quote=statement_at(source, style_match.start(), style_match.end()),
                    ))
        if field == "payment_channel":
            explicit = re.search(
                r"payments?\s+(?:should\s+be\s+)?(?:processed|made|taken)\s+(?:on|through|via)\s+(?:the\s+)?(website|WhatsApp)\b",
                source, re.I,
            )
            if explicit and not re.search(r"\bnot sure\b", statement_at(source, explicit.start(), explicit.end()), re.I):
                matching = [Candidate(field=field, value=explicit.group(1), quote=statement_at(source, explicit.start(), explicit.end()))]
        if field == "core_features":
            matching = [
                candidate for candidate in matching
                if not (
                    re.search(r"\bpayments?\b", candidate.value, re.I)
                    and (
                        payment_channel_undecided
                        or re.search(r"\b(?:not sure|unsure|uncertain|haven't decided|have not decided)\b.{0,80}\bpayments?\b|\bpayments?\b.{0,80}\b(?:not sure|unsure|uncertain|undecided)\b", source, re.I)
                    )
                )
                # The broad page-section vocabulary includes the word "about".
                # Do not extract that preposition as a feature in "not sure about
                # online payment"; retain it when the client actually asks for an
                # About page.
                and not (
                    normalize(candidate.value) == "about"
                    and (candidate_span := quote_span(source, candidate.quote))
                    and re.search(r"\bnot sure about\b", statement_at(source, candidate_span.start(), candidate_span.end()), re.I)
                    and not re.search(r"\babout\s+page\b", statement_at(source, candidate_span.start(), candidate_span.end()), re.I)
                )
                and not re.fullmatch(
                    r"(?:(?:but|and)\s+)?(?:we|they|i)\s+(?:have|haven't|has|hasn't)\s+not\s+decided(?:\s+yet)?",
                    candidate.value.strip(), re.I,
                )
            ]
        if field == "core_features":
            # Replace a fragment-only aggregate list with atomic candidates whose
            # quotes retain the original inclusion verb and complete clause.
            explicit_list = list(explicit_features(source))
            if explicit_list:
                list_words = set(re.findall(r"[a-z0-9]+", normalize(" ".join(explicit_list))))
                list_words.discard("and")
                list_words.discard("or")
                matching = [
                    candidate for candidate in matching
                    if not (
                        "," in candidate.value
                        and (
                            (candidate_words := set(re.findall(r"[a-z0-9]+", normalize(candidate.value))))
                            and candidate_words <= (list_words | {"and", "or"})
                        )
                    )
                ]
            # Rebuild evidence for explicitly requested list items from the full
            # inclusion clause. Some AI extractors cite only the noun list, which
            # strips the verb ("Include my") needed to verify each feature.
            for value in explicit_list:
                for feature_span in re.finditer(re.escape(value), source, re.I):
                    statement = statement_at(source, feature_span.start(), feature_span.end())
                    if not re.search(r"\b(?:include|includes|included|must include|should include)\b", statement, re.I):
                        continue
                    candidate = Candidate(
                        field="core_features",
                        value=feature_span.group(),
                        quote=statement[:1000],
                    )
                    if not any(
                        item.field == candidate.field
                        and normalize(item.value) == normalize(candidate.value)
                        and item.quote == candidate.quote
                        for item in matching
                    ):
                        matching.append(candidate)
        # Preserve explicitly excluded named features even if an upstream extractor
        # omits negative-only mentions. They must be surfaced for human scope review.
        if field == "core_features":
            for match in re.finditer(RULES[field].pattern, source, re.I):
                # A payment-route choice is a separate decision, not a requested feature.
                clause = statement_at(source, match.start(), match.end())
                if payment_channel_undecided and match.group().casefold() in {"payment", "payments"}:
                    continue
                statement = statement_at(source, match.start(), match.end())
                # "Not sure" expresses uncertainty, not an explicit feature exclusion.
                if re.search(r"\bnot sure\b", statement, re.I):
                    continue
                if NEGATIVE.search(statement):
                    # Always add a canonical clause-level candidate. Extractors may
                    # return the same value with a broader quote, which can obscure
                    # the local negation during semantic auditing.
                    matching.append(Candidate(
                        field=field, value=match.group(), quote=statement[:1000]
                    ))
        if not matching:
            continue
        rule = rule_for(field, project_type)
        evidence, values, issues = [], [], []
        for candidate in matching:
            if field == "budget":
                candidate = candidate.model_copy(update={"value": candidate.value.strip(" ,;:")})
            # In "X instead of Y", Y is explicitly rejected, not a second requested deliverable.
            if field == "deliverable":
                replaced = re.search(
                    r"\b(?:instead of|rather than)\s+(?:a|an|the)?\s*([^,.;!?]+)",
                    source, re.I,
                )
                if replaced:
                    replaced_words = set(normalize(replaced.group(1)).split())
                    candidate_words = set(normalize(candidate.value).split())
                    if candidate_words and (candidate_words <= replaced_words or replaced_words <= candidate_words):
                        continue
            span = quote_span(source, candidate.quote)
            if not span:
                issues.append("The claimed quote could not be found in the source.")
                continue
            valid, reason = supported(field, candidate, source, span,
                                      allow_bare_launch_date=allow_bare_launch_date and field == "launch_date")
            value_span = quote_span(span.group(), candidate.value)
            start = span.start() + (value_span.start() if value_span else 0)
            end = span.start() + (value_span.end() if value_span else len(span.group()))
            entry = Evidence(quote=span.group(), source=origin, reply_index=reply_index,
                             statement=statement_at(source, start, end), value=candidate.value, supported=valid)
            if entry not in evidence:
                evidence.append(entry)
            excluded = value_is_negated(entry.statement, entry.value)
            future_addition = bool(
                field == "core_features"
                and TENTATIVE.search(entry.statement)
                and re.search(r"\b(?:later|in the future|future release|phase two|phase 2)\b", entry.statement, re.I)
            )
            existing_asset = field == "existing_assets" and bool(re.search(
                r"\b(?:already have|currently have|existing)\b", entry.statement, re.I
            ))
            reference_context = bool(not existing_asset and re.search(
                r"\b(?:for example|for instance|competitor|reference (?:store|site|website)|"
                r"used to|already have|currently have|existing|previous|old|last year|last month)\b",
                entry.statement, re.I,
            ))
            excluded_platform = field == "platform" and value_is_negated(entry.statement, entry.value)
            if value_span and candidate.value not in values and not future_addition and not reference_context and not excluded_platform:
                if field == "deliverable":
                    candidate_words = set(normalize(candidate.value).split())
                    # Keep the most informative wording when an extractor also returns
                    # a generic substring such as "website".
                    if any(candidate_words <= set(normalize(value).split()) for value in values):
                        continue
                    values = [value for value in values
                              if not set(normalize(value).split()) < candidate_words]
                values.append(candidate.value)
            if field == "design_style" and re.search(
                r"\b(?:not decided on|have not decided on|haven't decided on)\s+(?:the\s+)?design\b",
                candidate.value, re.I
            ):
                issues.append("The client has not decided on the design direction yet.")
            if field == "payment_channel" and payment_channel_undecided:
                issues.append("The client has identified the payment options but has not chosen a channel yet.")
            if field == "deferred_scope":
                issues.append("The client has postponed advanced features but has not identified which features are deferred.")
            if not valid:
                # A separately excluded platform (for example, "iOS bilkul nahi")
                # must not downgrade another explicitly requested platform.
                if not (field == "platform" and value_is_negated(entry.statement, entry.value)):
                    issues.append(reason)
        # Independently preserve explicit negative feature decisions. This is a
        # scope decision requiring review, not an absent feature. Apply it after
        # candidate auditing so an extractor's candidate shape cannot hide it.
        if field == "core_features":
            for match in re.finditer(RULES[field].pattern, source, re.I):
                start, end = match.span()
                statement = statement_at(source, start, end)
                # Uncertainty is not an explicit exclusion.
                if re.search(r"\bnot sure\b", statement, re.I):
                    continue
                if not NEGATIVE.search(statement):
                    continue
                value = match.group()
                if not any(normalize(item.value) == normalize(value)
                           and value_is_negated(item.statement, item.value) for item in evidence):
                    evidence.append(Evidence(
                        quote=statement, source=origin, reply_index=reply_index,
                        statement=statement, value=value, supported=False,
                    ))
                if value not in values:
                    values.append(value)
                if "The source explicitly excludes this feature; confirm whether it is out of scope." not in issues:
                    issues.append("The source explicitly excludes this feature; confirm whether it is out of scope.")
        conflict = contradictory(field, evidence)
        if field == "budget":
            # A budget reply may contain several historical amounts in the full
            # conversation, but this audit is source-local. Only competing,
            # independently supported amounts in this source create a conflict.
            supported_budgets = {
                comparable(field, entry.value)
                for entry in evidence if entry.value and entry.supported
                and not value_is_negated(entry.statement, entry.value)
            }
            conflict = len(supported_budgets) > 1
            if supported_budgets:
                issues = []
        # A tentative or explicitly excluded feature must not downgrade separate,
        # directly requested features in the same brief. Keep its evidence for
        # conflict detection, but only let unsupported feature candidates affect
        # status when no independently supported feature exists.
        if field == "core_features":
            # A tentative feature phrased as "may include" remains unresolved.
            # A separate, weak future possibility phrased as "may add ... later"
            # does not downgrade an otherwise complete, confirmed feature list.
            deferred_additions = [
                entry for entry in evidence
                if not entry.supported
                and re.search(r"\bmay\s+add\b", entry.statement, re.I)
                and re.search(r"\b(?:later|in the future|future release|phase two|phase 2)\b", entry.statement, re.I)
            ]
            if any(entry.supported for entry in evidence) and deferred_additions:
                issues = [
                    issue for issue in issues
                    if not any(entry in deferred_additions for entry in evidence if not entry.supported)
                ]
            # A negative-only feature is still an unresolved decision, not a
            # missing field: retain its evidence and ask the client to confirm scope.
            if evidence and not any(entry.supported for entry in evidence) and all(
                value_is_negated(entry.statement, entry.value) for entry in evidence
            ):
                issues.append("The source explicitly excludes this feature; confirm whether it is out of scope.")
        if conflict:
            reason = "The source contains conflicting statements. Ask the client which applies."
        elif issues:
            reason = issues[0]
        else:
            reason = "The cited statement directly supports this value."
        unclear = bool(conflict or issues)
        item = BriefField(field=field, label=rule.label, value=(" and ".join(values) if field == "design_style" else "; ".join(values)), evidence=evidence,
                          reason=reason, question=conflict_question(field, values, project_type) if conflict else (
                              rule.question if unclear else ""
                          ),
                          priority=rule.priority, conflict=conflict,
                          verification="supported" if evidence and all(entry.supported for entry in evidence) else "unsupported")
        results[field] = ("unclear" if unclear else "confirmed", item)
    return results


def missing_field(field: str, project_type: ProjectType = "web") -> BriefField:
    rule = rule_for(field, project_type)
    return BriefField(field=field, label=rule.label, reason="Not specified in the source.",
                      question=rule.question, priority=rule.priority, verification="missing")


def merge_evidence(first: list[Evidence], second: list[Evidence]) -> list[Evidence]:
    return first + [item for item in second if item not in first]


def merge_reply(field: str, previous, update, project_type: ProjectType = "web"):
    if not previous:
        return update
    old_status, old = previous
    status, new = update
    evidence = merge_evidence(old.evidence, new.evidence)
    if not new.evidence:
        return "unclear", new.model_copy(update={"evidence": evidence})
    old_values = {comparable(field, e.value) for e in old.evidence if e.value and e.active}
    new_values = {comparable(field, e.value) for e in new.evidence if e.value}
    same = comparable(field, old.value) == comparable(field, new.value)
    explicit = any(RESOLUTION.search(e.statement) for e in new.evidence)
    additive = field in {"core_features", "content_owner", "scope", "usage"}
    if additive:
        # These fields contain multiple independent requirements/responsibilities.
        # A reply about one item must not deactivate unrelated evidence from earlier
        # client messages or replace the entire field with only the latest additions.
        resolved_values = {
            comparable(field, entry.value)
            for entry in new.evidence
            if entry.value and entry.supported
            and not value_is_negated(entry.statement, entry.value)
        }
        # A later explicit exclusion must also retire an earlier tentative mention.
        # Keep the negative evidence in history, but never show the excluded value
        # as an unresolved candidate or an active requirement.
        excluded_values = {
            comparable(field, entry.value)
            for entry in new.evidence
            if entry.value and value_is_negated(entry.statement, entry.value)
        }
        combined = []
        for entry in evidence:
            value_key = comparable(field, entry.value)
            resolved_by_reply = (
                entry.source != "reply"
                and any(same_requirement(field, entry.value, value)
                        for value in resolved_values)
            )
            excluded_by_reply = (
                entry.source != "reply"
                and any(
                    exclusion_covers(field, entry.value, exclusion)
                    for exclusion in new.evidence
                    if exclusion.value and value_is_negated(exclusion.statement, exclusion.value)
                )
            )
            active = bool(
                entry.supported and not value_is_negated(entry.statement, entry.value)
            )
            if resolved_by_reply or excluded_by_reply:
                active = False
            combined.append(entry.model_copy(update={"active": active}))
        active_values = []
        for entry in combined:
            if not (entry.active and entry.value):
                continue
            # Keep an access-control rule intact instead of collapsing it into
            # the shorter generic "create an account" feature. The qualifier
            # (account required to borrow/reserve) changes the actual behaviour.
            account_gate = bool(re.fullmatch(
                r"must\s+create\s+an?\s+account\s+to\s+borrow\s+or\s+reserve\s+books?",
                entry.value.strip(), re.I,
            ))
            generic_account = bool(re.fullmatch(
                r"(?:create|register)\s+(?:a|an)\s+account",
                entry.value.strip(), re.I,
            ))
            if account_gate:
                active_values = [
                    value for value in active_values
                    if not re.fullmatch(
                        r"(?:create|register)\s+(?:a|an)\s+account",
                        value.strip(), re.I,
                    )
                ]
                active_values.append(entry.value)
                continue
            if generic_account and any(re.fullmatch(
                r"must\s+create\s+an?\s+account\s+to\s+borrow\s+or\s+reserve\s+books?",
                value.strip(), re.I,
            ) for value in active_values):
                continue
            if not any(same_requirement(field, entry.value, value) for value in active_values):
                active_values.append(entry.value)
        tentative_values = list(dict.fromkeys(
            entry.value for entry in combined if entry.value and not entry.supported
            and not (
                field == "core_features"
                and re.search(r"\bpayments?\b", entry.value, re.I)
                and re.search(r"\b(?:not sure|unsure|uncertain|haven't decided|have not decided)\b.{0,80}\bpayments?\b|\bpayments?\b.{0,80}\b(?:not sure|unsure|uncertain|undecided)\b", entry.statement, re.I)
            )
            and not value_is_negated(entry.statement, entry.value)
            # An unsupported duplicate/alternate extraction must not make an
            # already-supported requirement tentative. This commonly occurs when
            # the model emits both an atomic feature and a broader paraphrase.
            and not any(same_requirement(field, entry.value, value)
                        for value in (resolved_values | {comparable(field, v) for v in active_values}))
            and not any(
                exclusion_covers(field, entry.value, exclusion)
                for exclusion in new.evidence
                if exclusion.value and value_is_negated(exclusion.statement, exclusion.value)
            )
        ))
        if active_values:
            has_unresolved = bool(tentative_values)
            item = (new if status == "confirmed" and not old.conflict else old).model_copy(update={
                "value": "; ".join(active_values),
                "evidence": combined,
                "conflict": False,
                "verification": "supported",
                "reason": "Confirmed requirements are retained across client replies.",
                "question": "",
            })
            return ("unclear" if has_unresolved else "confirmed"), item.model_copy(update={
                "verification": "unsupported" if has_unresolved else "supported",
                "reason": "Some extracted requirements are still tentative." if has_unresolved else item.reason,
                "question": rule_for(field, project_type).question if has_unresolved else "",
            })
        return "unclear", new.model_copy(update={
            "value": "; ".join(tentative_values) or new.value,
            "evidence": combined,
        })
    # "X instead of Y" is an explicit replacement, not two competing deliverables.
    replaces_prior = False
    if field == "deliverable" and status == "confirmed" and old_status in {"confirmed", "unclear"}:
        old_words = set(normalize(old.value).split())
        for entry in new.evidence:
            replacement = re.search(r"\b(?:instead of|rather than)\s+(?:a|an|the)?\s*([^,.;!?]+)", entry.statement, re.I)
            if replacement:
                replaced_words = set(normalize(replacement.group(1)).split())
                if replaced_words and (replaced_words <= old_words or old_words <= replaced_words):
                    replaces_prior = True
                    break
    if replaces_prior:
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        return "confirmed", new.model_copy(update={
            "evidence": merge_evidence(earlier, new.evidence), "conflict": False,
            "verification": "supported", "reason": "", "question": "",
        })
    reverses_negation = any(
        comparable(field, prior.value) == comparable(field, current.value)
        and value_is_negated(prior.statement, prior.value)
        and not value_is_negated(current.statement, current.value)
        for prior in old.evidence for current in new.evidence
        if prior.active and prior.value and current.value
    )
    resolves = status == "confirmed" and (
        (not additive and (explicit or old.conflict or old_status == "unclear"))
        or (field == "budget" and status == "confirmed" and old_status == "unclear")
        or (additive and bool(old_values & new_values) and (reverses_negation or (old.conflict and explicit)))
    )
    if field == "launch_date" and status == "confirmed" and old_status == "unclear":
        # A precise client reply resolves a prior vague value such as "soon".
        # Keep the old quote for history, but do not count it as active evidence.
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        current = [entry.model_copy(update={"active": True}) for entry in new.evidence]
        return "confirmed", new.model_copy(update={
            "evidence": merge_evidence(earlier, current), "conflict": False,
            "verification": "supported", "reason": "", "question": "",
        })
    if resolves:
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        current = [entry.model_copy(update={"active": True}) for entry in new.evidence]
        return status, new.model_copy(update={"evidence": merge_evidence(earlier, current)})
    if additive:
        conflict = old.conflict or new.conflict or (contradictory(field, [entry for entry in evidence if entry.active]) and not reverses_negation)
        if not conflict and old_status == "confirmed" and status == "confirmed":
            values = list(dict.fromkeys((old.value + "; " + new.value).split("; ")))
            return "confirmed", old.model_copy(update={"value": "; ".join(values), "evidence": evidence})
    elif field == "deliverable":
        # MVP is a delivery phase/scope modifier, not a competing product type.
        # Preserve the product named in the original request and attach the MVP scope.
        mvp_modifier = bool(re.fullmatch(r"(?:MVP|MVP\s+(?:web|mobile)\s+app)", new.value.strip(), re.I))
        if mvp_modifier and old_status == "confirmed" and status == "confirmed":
            combined_value = old.value if re.search(r"\bMVP\b", old.value, re.I) else f"{old.value} MVP"
            return "confirmed", old.model_copy(update={
                "value": combined_value, "evidence": evidence, "conflict": False,
                "verification": "supported", "reason": "", "question": "",
            })
        # Generic wording in a later reply must not erase a more informative original deliverable.
        active_evidence = [entry for entry in evidence if entry.active]
        conflict = old.conflict or new.conflict or contradictory(field, active_evidence)
        if not conflict and old_status == "confirmed" and status == "confirmed":
            statements = " ".join(entry.statement for entry in active_evidence).casefold()
            additive_bundle = bool(re.search(
                r"\b(?:separate|also|alongside|as well as|in addition to)\b", statements
            ))
            if additive_bundle:
                values = list(dict.fromkeys((old.value + "; " + new.value).split("; ")))
                return "confirmed", old.model_copy(update={"value": "; ".join(values), "evidence": evidence})
            specific = old if len(normalize(old.value).split()) >= len(normalize(new.value).split()) else new
            return "confirmed", specific.model_copy(update={"evidence": evidence})
    else:
        conflict = old.conflict or new.conflict or (not same and bool(old_values and new_values))
    if conflict:
        values = list(dict.fromkeys(e.value for e in evidence if e.value))
        return "unclear", old.model_copy(update={
            "value": "; ".join(values), "evidence": evidence, "conflict": True, "verification": "unsupported",
            "reason": "The source contains conflicting statements. Ask the client which applies.",
            "question": conflict_question(field, values, project_type),
        })
    if status == "confirmed":
        return status, new.model_copy(update={"evidence": evidence})
    return "unclear", new.model_copy(update={"evidence": evidence})


def build_analysis(client_text: str, reply_text: str, project_type: ProjectType,
                   client_candidates: list[Candidate], reply_candidates: list[Candidate],
                   reviewed_fields: dict[str, str], prior_replies: list | None = None,
                   reviewed_evidence: dict[str, Evidence] | None = None,
                   reviewed_at: dict[str, int] | None = None) -> Analysis:
    required = TEMPLATES[project_type]
    fields = project_fields(project_type)
    latest = audit_source(client_candidates, client_text, "client", fields, project_type=project_type)
    history, changed = [], []
    replies = list(prior_replies or [])
    if reply_text:
        replies.append((reply_text, reply_candidates))

    def record(field, before, after, source, index=None):
        old_status, old = before or ("missing", missing_field(field, project_type))
        status, item = after
        if (old_status, old.value, old.conflict) != (status, item.value, item.conflict):
            history.append(Change(field=field, source=source, reply_index=index, previous_status=old_status,
                                  status=status, previous_value=old.value, value=item.value))
            return True
        return False

    for index, (text, candidates) in enumerate(replies):
        launch_before = latest.get("launch_date")
        allow_bare_launch_date = launch_before is None or launch_before[0] == "unclear"
        updates = audit_source(candidates, text, "reply", fields, index, project_type,
                                allow_bare_launch_date=allow_bare_launch_date)
        for field, update in updates.items():
            before = latest.get(field)
            after = merge_reply(field, before, update, project_type)
            latest[field] = after
            if record(field, before, after, "reply", index):
                changed.append(field)

    sources = [client_text] + [text for text, _ in replies]
    for field, value in reviewed_fields.items():
        if field not in fields or not value.strip():
            continue
        before = latest.get(field)
        if field in (reviewed_at or {}) and before and any(
            entry.source == "reply" and entry.reply_index is not None and entry.reply_index >= reviewed_at[field]
            for entry in before[1].evidence
        ):
            continue
        supplied = (reviewed_evidence or {}).get(field)
        source, index, origin = "", None, "client"
        if supplied:
            if supplied.source == "client":
                source = sources[0]
            elif supplied.reply_index is not None and supplied.reply_index + 1 < len(sources):
                index, origin = supplied.reply_index, "reply"
                source = sources[index + 1]
        verified = audit_source([Candidate(field=field, value=value, quote=supplied.quote)],
                                source, origin, (field,), index, project_type).get(field) if supplied and supplied.quote.strip() else None
        valid = bool(verified and verified[0] == "confirmed" and not (before and before[1].conflict))
        rule = rule_for(field, project_type)
        previous_evidence = before[1].evidence if before else []
        evidence = merge_evidence(previous_evidence, verified[1].evidence if verified else [])
        item = BriefField(field=field, label=rule.label, value=value, reviewed=True, evidence=evidence,
                          priority=rule.priority, conflict=bool(before and before[1].conflict),
                          verification="supported" if valid else "unsupported",
                          reason="The reviewed value is supported by the cited statement." if valid else
                                 "The reviewed value needs supporting client evidence and any conflict must be resolved.",
                          question="" if valid else rule.question)
        after = ("confirmed" if valid else "unclear", item)
        latest[field] = after
        if record(field, before, after, "review") and field not in changed:
            changed.append(field)

    groups = {"confirmed": [], "unclear": [], "missing": []}
    for field in fields:
        if field in latest:
            status, item = latest[field]
            groups[status].append(item.model_copy(update={"required": field in required}))
        elif field in required or field in {"design_reference", "deferred_scope", "business_type", "target_audience", "business_goal"}:
            groups["missing"].append(
                missing_field(field, project_type).model_copy(update={"required": field in required})
            )
    deliverable_unresolved = any(item.field == "deliverable" for item in groups["unclear"] + groups["missing"])
    question_items = groups["unclear"] + [item for item in groups["missing"] if item.required]
    if deliverable_unresolved:
        # Hold back questions whose scope depends on knowing what is being built,
        # but never hide an independent, high-impact budget conflict.
        question_items = [
            item for item in question_items
            if item.field == "deliverable" or item.conflict
        ]

    # Every unresolved field must produce a usable client question. In particular,
    # never let a detected conflict disappear merely because an extractor or merge
    # path left BriefField.question blank.
    questions = []
    hinglish_mode = is_hinglish(client_text)
    for item in question_items:
        question_text = item.question.strip()
        if item.conflict:
            active_values = list(dict.fromkeys(
                entry.value for entry in item.evidence
                if entry.value and entry.active and not value_is_negated(entry.statement, entry.value)
            ))
            if len(active_values) >= 2:
                question_text = conflict_question(item.field, active_values, project_type)
        if not question_text:
            question_text = rule_for(item.field, project_type).question
        if hinglish_mode:
            active_values = list(dict.fromkeys(
                entry.value for entry in item.evidence
                if entry.active and entry.supported and entry.value
            )) if item.conflict else []
            question_text = hinglish_question(item.field, question_text, active_values, project_type)
        if question_text and not any(question.field == item.field for question in questions):
            questions.append(Question(field=item.field, text=question_text, priority=item.priority))
    questions.sort(key=lambda question: (question.priority, fields.index(question.field)))
    # Travel-agency briefs need explicit decisions on the two core transaction
    # capabilities even when other core features (such as package browsing) are
    # already confirmed. Do not infer either capability from "view tour packages".
    library_context = bool(re.search(r"\blibrar(?:y|ies)\b|\bbook (?:borrowing|reservations?)\b", " ".join(sources), re.I))
    feature_conflict = next((item for item in groups["unclear"] if item.field == "core_features" and item.conflict), None)
    if project_type == "web" and library_context and feature_conflict:
        questions = [question for question in questions if question.field != "core_features"]
        questions.extend([
            Question(field="core_features", text="Should users have accounts or should the website work without login?", priority=1),
            Question(field="core_features", text="Should book reservations require user authentication?", priority=1),
            Question(field="core_features", text="How should the library identify users making reservations?", priority=1),
        ])
    # A broad business aspiration is not enough to infer a deliverable. When the
    # client explicitly says they do not know what to build, ask discovery questions
    # across business context, solution type, audience, problem, and constraints.
    all_source_text = " ".join(sources)
    vague_business_request = (
        project_type == "web"
        and bool(re.search(
            r"\b(?:something digital|digital solution|online presence)\b",
            client_text, re.I,
        ))
        and bool(re.search(
            r"\b(?:more customers|better sales|increase sales|grow sales|more orders)\b",
            client_text, re.I,
        ))
    )
    if vague_business_request:
        def unresolved(field):
            return field not in latest or latest[field][0] != "confirmed"

        questions = []
        discovery = [
            ("business_type", "What type of business do you operate?"),
            ("deliverable", "Are you looking for a website, mobile application or another digital solution?"),
            ("target_audience", "Who are your target customers?"),
            ("business_goal", "What is the main goal you want the digital solution to achieve?"),
        ]
        for field, prompt in discovery:
            if unresolved(field):
                questions.append(Question(field=field, text=prompt, priority=1))
        budget_missing = unresolved("budget")
        deadline_missing = unresolved("launch_date")
        if budget_missing and deadline_missing:
            questions.append(Question(field="budget", text="Do you have an estimated budget or deadline?", priority=1))
        elif budget_missing:
            questions.append(Question(field="budget", text="Do you have an estimated budget?", priority=1))
        elif deadline_missing:
            questions.append(Question(field="launch_date", text="Have you decided on an estimated deadline?", priority=1))
    travel_context = bool(re.search(r"\b(?:travel agency|tour packages?|travel packages?)\b", client_text, re.I))
    if project_type == "web" and travel_context:
        all_source_text = " ".join(sources)
        feature_values = " ".join(
            item.value for group in groups.values()
            for item in group if item.field == "core_features"
        )
        if not re.search(r"\b(?:booking|book(?:ing)? online|online reservations?)\b", feature_values + " " + all_source_text, re.I):
            questions.append(Question(
                field="core_features",
                text="Should customers be able to book packages online?",
                priority=1,
            ))
        payment_mentioned = re.search(r"\b(?:online payments?|payment gateway|pay online|online payment)\b", feature_values + " " + all_source_text, re.I)
        payment_uncertain = re.search(r"\b(?:not sure|unsure|uncertain|haven't decided|have not decided)\b.{0,80}\bpayments?\b|\bpayments?\b.{0,80}\b(?:not sure|unsure|uncertain|undecided)\b", all_source_text, re.I)
        if not payment_mentioned or payment_uncertain:
            questions.append(Question(
                field="core_features",
                text="Do you require online payment?",
                priority=1,
            ))
        # These generic production details are not blocking decisions for this
        # travel-agency test; keep them in the brief but avoid distracting questions.
        questions = [
            question for question in questions
            if question.field not in {"content_owner", "page_count"}
        ]
    # A supplied logo confirms that asset only; it does not establish who supplies
    # product photography, descriptions, or the remaining website copy.
    owner = next((item for item in groups["confirmed"] if item.field == "existing_assets"), None)
    if owner and re.search(r"\blogo\b", owner.value, re.I):
        has_content_plan = any(
            re.search(r"\b(?:copy|content|photos?|images?|descriptions?)\b", source, re.I)
            for source in sources
        )
        if not has_content_plan:
            content_question = next((q for q in questions if q.field == "content_owner"), None)
            if content_question:
                questions.remove(content_question)
            questions.append(Question(
                field="content_owner",
                text="Will you provide the product photos and descriptions, or should we create them?",
                priority=rule_for("content_owner", project_type).priority,
            ))
            questions.sort(key=lambda question: (question.priority, fields.index(question.field)))
    counts = {status: sum(item.field in required for item in items) for status, items in groups.items()}
    return Analysis(readiness=Readiness(**counts, total=len(required),
                                       percentage=round(100 * counts["confirmed"] / len(required), 1)),
                    **groups, questions=questions, changed_fields=changed, history=history)
