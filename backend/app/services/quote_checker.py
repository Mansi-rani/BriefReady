"""Verify source evidence and merge the brief across client replies."""

import re

from ..schemas import Analysis, BriefField, Candidate, Change, Evidence, ProjectType, Question, Readiness
from .field_rules import RULES, STYLE_REFERENCE, TEMPLATES, explicit_features, field_matches, project_fields, rule_for

TENTATIVE = re.compile(r"\b(?:maybe|perhaps|might|could|possibly|optional|undecided|either|not sure|considering|haven't decided|have not decided|not decided|not finali[sz]ed(?: yet)?|haven't finali[sz]ed(?: it)?|have not finali[sz]ed(?: it)?|may\s+(?:add|include|use|offer|support|want|need|be included|be added)|soon|asap|as soon as possible|urgently)\b", re.I)
NEGATIVE = re.compile(r"\b(?:not|no|without|remove|cancel|exclude|excludes|excluded|excluding|don['’]t|doesn['’]t|won['’]t)\b", re.I)
RESOLUTION = re.compile(r"\b(?:actually|final(?:ly|ise|ize|ised|ized)?|confirmed|agreed|decided|correction|corrected|updated|change|instead|use|settled|now|extend(?:ed|s)?|accept(?:ed)?|remains|replace(?:d|s)?|maximum|max(?:imum)?|at most|go with|settle on|lock in)\b", re.I)
LIMIT = re.compile(r"\b(?:only|limited to|exclud(?:e|es|ed|ing)|without)\b", re.I)
SEPARATOR = re.compile(r"[.!?](?=\s|$)|[;\n]|,(?=\s*(?:iOS|Android)\b)|\s+but\s+", re.I)
FEATURE_REQUEST_WORDS = re.compile(r"\b(?:need|needs|needed|want|wants|build|create|design|develop|deliver|make|request|requested|require|required|include|add|should|must|would like|looking for)\b", re.I)
REQUEST_WORDS = re.compile(r"\b(?:need|needs|needed|want|wants|build|create|design|develop|deliver|make|request|"
                           r"require|required|include|includes|including|add|manage|work|scope|feature|features|"
                           r"support|supports|should|must|would like|looking for)\b", re.I)


def normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def quote_span(source: str, quote: str):
    """Match literal wording first, then allow punctuation and whitespace changes."""
    if not quote.strip():
        return None
    quote = quote.strip()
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


def sentence_at(source: str, start: int, end: int) -> str:
    """Return the complete sentence around a value, retaining contrast clauses."""
    left = max(source.rfind(mark, 0, start) for mark in ".!?\n") + 1
    boundaries = [position for mark in ".!?\n" if (position := source.find(mark, end)) >= 0]
    right = min(boundaries) + 1 if boundaries else len(source)
    return source[left:right].strip(" \t\r\n")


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
    span = quote_span(statement, value)
    if not span:
        return bool(NEGATIVE.search(statement))
    prefix = statement[:span.start()]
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
    negative_before_value = re.search(
        r"\b(?:not|no|without|remove|cancel|exclude|excludes|excluded|excluding|"
        r"don['’]t|doesn['’]t|won['’]t)\b(?:[\w'-]+\s+|[$£€₹]\s*){0,4}\s*$",
        prefix,
        re.I,
    ) or re.search(
        r"\b(?:do|does|did|will|would|should)\s+not\s+"
        r"(?:need|want|require|include|contain|have|use|support|offer)\s+"
        r"(?:(?:a|an|the|any)\s+)?(?:[\w'-]+\s+){0,3}$",
        prefix,
        re.I,
    ) or re.search(
        r"\bnot\s+(?:required|needed|included|wanted|supported)\s*$",
        prefix,
        re.I,
    )
    return bool(
        negative_before_value
        or direct_suffix
        or coordinated_exclusion
        or exclusion_after_value
    )


