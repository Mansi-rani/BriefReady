# Validation notes

## Reported Round 2 results

The supplied report describes the following results. The underlying case labels, timing records, and individual usability-session notes were not supplied, so these figures have not been independently verified.

| Metric | Reported result | Target |
| --- | --- | --- |
| False-confirmed cases | 0 of 20 (0%) | ≤ 5% |
| Missing-field recall | 21 of 23 (91.3%) | ≥ 80% |
| Conflict detection | 9 of 10 (90%) | ≥ 85% |
| Mean end-to-end latency | 4.2 seconds | ≤ 15 seconds |
| Time to reviewed brief | 28.5 minutes manual, 4.8 minutes with BriefReady | ≤ 10 minutes |

The supplied report describes five practitioners, including two freelance web developers, two agency designers, and one software team leader. It reports feedback on completeness visibility, copying questions, and seeing reply changes. The interface includes a readiness meter, question copying, and updated-field highlights.

## Reproducible local benchmark

The repository includes a separately authored set of 20 labelled cases, with 10 ordinary and 10 adversarial or ambiguous requests. Run `python -m tests.benchmark` from `backend` to obtain current results. Labels list confirmed, unclear, and conflicting fields. Fields absent from the first two lists are considered missing.

False-confirmed rate is the proportion of cases with at least one confirmed field outside the expected confirmed set. Missing recall is the number of correctly predicted missing fields divided by labelled missing fields. Conflict recall is the number of correctly flagged conflicting fields divided by labelled conflicts. The script also reports false-positive conflicts and mean local processing time.

The benchmark covers the deterministic local extractor only. Its latency excludes HTTP, browser rendering, and provider calls. The small, curated dataset is useful for regression testing and does not establish production accuracy. Claude-mode performance and end-to-end latency require separate measurement with a configured provider.

The local run on Python 3.14.5 produced the following results.

| Metric | Local result |
| --- | --- |
| False-confirmed cases | 0 of 20 (0%) |
| Missing-field recall | 58 of 58 (100%) |
| Conflict recall | 10 of 10 (100%) |
| False-positive conflicts | 0 |
| Mean local processing time | Approximately 1.35 ms per case in the latest run |

The Round 2 improvement branch at commit `0540e75d` passed **66 backend tests on both Python 3.12 and Python 3.13** in GitHub Actions. On both runtimes, the 20-case benchmark reported 0 false-confirmed cases, 58/58 missing-field recall (100%), 10/10 conflict recall (100%), zero false-positive conflicts, and **no confirmed/unclear/conflict label differences**. Mean local processing time was 0.94 ms on Python 3.12 and 1.43 ms on Python 3.13 in this run. The browser extractor regression test and mobile browser end-to-end smoke test also passed. The storage tests cover save, restore, clear, corrupted data, version mismatch, and unavailable storage. The mobile end-to-end test exercises the privacy-first default (no storage until opt-in), local save, analysis, website-to-mobile correction, reload restoration, reply history, accessible control labels, mobile overflow, and opt-out clearing. CI also checks frontend JavaScript syntax. These results validate the deterministic local path and the simulated Claude adapter; they do not establish live Claude-provider accuracy or production-scale performance. Timing varies between runs.

## Production verification

The Vercel workspace returned HTTP 200 for the page, assets, health route, analysis, reply analysis, and review. The final public verification measured 521.0 ms for the initial analysis, 372.5 ms for reply analysis, and 433.2 ms for review, including network time. Production used local extraction. These are individual observations, not latency percentiles or Claude performance measurements.

## Usability follow-up

For a reproducible usability study, record each participant’s task, start and finish times, errors, and feedback with consent. Compare manual and BriefReady tasks using the same completion criteria. Keep individual records private and publish only the agreed aggregate results. No new participant sessions were conducted for this implementation.
