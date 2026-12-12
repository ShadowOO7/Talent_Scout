#Talent Market Scout

##Architecture

I built this as five LangGraph nodes. Intake validates the request and proposes equivalent titles, and Clarify handles any missing information. Search binds a LangChain tool to the model, checks the selected titles against the plan and fetches postings. Analyse puts those postings through structured extraction in parallel groups of 16. Brief then merges the results and validates a single Pydantic object, which serves both the Markdown and JSON outputs.

The request, date, questions, replies, search history, deduplicated ads, batch results, warnings and final report all sit together in the state. Conditional edges make both decisions visible. I leave language to the model and let Python calculate counts, midpoint quartiles and confidence from posting IDs, so you can check a claim without recreating a model response.

##Human input and recovery

A request for just "Engineer" pauses before anything is fetched. The graph checkpoints the pending questions with an in-memory saver, and the UI or CLI sends the answer through Command on the same thread. Intake checks the updated fields again. If three replies in a row are unclear, the run stops and offers guidance.

When a search falls short, it expands from 7 to 30 to 60 days and adds title variants. It keeps the same geography.

##What can go wrong

In the US engineering replay, seven ads became eight after broadening. Six had comparable pay, and their median annual midpoint was USD 223,230. Six also came from the same employer. A recruiter could easily read one employer's salary practices as a national benchmark, so the brief marks the result Low and shows the sources.

Title matching misses some synonyms. A skill mention can describe the company instead of a requirement, and keyword fallback loses context too. Relying on disclosed pay leaves out text-only offers. The required outlook is only a proxy for demand, and it stays provisional when evidence is thin. An unfinished clarification is lost if the process restarts.

##Next steps

I want to evaluate relevance against ads that recruiters have labelled, see what happens when employers are weighted equally, and calibrate hiring pressure against real time-to-fill data. A shared deployment would also need persistent checkpoints scoped to each user and a retention policy.
