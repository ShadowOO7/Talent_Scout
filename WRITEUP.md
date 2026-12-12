# Talent Market Scout | Design note

**Question.** If a recruiter asks what to pay a software engineer in the US, how much confidence should they place in a number from a job feed?

## Architecture

I split the work into five LangGraph nodes. Intake validates the request and proposes equivalent titles. Clarify handles missing information. Search binds a LangChain tool to the model, checks the selected titles against the plan and fetches postings. Analyse runs parallel groups of 16 through structured extraction. Brief merges results and validates one Pydantic object for both Markdown and JSON.

The state keeps the request, date, questions, replies, search history, deduplicated ads, batch results, warnings and final report together. Conditional edges make both decisions visible. The model handles language, while Python calculates counts, midpoint quartiles and confidence from posting IDs. This separation makes it possible to check a claim without recreating a model response.

## Human input and recovery

“Engineer” pauses before the first fetch. The graph checkpoints the pending questions with an in-memory saver. The UI or CLI sends the answer through Command on the same thread. Intake checks the updated fields again. After three unclear replies the run stops with guidance. If the search falls short, it expands from 7 to 30 to 60 days and adds title variants while preserving geography.

## What can go wrong

In the US engineering replay, seven ads became eight after broadening. Six had comparable pay, giving a median annual midpoint of USD 223,230. Six also came from the same employer. A recruiter could mistake one employer’s salary practices for a national benchmark. The brief therefore marks the result Low and shows the sources.

Title matching misses some synonyms, and a skill mention can describe a company rather than a requirement. Keyword fallback also loses context. Pay disclosure excludes text-only offers. The required outlook is a demand proxy and remains provisional with little evidence. A process restart loses an unfinished clarification.

## Next steps

I would evaluate relevance against recruiter-labelled ads, measure the effect of weighting employers equally, and calibrate hiring pressure against actual time-to-fill data. For a shared deployment I would add persistent, user-scoped checkpoints and a retention policy.
