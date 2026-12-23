# Exploratory 20-message stress run

## Scope and method

This run used 20 newly authored, deliberately messy messages in `backend/tests/exploratory_messages_20.json`. The set includes Hinglish/English mixing, informal fragments, negations, uncertain wording, conflicting values, and short replies.

The deterministic local extractor was run once per message. This is an **unlabelled exploratory smoke test**, not a gold-labelled accuracy benchmark. The counts below are the number of required-field statuses emitted across the 20 messages, not a score, accuracy percentage, or number of correctly understood messages.

## First run result

| Output status | Field classifications |
| --- | ---: |
| Confirmed | 18 |
| Unclear | 15 |
| Missing | 107 |
| Total | 140 |

CI run: [GitHub Actions push run 246](https://github.com/Mansi-rani/BriefReady/actions/runs/51376691664). The four jobs passed for that run. The exploratory runner printed the full per-message output in the backend job logs.

## Observed strengths

- A negated budget in M02 was kept unclear rather than confirmed.
- Competing launch dates in M04 and M20 were kept unclear.
- A short standalone reply in M15 was not promoted to a confirmed launch date without the prior conversation context.
- Competing page counts in M17 and payment options in M18 were kept unclear.
- Tentative brand work in M13 was not confirmed.
- A negative tracking statement in M19 did not become a confirmed tracking feature.

## Observed gaps to address

- M05: "dental clinic site" was not recognized as a deliverable, and the inverted phrase "Content I will provide" was not recognized as content ownership.
- M10: "should not go live before 15 March" was incorrectly treated as a confirmed launch date; it is a launch restriction, not an agreed launch date.
- M12: "Android, iOS bilkul nahi" was kept as an unclear platform conflict instead of isolating Android as the requested platform and excluding iOS.
- M16: the Hinglish fragment "haan 40k ke aas paas, INR. Content hum provide karenge" was not extracted. It needs context from the prior client conversation and broader language coverage.
- M01/M08: some informal feature descriptions were not mapped to the current narrow feature vocabulary.

## Interpretation

The exploratory run exposed real coverage gaps. Do not report it as "18/20 correct" or claim an accuracy percentage. It has no independent gold labels and includes intentionally context-dependent replies. Add separately reviewed expected labels before calculating precision/recall. Re-run the same corpus after fixes to show changes, and preserve this first-run result as the baseline.


## Follow-up fixes in progress

The first run exposed the dental-clinic/content-owner, launch restriction, and Hinglish platform/content patterns listed above. Backend rules and regression tests have since been updated on the working branch. A fresh CI run is pending; do not treat these follow-up fixes as verified until that run passes. Browser-side generated rules must also be kept in sync before deployment.
