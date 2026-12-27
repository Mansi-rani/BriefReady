
"""Itemised requirements with status, exact client quotes and history."""

import re

FEATURES = (
    ("Browsing without login", r"browse without (?:logging[- ]?in|login|an account)"),
    ("Admin panel", r"admin(?:istrator)? (?:panel|dashboard)|administrators? (?=should be able to manage)"),
    ("Home delivery", r"home delivery"),
    ("Order tracking", r"order tracking|track(?:ing)? (?:their |the )?orders?"),
    ("Online ordering", r"online order(?:ing|s)?(?: kar)?|order online|ordering"),
    ("Online payment", r"online (?:course )?payments?|payments? online|payment (?:integration|processing|gateway)|upi payments?|pay online|online transactions?"),
    ("Table reservations", r"table (?:reservations?|booking)"),
    ("Book borrowing", r"borrow"),
    ("Reservations", r"reservations?|reserve"),
    ("Online booking", r"booking|book (?:tour )?packages"),
    ("Appointment requests", r"request appointments|appointment (?:booking|requests?)(?! )"),
    ("Appointment approval", r"approve or reject"),
    ("Doctor accounts", r"doctors? should have (?:separate )?accounts"),
    ("User accounts / login", r"(?:create )?(?:an )?accounts?|log[- ]?in|logging in"),
    ("Student registration", r"register(?: online)?|registration"),
    ("Email notifications", r"email notifications?"),
    ("Notifications", r"notification(?: system|s)?"),
    ("Map", r"map"),
    ("Blog", r"blog(?: section)?"),
    ("Project updates", r"update projects"),
    ("Downloadable resume", r"(?:downloadable )?resume"),
    ("Mobile support", r"mobile (?:phones?|devices?)|mobile (?:mein|par) (?:bhi )?(?:properly )?work|mobile[- ](?:friendly|responsive)"),
    ("Product listings", r"product listings?|products? dekh|see (?:our )?products?|view products?|browse products?"),
    ("Menu", r"view the menu"),
    ("Opening hours", r"(?:restaurant )?timings|opening hours|consultation timings"),
    ("Contact", r"contact(?: us| information| page)?"),
    ("Courses", r"(?:available )?courses(?! payments?)"),
    ("Teacher profiles", r"teachers"),
    ("Tour packages", r"view tour packages"),
    ("Doctor listings", r"view available doctors"),
    ("Cake catalogue and prices", r"view cakes|check prices"),
    ("Restaurant listings", r"restaurant listings"),
    ("Projects", r"projects(?: page)?"),
    ("Skills", r"skills"),
    ("Design theme", r"(?:\w+ and \w+|dark|light) theme|minimalist design|simple design|\w+ highlights|smooth animations"),
    ("Reference website", r"reference (?:web)?site"),
    ("Advanced features", r"advanced features"),
    ("Home page", r"Home(?=,)"),
    ("About page", r"About(?=,| and| page)"),
    ("Services page", r"Services(?=,| and| page)"),
)
COMPETITOR_CONTEXT = re.compile(
    r"\b(?:competitor|competitors|other company|another company|"
    r"similar website|existing website|reference website)\b",
    re.I,
)
UNSURE = re.compile(
    r"\b(?:not sure|unsure|undecided|maybe|perhaps|might|may\s+(?:need|want|require)|(?:have not|haven't|not) (?:yet )?decided|decide nahi)\b",
    re.I,
)
EXCLUDED = re.compile(
    r"\b(?:do not|don't|does not|not (?:be )?(?:required|needed|necessary)|no need|without|remove|nahi chahiye|handled (?:at|in|offline))\b",
    re.I,
)
DEFERRED = re.compile(
    r"\b(?:later|next version|future|phase (?:two|2)|postpone)\b",
    re.I,
)


def clauses(text):
    return [
        clause.strip(" ,")
        for clause in re.split(
            r"(?<=[.!?;])\s+|\n+|,?\s+(?:but|however)\s+",
            text,
            flags=re.I,
        )
        if clause.strip(" ,")
    ]


def build_checklist(client_text, replies):
    items = {}
    sources = [(client_text, "client", None)] + [
        (reply, "reply", index)
        for index, reply in enumerate(replies)
    ]

    for text, source, index in sources:
        found = {}

        for clause in clauses(text):
            if clause.endswith("?"):
                continue

            taken = []

            for name, pattern in FEATURES:
                for match in re.finditer(
                    rf"\b(?:{pattern})(?!\w)",
                    clause,
                    re.I,
                ):
                    if any(
                        match.start() < end and start < match.end()
                        for start, end in taken
                    ):
                        continue

                    taken.append(match.span())


                    if COMPETITOR_CONTEXT.search(clause):
                        status = "unclear"
                    elif name == "Browsing without login":
                        status = "confirmed"
                    elif UNSURE.search(clause):
                        status = "unclear"
                    elif EXCLUDED.search(clause):
                        status = "excluded"
                    elif name == "Reference website" and re.search(
                        r"\blater\b", clause, re.I
                    ):
                        status = "missing"
                    elif DEFERRED.search(clause) and not re.search(
                        r"\brequired\b", clause, re.I
                    ):
                        status = "deferred"
                    else:
                        status = "confirmed"

                    found.setdefault(name, []).append((status, clause))

        for name, mentions in found.items():
            statuses = {status for status, _ in mentions}
            status = mentions[-1][0]

            if {"confirmed", "excluded"} <= statuses:
                status = "unclear"

            item = items.setdefault(
                name,
                {"name": name, "history": []},
            )
            item["status"] = status
            item["history"] += [
                {
                    "status": mention_status,
                    "quote": quote,
                    "source": source,
                    "reply_index": index,
                }
                for mention_status, quote in mentions
            ]

    return list(items.values())