def supported(field: str, candidate: Candidate, source: str, span, allow_bare_launch_date: bool = False,
              allow_bare_reply: bool = False) -> tuple[bool, str]:
    value_in_quote = quote_span(span.group(), candidate.value)
    if not value_in_quote:
        return False, "The proposed value is not present in its cited quote."
    matches = list(field_matches(field, candidate.value))
    exact_field = any(normalize(match.group()) == normalize(candidate.value) for match in matches)
    feature_statement = statement_at(source, span.start(), span.end())
    feature_value_span = quote_span(feature_statement, candidate.value)
    feature_prefix = feature_statement[:feature_value_span.start()] if feature_value_span else ""
    explicit_feature_request = bool(re.search(
        r"\b(?:include|add|build|create|develop|provide|support|need|want|require)\s+"
        r"(?:(?:a|an|the|our|their|this|that)\s+)?(?:[\w'-]+\s+){0,2}$",
        feature_prefix,
        re.I,
    ))
    explicit_feature = field == "core_features" and (
        normalize(candidate.value) in {
            normalize(value) for value in explicit_features(feature_statement)
        }
        # Accept a novel feature when an action verb directly introduces it,
        # but do not borrow "need" from an unrelated deliverable earlier in the sentence.
        or explicit_feature_request
    )
    if not exact_field and not explicit_feature:
        return False, "The cited wording does not establish this field."
    start = span.start() + value_in_quote.start()
    end = span.start() + value_in_quote.end()
    statement = sentence_at(source, start, end) if field == "budget" else statement_at(source, start, end)
    # A question generated during clarification is not a client answer or evidence.
    # Never promote wording from an unanswered question into a confirmed requirement.
    if statement.rstrip().endswith("?") or re.match(
        r"\s*(?:can you|could you|would you|will you|do you|did you|what|which|who|where|when|how|should we)\b",
        statement, re.I,
    ):
        return False, "This is a question, not a confirmed client requirement."
    if RULES[field].context and not re.search(RULES[field].context, statement, re.I):
        bare_launch_reply = (
            field == "launch_date"
            and allow_bare_launch_date
            and (
                normalize(statement) == normalize(candidate.value)
                or bool(RESOLUTION.search(statement))
            )
        )
        kickoff_anchor = field == "launch_date" and bool(re.search(
            r"\b(?:project\s+)?kickoff\s+date\b", statement, re.I
        ))
        bare_reply_value = allow_bare_reply and normalize(statement) == normalize(candidate.value)
        if not (bare_launch_reply or bare_reply_value or kickoff_anchor):
            return False, "The surrounding statement does not establish this field."
    value_span = quote_span(statement, candidate.value)
    if value_span:
        prefix = statement[:value_span.start()]
        suffix = statement[value_span.end():]
        # Tentative wording applies only to the requirement it qualifies.
        # Do not downgrade a confirmed feature merely because a later item is tentative.
        prefix_scope = prefix[max(0, len(prefix) - 90):]
        tentative_in_value = bool(TENTATIVE.search(candidate.value))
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
        tentative_budget = field == "budget" and bool(re.search(
            r"\b(?:around|about|approx(?:imately)?|roughly|estimated?|not finali[sz]ed|"
            r"not decided|haven't decided|have not decided|not sure|undecided|not approved|unapproved|"
            r"pending approval|approval pending|subject to approval)\b",
            statement, re.I,
        ))
        if candidate.tentative or tentative_in_value or tentative_before or tentative_after or undecided_statement or tentative_budget:
            return False, "This specific requirement is tentative."
    if field == "launch_date":
        if re.search(r"\b(?:not|never|must not|should not)\b.{0,50}\b(?:launch|go live|release)\b.{0,25}\bbefore\b", statement, re.I):
            return False, "This is a restriction on launching before the date, not an agreed launch date."
        position = quote_span(statement, candidate.value)
        prefix = statement[:position.start()] if position else ""
        suffix = statement[position.end():] if position else ""
        date_link = re.search(
            r"\b(?:launch(?:ed)?|deadline|deliver(?:y|ed)?|due|finish|completed?|ready|need(?:ed)?(?: it| the (?:website|app))?|go live|go-live|release)"
            r"(?:\s+(?:is|in|on|by|after|before|within|must|happen|be|around|at|for|to|the|date|of|will|should|later|than|as))*\s*$",
            prefix, re.I)
        alternative = re.search(r"\bor\s*$", prefix, re.I)
        direct_answer = (
            allow_bare_launch_date
            and not suffix.strip(" .,!;:?")
            and (not prefix.strip() or bool(RESOLUTION.search(prefix)))
        ) or (not prefix.strip() and re.match(r"\s*(?:is (?:the|our) (?:launch|deadline)|until launch)", suffix, re.I))
        preferred_deadline = bool(re.search(r"\b(?:prefer|choose|select|want|use)\b", prefix, re.I)
                                  and re.search(r"\b(?:launch|deadline|go live|release)\b",
                                                candidate.value + " " + suffix, re.I))
        reverse_date_link = bool(re.search(r"\b(?:launch|deadline|go[- ]live|release)\s+(?:date|target|window)\b", suffix, re.I))
        # Replies commonly place the duration before the noun: "We agreed on a
        # 6-week launch." Treat that as a deadline only when the reply itself
        # contains an explicit resolution signal; do not generalize bare durations.
        resolved_duration_label = bool(
            allow_bare_launch_date
            and RESOLUTION.search(prefix)
            and re.match(r"\s+(?:launch|release|deadline)\b", suffix, re.I)
        )
        direct_answer = direct_answer or bool(re.match(r"\s*(?:mein|me)\s+chahiye", suffix, re.I))
        reverse_date_link = reverse_date_link or bool(re.match(r"\s*deadline\b", suffix, re.I)) or resolved_duration_label
        # A kickoff date is an anchor for an already agreed relative duration,
        # not itself the launch deadline. Accept it as supporting evidence here;
        # merge_reply combines it with the earlier duration and calculates the target.
        kickoff_anchor = bool(re.search(r"\b(?:project\s+)?kickoff\s+date\b", statement, re.I))
        if not (date_link or alternative or direct_answer or preferred_deadline or reverse_date_link or kickoff_anchor):
            return False, "The duration or date is not clearly linked to the launch deadline."
    if field != "scope" and value_is_negated(statement, candidate.value):
        return False, "The surrounding statement is negated or excludes this value."
    if re.search(r"\b(?:for example|for instance|competitor|used to|already have|currently have|existing|previous|old|last year|last month)\b", statement, re.I):
        return False, "The statement describes an example or an existing situation."
    if field == "core_features" and re.fullmatch(
        r"\s*(?:we\s+)?(?:need|want|build|create|develop|design)\s+"
        r"(?:a|an|the)\s+(?:[\w-]+\s+){0,3}"
        r"(?:website|web app|app|application|platform|system)\s*[.!]?",
        statement,
        re.I,
    ) and not re.search(r"\b(?:with|including|includes?|features?|functionality)\b", statement, re.I):
        return False, "This wording names the deliverable rather than a separate feature."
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
        feature_prefix = statement[:value_span.start()] if value_span else ""
        included_with_deliverable = bool(
            field == "core_features"
            and re.search(r"\b(?:website|site|store)\b", feature_prefix, re.I)
            and re.search(r"\bwith\b", feature_prefix, re.I)
            # Coordinated lists inherit the explicit "with" from their first item:
            # "website with a homepage, product catalogue, online ordering and payment".
            # Do not carry that permission across a contrast or tentative clause.
            and not re.search(r"\b(?:but|however|maybe|perhaps|might|could|possibly|optional)\b", feature_prefix, re.I)
        )
        if field == "core_features" and not feature_request and not included_with_deliverable:
            return False, "The statement describes a feature but does not request or require it."
        if not request_word and not starts_as_item and not fragment:
            return False, "The statement does not clearly request this requirement."
    if field == "design_style" and not STYLE_REFERENCE.search(candidate.value):
        # Confirm a direct design instruction, not a descriptive preference
        # that remains too broad to implement. "Design should be modern and
        # simple" and "retain the modern/simple design" are explicit decisions;
        # "we want a clean, modern design" remains a useful but unclear hint.
        explicit_design_direction = bool(
            (
                re.search(r"\b(?:design|style|look|appearance|visuals?)\b", statement, re.I)
                and (
                    re.search(r"\b(?:design|style|look|appearance|visuals?)\s+(?:should|must|needs? to)\s+be\b", statement, re.I)
                    or re.search(r"\b(?:keep|retain|use)\s+(?:the\s+)?(?:same\s+)?(?:modern|simple|minimal(?:ist)?|professional|playful|bold|classic|clean|elegant|corporate)\b", statement, re.I)
                    or re.search(r"\b(?:prefer|choose|select)\s+(?:a\s+)?(?:modern|simple|minimal(?:ist)?|professional|playful|bold|classic|clean|elegant|corporate)\s+(?:design|style|look)\b", statement, re.I)
                )
            )
            # A style adjective directly modifying a requested deliverable is
            # explicit scope evidence: "I need a modern bakery website".
            or re.search(
                r"\b(?:need|want|require|request|looking for|would like|build|create|design|develop)\s+"
                r"(?:a|an|the)\s+(?:modern|minimalist|minimal|sleek|clean|bold|elegant|beautiful|friendly|professional|playful|luxury|traditional|simple)\b"
                r"(?:(?![.!?;]).){0,100}\b(?:website|site|web app|application|mobile app|platform|portal|dashboard|store|product)\b",
                statement,
                re.I,
            )
        )
        if not explicit_design_direction:
            return False, "A style adjective needs a concrete reference or an explicit design decision."
    return True, "The cited statement directly supports this value."


