# Validation notes

## Reproducible local benchmark

The repository includes a separately authored set of 21 labelled cases, with 10 ordinary and 11 adversarial or ambiguous requests, including the mixed bakery request used in the Round 3 regression test. Run `python -m tests.benchmark` from `backend` to obtain current results. Labels list confirmed, unclear, and conflicting fields. Fields absent from the first two lists are considered missing.

False-confirmed rate is the proportion of cases with at least one confirmed field outside the expected confirmed set. Missing recall is the number of correctly predicted missing fields divided by labelled missing fields. Conflict recall is the number of correctly flagged conflicting fields divided by labelled conflicts. The script also reports false-positive conflicts and mean local processing time.

The benchmark covers the deterministic local extractor only. Its latency excludes HTTP, browser rendering, and provider calls. The small, curated dataset is useful for regression testing and does not establish production accuracy. Semantic-provider performance and end-to-end latency require separate measurement with a configured provider.

## Verified CI results

At working-branch commit `bfa1bc78da020e275a74c47617d778d83804833d`, GitHub Actions run [#1338](https://github.com/Mansi-rani/BriefReady/actions/runs/52304448895) passed **164 backend tests on Python 3.12 and 164 on Python 3.13**. The same run passed the browser extractor regression, workspace persistence, accessible navigation, mobile browser end-to-end smoke test, and live Render deployment smoke test. The 21-case labelled benchmark reported 0 false-confirmed cases, 60/60 missing-field recall, 11/11 conflict recall, zero false-positive conflicts, no label differences, and 2.21 ms mean local processing time on Python 3.12. These results apply only to the small curated benchmark and deterministic local extractor; they do not establish semantic-provider accuracy or general production accuracy. The 20-message exploratory corpus is unlabelled and is not an accuracy evaluation. The live deployment smoke test checked the Render homepage, health endpoint, example response, and a reply-analysis flow. Its analysis request initially received a transient HTTP 502 and succeeded on retry. The smoke test does not prove that Render is running this tested branch commit.

The Round 3 bakery regression verifies that “may add delivery tracking later” is not promoted to a confirmed first-release feature, a product-photo commitment does not settle website-copy ownership, and an explicitly excluded mobile application is not treated as a competing deliverable. The same labelled request is checked by both the Python and browser-only extractors.

## Usability testing status

A repeatable usability test protocol is provided separately. **No participant usability sessions or measured time-saving study are claimed for this implementation.** Do not interpret the protocol as completed testing. If sessions are conducted later, record tasks, timings, errors, and feedback with consent before reporting aggregate results.

## Production and provider limitations

The latest CI smoke test confirms that the deployed API responded to health, example, and reply-analysis requests, but it does not identify the currently deployed build SHA or prove live semantic-provider accuracy. Local benchmark time is not end-to-end latency: HTTP, browser rendering, and provider calls require separate measurements.

