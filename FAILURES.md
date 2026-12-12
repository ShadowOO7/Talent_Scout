# Failure handling and verification

Run `python -m pytest -q` from the root. Test names below refer to tests/test_scout.py. The tests cover selected boundaries. A successful run does not establish live provider availability.

| Situation | Behaviour and limitation | Check |
| --- | --- | --- |
| Clear request | Bypass the interrupt and stop once enough ads arrive | test_clear |
| Missing discipline or ambiguous state | Ask only unclear fields, merge answers and recheck on the same thread | test_resume, test_interface |
| Empty or repeatedly vague reply | Re-prompt and stop after three replies. Local ambiguity vocabulary is finite | test_stop_on_vague |
| Niche role, small area or zero matches | Widen dates and titles twice. Keep accepted ads. With no evidence emit null pay and an explicit provisional outlook | test_resume, test_dedupe_and_trace |
| More than 200 ads | Dispatch 16 per worker, three concurrent workers in the app. Collect by batch index. 217 records produce 14 groups | test_large |
| Overlap across pages or windows | Prefer the latest row by ID, URL without fragment, or normalized title/employer/location. Similar requisitions can collapse | test_dedupe_and_trace |
| Expired, future, unrelated or malformed ads | Reject invalid records and count malformed rows per fetch. Expiry is checked where supplied | test_partial, test_live_feed_semantics |
| Hourly, annual, missing period or foreign currency | Normalize supported periods and exclude unknown bases or other currencies. Part-time assumptions may overstate earnings | test_pay |
| Predicted, inverted, one-sided, negative or nonfinite pay | Exclude from disclosed ranges and salary calculations. A single usable midpoint cannot set a band | test_bad_pay, test_live_feed_semantics |
| No salaries | Return null median and band. Do not invent market pay | test_large |
| Duplicate aliases or misleading mentions | Merge Postgres and PostgreSQL. Require Apache Spark rather than the verb spark. Other ambiguous terms may remain | test_large |
| Timeout, 408, 429, server errors or invalid JSON | Ten-second HTTP operation timeout, at most three transport attempts with 1 and 2 second backoff. Respect numeric Retry-After up to eight seconds. Stop on longer or date-based waits | test_retry, test_long_retry_after |
| Unauthorized API or interrupted pagination | Stop further requests to the failed source for this run. Keep earlier rows and show sanitized issues. Subsequent graph attempts record the blocked state | test_retry, test_partial |
| Bad tool name, invalid title or missing call | Reject the call and use the allowed plan. Credentials remain inside the adapter | test_model, test_openai_transport |
| Wrong IDs or malformed model batch | Retry extraction once, then use the local dictionary. Ignore skill strings absent from the ad. The provider SDK may retry transport separately | test_model |
| Stale saved output | Compare regenerated Markdown and JSON with both committed samples | test_replay_files |

## Operational checks

- If a model key is missing, configure .env and restart or turn off model calls. Invalid credentials may cause the model path to fall back. Check warnings and batch methods before describing a result as model-generated.
- A paused browser session depends on the running Streamlit process. Start a new search after a restart. A CLI cancellation exits without a new brief.
- Jobicy fetches one latest page per run. Expanding the date window only refilters that page. An on-site request needs a different source. Adzuna filters work arrangement by text and can miss synonyms or negation.
- Local rules inspect at most 5,000 description characters. The model receives up to 2,400 per ad. Snapshot text contains matched terms only. Model-proposed variants can drift, so inspect the attempt titles and source links before sharing a recommendation.
- A calendar-day cutoff includes today. Feed coverage, lag, duplicated employers, outliers and omitted compensation can bias comparisons. For an empty or provisional result, check provider warnings and rerun with an appropriate market before advising a client.
