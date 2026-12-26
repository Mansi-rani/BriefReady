# Validation notes

## Reproducible local benchmark

The repository includes a separately authored set of 21 labelled cases, with 10 ordinary and 11 adversarial or ambiguous requests, including the mixed bakery request used in the Round 3 regression test. Run `python -m tests.benchmark` from `backend` to obtain current results. Labels list confirmed, unclear, and conflicting fields. Fields absent from the first two lists are considered missing.

False-confirmed rate is the proportion of cases with at least one confirmed field outside the expected confirmed set. Missing recall is the number of correctly predicted missing fields divided by labelled missing fields. Conflict recall is the number of correctly flagged conflicting fields divided by labelled conflicts. The script also reports false-positive conflicts and mean local processing time.

The benchmark covers the deterministic local extractor only. Its latency excludes HTTP, browser rendering, and provider calls. The small, curated dataset is useful for regression testing and does not establish production accuracy. Claude-mode performance and end-to-end latency require separate measurement with a configured provider.

## Verified CI results

At working-branch commit `88a7f6cf9923f59e8f3df2cc4092be85946e9a79`, GitHub Actions passed **93 backend tests on Python 3.12 and 93 on Python 3.13**, plus the browser extractor regression suite (21 labelled cases), the mobile browser end-to-end smoke test, and PDF report-content export checks. The 21-case labelled benchmark reported 0 false-confirmed cases, 100% missing-field recall, 100% conflict recall, zero false-positive conflicts, and no label differences. Mean local processing time in that run was 1.53 ms on Python 3.12 and 2.07 ms on Python 3.13. The 20-message exploratory corpus emitted 20 confirmed, 18 unclear, and 102 missing field classifications across 140 required-field slots. Those exploratory counts are not correctness scores because that corpus has no independent gold labels. The benchmark and smoke tests validate the deterministic local path and simulated Claude adapter; they do not establish live Claude-provider accuracy or production-scale performance. See the [successful CI run](https://github.com/Mansi-rani/BriefReady/actions/runs/51930029275).

The Round 3 bakery regression verifies that “may add delivery tracking later” is not promoted to a confirmed first-release feature, a product-photo commitment does not settle website-copy ownership, and an explicitly excluded mobile application is not treated as a competing deliverable. The same labelled request is checked by both the Python and browser-only extractors.

## Usability testing status

A repeatable usability test protocol is provided separately. **No participant usability sessions or measured time-saving study are claimed for this implementation.** Do not interpret the protocol as completed testing. If sessions are conducted later, record tasks, timings, errors, and feedback with consent before reporting aggregate results.

## Production and provider limitations

The default deployed configuration uses the deterministic local extractor. A live Claude provider call has not been independently verified with production credentials. Local processing time is not end-to-end latency: HTTP, browser rendering, and provider calls require separate measurements.