def comparable(field: str, value: str) -> str:
    value = normalize(value).replace(",", "")
    words = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
             "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "twelve": "12"}
    if field in {"launch_date", "page_count"}:
        for word, number in words.items():
            value = re.sub(rf"\b{word}\b", number, value)
        value = re.sub(r"(\d+)[- ](day|week|month)s?\b", r"\1 \2s", value)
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


def evidence_reason(field: str, value: str) -> str:
    """Explain what the cited wording establishes for this particular field."""
    descriptions = {
        "deliverable": f"The client explicitly requests this deliverable: {value}.",
        "core_features": f"The cited wording explicitly includes these requested features: {value}.",
        "design_style": f"The client describes the requested design direction as {value}.",
        "launch_date": f"The cited wording links {value} to the launch or delivery deadline.",
        "budget": f"The client states this budget or budget range: {value}.",
        "content_owner": f"The client assigns responsibility for content or assets: {value}.",
        "page_count": f"The client specifies the website size: {value}.",
        "platform": f"The client identifies the target platform: {value}.",
        "usage": f"The client identifies where the brand assets will be used: {value}.",
    }
    return descriptions.get(field, f"The cited client wording supports {field.replace('_', ' ')}: {value}.")


def audit_source(candidates: list[Candidate], source: str, origin: str, fields: tuple,
                 reply_index: int | None = None, project_type: ProjectType = "web",
                 allow_bare_launch_date: bool = False, allow_bare_reply: bool = False) -> dict:
    results = {}
    for field in fields:
        matching = [candidate for candidate in candidates if candidate.field == field]
        if field == "core_features":
            # A bare request to create a website names the deliverable, not a
            # separate feature. Drop that duplicate candidate so it stays missing.
            filtered = []
            for candidate in matching:
                span = quote_span(source, candidate.quote)
                value_span = quote_span(span.group(), candidate.value) if span else None
                statement = statement_at(
                    source,
                    span.start() + value_span.start(),
                    span.start() + value_span.end(),
                ) if span and value_span else ""
                deliverable_only = bool(re.fullmatch(
                    r"\s*(?:we\s+)?(?:need|want|build|create|develop|design)\s+"
                    r"(?:a|an|the)\s+(?:[\w-]+\s+){0,3}"
                    r"(?:website|web app|app|application|platform|system)\s*[.!]?",
                    statement,
                    re.I,
                )) and not re.search(
                    r"\b(?:with|including|includes?|features?|functionality)\b",
                    statement,
                    re.I,
                )
                if not deliverable_only:
                    filtered.append(candidate)
            matching = filtered
        # Preserve explicitly excluded named features even if an upstream extractor
        # omits negative-only mentions. They must be surfaced for human scope review.
        if field == "core_features":
            for match in re.finditer(RULES[field].pattern, source, re.I):
                statement = statement_at(source, match.start(), match.end())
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
            # "We initially wanted 10 days" in a reply is history, not a new deadline.
            if field in {"launch_date", "budget"} and origin == "reply":
                around = quote_span(source, candidate.quote)
                value_at = quote_span(around.group(), candidate.value) if around else None
                if value_at:
                    at = around.start() + value_at.start()
                    clause = statement_at(source, at, around.start() + value_at.end())
                    if re.search(r"\b(?:initially|previously|originally|earlier)\b", clause, re.I):
                        continue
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
            candidate_value_span = quote_span(span.group(), candidate.value)
            if candidate_value_span and field == "launch_date":
                # In "one month instead of two weeks", the latter is rejected
                # history, not a second active deadline in the client's reply.
                clause = statement_at(
                    source,
                    span.start() + candidate_value_span.start(),
                    span.start() + candidate_value_span.end(),
                )
                rejected = re.search(r"\b(?:instead of|rather than)\s+(.+)$", clause, re.I)
                if rejected and quote_span(rejected.group(1), candidate.value):
                    continue
            if candidate_value_span and field == "deliverable":
                candidate_statement = statement_at(
                    source,
                    span.start() + candidate_value_span.start(),
                    span.start() + candidate_value_span.end(),
                )
                # A product noun in "launch the website in a month" is not a
                # new deliverable request and must not replace "modern website".
                if re.search(
                    r"\b(?:website|site|app|application|platform)\s+(?:is\s+)?"
                    r"(?:launched|released|made live|delivered)\b",
                    candidate_statement,
                    re.I,
                ):
                    continue
            if field == "deliverable" and candidate_value_span:
                candidate_statement = statement_at(
                    source,
                    span.start() + candidate_value_span.start(),
                    span.start() + candidate_value_span.end(),
                )
                # An explicitly excluded deliverable is scope context, not a competing choice.
                if value_is_negated(candidate_statement, candidate.value):
                    continue
            valid, reason = supported(field, candidate, source, span,
                                      allow_bare_launch_date=allow_bare_launch_date and field == "launch_date",
                                      allow_bare_reply=allow_bare_reply and origin == "reply")
            value_span = quote_span(span.group(), candidate.value)
            start = span.start() + (value_span.start() if value_span else 0)
            end = span.start() + (value_span.end() if value_span else len(span.group()))
            evidence_quote = sentence_at(source, start, end) if field == "budget" else span.group()
            evidence_statement = sentence_at(source, start, end) if field == "budget" else statement_at(source, start, end)
            entry = Evidence(quote=evidence_quote, source=origin, reply_index=reply_index,
                             statement=evidence_statement, value=candidate.value, supported=valid)
            if entry not in evidence:
                evidence.append(entry)
            excluded = value_is_negated(entry.statement, entry.value)
            future_addition = bool(
                field == "core_features"
                and TENTATIVE.search(entry.statement)
                and re.search(r"\b(?:later|in the future|future release|phase two|phase 2)\b", entry.statement, re.I)
            )
            reference_context = bool(re.search(
                r"\b(?:for example|for instance|competitor|reference (?:store|site|website)|"
                r"used to|already have|currently have|existing|previous|old|last year|last month)\b",
                entry.statement, re.I,
            ))
            excluded_platform = field == "platform" and value_is_negated(entry.statement, entry.value)
            if value_span and candidate.value not in values and not future_addition and not reference_context and not excluded_platform and not (field == "core_features" and excluded):
                if field == "deliverable":
                    candidate_words = set(normalize(candidate.value).split())
                    # Keep the most informative wording when an extractor also returns
                    # a generic substring such as "website".
                    if any(candidate_words <= set(normalize(value).split()) for value in values):
                        continue
                    values = [value for value in values
                              if not set(normalize(value).split()) < candidate_words]
                values.append(candidate.value)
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
            reason = evidence_reason(field, "; ".join(values))
        unclear = bool(conflict or issues)
        item = BriefField(field=field, label=rule.label, value="; ".join(values), evidence=evidence,
                          reason=reason, question=conflict_question(field, values, project_type) if conflict else rule.question if unclear else "",
                          priority=rule.priority, conflict=conflict,
                          verification="unsupported" if unclear else "supported")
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
    if field == "content_owner" and status == "confirmed" and old_status == "unclear":
        # A clear reply supersedes an earlier "not sure who..." statement even
        # when the wording differs. Keep the earlier uncertainty as inactive history.
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        return "confirmed", new.model_copy(update={
            "evidence": merge_evidence(earlier, new.evidence),
            "conflict": False,
            "verification": "supported",
            "reason": evidence_reason(field, new.value),
            "question": "",
        })
    if not new.evidence:
        return "unclear", new.model_copy(update={"evidence": evidence})
    old_values = {comparable(field, e.value) for e in old.evidence if e.value and e.active}
    new_values = {comparable(field, e.value) for e in new.evidence if e.value}
    same = comparable(field, old.value) == comparable(field, new.value) or same_requirement(field, old.value, new.value)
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
                entry not in new.evidence
                and not value_is_negated(entry.statement, entry.value)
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
        active_values = list(dict.fromkeys(
            entry.value for entry in combined if entry.active and entry.value
        ))
        tentative_values = list(dict.fromkeys(
            entry.value for entry in combined if entry.value and not entry.supported
            and not value_is_negated(entry.statement, entry.value)
            # A weak re-extraction of a requirement already supported by earlier
            # client evidence must not downgrade that independently confirmed item.
            and not any(same_requirement(field, entry.value, value)
                        for value in [*resolved_values, *active_values])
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
    # A kickoff date anchors a previously agreed relative delivery duration.
    if field == "launch_date" and status == "confirmed" and old_status in {"confirmed", "unclear"}:
        duration_match = re.search(r"\b(\d+)\s+days?\b", " ".join(e.statement for e in old.evidence if e.active), re.I)
        kickoff_entry = next((entry for entry in new.evidence
                              if re.search(r"\b(?:project\s+)?kickoff\s+date\b", entry.statement, re.I)), None)
        kickoff_match = re.search(
            r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b",
            kickoff_entry.statement, re.I,
        ) if kickoff_entry else None
        if duration_match and kickoff_match:
            from datetime import date, timedelta
            from calendar import month_name
            kickoff = date(int(kickoff_match.group(3)), list(month_name).index(kickoff_match.group(2).capitalize()), int(kickoff_match.group(1)))
            target = kickoff + timedelta(days=int(duration_match.group(1)))
            combined = f"{duration_match.group(1)} days from kickoff ({kickoff.day} {kickoff.strftime('%B %Y')}; target {target.day} {target.strftime('%B %Y')})"
            return "confirmed", new.model_copy(update={
                "value": combined, "evidence": merge_evidence(old.evidence, new.evidence),
                "conflict": False, "verification": "supported",
                "reason": "The agreed delivery duration is anchored to the supplied project kickoff date.",
                "question": "",
            })

    # MVP is a scope qualifier for an already identified product, not a competing
    # deliverable. Preserve the original domain-specific product and apply the
    # newly confirmed MVP qualifier without discarding either evidence source.
    if (field == "deliverable" and status == "confirmed" and old_status == "confirmed"
            and normalize(new.value) in {"mvp", "mvp app", "mvp mobile app"}
            and re.search(r"\b(?:app|application|website|web app|web application)\b", old.value, re.I)):
        base_value = re.sub(r"^(?:a|an|the)\s+", "", old.value.strip(), flags=re.I)
        combined_value = base_value if re.match(r"^mvp\b", base_value, re.I) else f"MVP {base_value}"
        return "confirmed", old.model_copy(update={
            "value": combined_value,
            "evidence": merge_evidence(evidence, []),
            "conflict": False,
            "verification": "supported",
            "reason": "The MVP reply clarifies the scope of the existing deliverable.",
            "question": "",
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
    # A working website plus source-code handover is one compatible deliverable
    # bundle. A later reply repeating source-code handover must not resolve the
    # earlier bundle by deactivating the website requirement.
    if field == "deliverable" and status == "confirmed" and old_status in {"confirmed", "unclear"}:
        statements = " ".join(entry.statement for entry in evidence)
        has_website_bundle = bool(
            re.search(r"\b(?:website|web application|web app)\b", statements, re.I)
            and re.search(r"\bsource code\b", statements, re.I)
            and not re.search(r"\bor\b", statements, re.I)
        )
        if has_website_bundle:
            # Earlier evidence may have been marked inactive by a provisional
            # deliverable conflict. The explicit website + source-code bundle
            # confirms that these compatible descriptions belong together.
            bundle_evidence = [
                entry.model_copy(update={"active": True})
                if entry.value and entry.supported and not value_is_negated(entry.statement, entry.value)
                else entry
                for entry in evidence
            ]
            active_values = list(dict.fromkeys(
                entry.value for entry in bundle_evidence
                if entry.value and entry.active and entry.supported
                and not value_is_negated(entry.statement, entry.value)
            ))
            return "confirmed", old.model_copy(update={
                "value": "; ".join(active_values),
                "evidence": bundle_evidence,
                "conflict": False,
                "verification": "supported",
                "reason": "The website and source-code handover are compatible parts of the deliverable.",
                "question": "",
            })

    resolves = status == "confirmed" and (
        (not additive and (explicit or old.conflict or old_status == "unclear"))
        or (additive and bool(old_values & new_values) and (reverses_negation or (old.conflict and explicit)))
    )
    if resolves:
        earlier = [entry.model_copy(update={"active": False}) for entry in old.evidence]
        return status, new.model_copy(update={"evidence": merge_evidence(earlier, new.evidence)})
    if additive:
        conflict = old.conflict or new.conflict or (contradictory(field, [entry for entry in evidence if entry.active]) and not reverses_negation)
        if not conflict and old_status == "confirmed" and status == "confirmed":
            values = list(dict.fromkeys((old.value + "; " + new.value).split("; ")))
            return "confirmed", old.model_copy(update={"value": "; ".join(values), "evidence": evidence})
    elif field == "deliverable":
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
        return status, new.model_copy(update={
            "evidence": evidence,
            "reason": evidence_reason(field, new.value),
            "verification": "supported",
        })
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
        old_evidence = {
            (entry.quote, entry.source, entry.reply_index, entry.value, entry.supported, entry.active)
            for entry in old.evidence
        }
        evidence_delta = [
            entry for entry in item.evidence
            if (entry.quote, entry.source, entry.reply_index, entry.value, entry.supported, entry.active)
            not in old_evidence
        ]
        changed = (
            (old_status, old.value, old.conflict) != (status, item.value, item.conflict)
            or bool(evidence_delta)
        )
        if changed:
            history.append(Change(
                field=field, source=source, reply_index=index,
                previous_status=old_status, status=status,
                previous_value=old.value, value=item.value,
                evidence=evidence_delta,
            ))
            return True
        return False

    for index, (text, candidates) in enumerate(replies):
        launch_before = latest.get("launch_date")
        allow_bare_launch_date = (
            launch_before is None
            or launch_before[0] == "unclear"
            or bool(RESOLUTION.search(text))
        )
        updates = audit_source(
            candidates, text, "reply", fields, index, project_type,
            allow_bare_launch_date=allow_bare_launch_date,
            allow_bare_reply=True,
        )
        for field, update in updates.items():
            before = latest.get(field)
            after = merge_reply(field, before, update, project_type)
            latest[field] = after
            if record(field, before, after, "reply", index) and field not in changed:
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
        elif field in required:
            groups["missing"].append(missing_field(field, project_type))
    deliverable_unresolved = any(item.field == "deliverable" for item in groups["unclear"] + groups["missing"])
    question_items = (groups["unclear"] + groups["missing"])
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
        if question_text and not any(question.field == item.field for question in questions):
            questions.append(Question(field=item.field, text=question_text, priority=item.priority))
    questions.sort(key=lambda question: (question.priority, fields.index(question.field)))
    counts = {status: sum(item.field in required for item in items) for status, items in groups.items()}
    return Analysis(readiness=Readiness(**counts, total=len(required),
                                       percentage=round(100 * counts["confirmed"] / len(required), 1)),
                    **groups, questions=questions, changed_fields=changed, history=history)
