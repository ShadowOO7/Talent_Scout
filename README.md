# Talent Market Scout

Turn a hiring request into a short, auditable market brief. The Python agent uses LangGraph for decisions and human input, LangChain for tool calling and structured extraction, and Pydantic for the final report. Use the Streamlit interface or the CLI.

[Design note](WRITEUP.md) · [Failure cases](FAILURES.md) · [2 min 24 s captioned walkthrough](Walkthrough.mp4) · [Clear request](samples/clear/brief.md) · [Ambiguous request](samples/ambiguous/brief.md)

## Start locally

Use Python 3.12. From the repository root on macOS or Linux, run the following.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m streamlit run app.py
```

On Windows, create the environment with `py -3.12 -m venv .venv` and activate it using `.venv\Scripts\Activate.ps1` in PowerShell. Use `requirements.txt` alone if you only want the app. Open the local URL printed by Streamlit. Leave the model checkbox off to replay without credentials.

## Run the full agent

Copy `.env.example` to `.env` with `cp .env.example .env` on first setup. Set OPENAI_API_KEY locally. The default model is gpt-4o-mini. For city searches add ADZUNA_APP_ID and ADZUNA_APP_KEY from [Adzuna](https://developer.adzuna.com/). In Streamlit choose a live source and enable OpenAI, or use the CLI.

```bash
python -m scout "Software Engineer" USA --source jobicy --model
python -m scout "Data Analyst" Bangalore --country in --currency INR --source adzuna --model
python -m scout Engineer Texas --country us --source adzuna --model
```

Answer the last prompt with a discipline and a city or an explicit area such as "statewide Texas". Options include `--seniority Senior`, `--mode remote`, `--target 40` and `--out runs/example`. Output defaults to a unique directory under runs. Specifying an existing output directory replaces its brief files. CLI and UI share the same graph.

| Source | Coverage | Credentials |
| --- | --- | --- |
| snapshot (default) | 11 historical US remote ads across two role families | None |
| jobicy | Latest 100 remote ads globally, filtered locally. Try USA or Germany | None for data |
| adzuna | City or region search, up to three pages per title per attempt | Adzuna ID and key |

Use lower-case country codes us, gb, in, ca, au, de, fr or nl for Adzuna. Request the matching currency in uppercase. Jobicy uses the location text instead of the country selector. Without `--model` the graph calls the tool directly and uses keyword analysis. This lets reviewers reproduce the samples without network access. Live OpenAI mode sends the request and posting excerpts to the provider and may incur charges. Avoid confidential input. Never commit .env or personal run results.

## Reproduce both samples

```bash
python -m scout "Account Executive" USA --target 3 --out runs/clear
printf 'Software Engineer\n' | python -m scout Engineer USA --out runs/ambiguous
diff -r samples/clear runs/clear
diff -r samples/ambiguous runs/ambiguous
```

The [clear JSON](samples/clear/brief.json) uses three ads and skips the pause. The [ambiguous JSON](samples/ambiguous/brief.json) records the clarification and search counts of 7, 8 and 8. The second search found only one additional unique ad. Six of eight came from Temporal Technologies, so the estimated pay band has low confidence.

Data came from the [Jobicy remote jobs API](https://jobicy.com/api/v2/remote-jobs?count=100) on 12 December 2026. Each ad links back to Jobicy. The fixture preserves metadata and verbatim keyword matches instead of full descriptions. Use `python -m samples.rebuild /path/to/response.json` with the original feed format to inspect the selection procedure. Current results will change. Replay uses the historical date. Use a live source for actual hiring decisions and full-context model analysis.

## How it works

```mermaid
flowchart TD
  A[Intake] --> B{Clear request?}
  B -->|No| C[Interrupt and resume]
  C --> A
  B -->|Yes| D[Search approved titles]
  B -->|Three unclear replies| S[Stop and explain]
  D --> E{Enough ads?}
  E -->|Below target and retries left| D
  E -->|Ready or limit reached| F[Parallel batches]
  E -->|Empty after retries| G[Validated brief]
  F --> G
```

| Module | Responsibility |
| --- | --- |
| scout/graph.py | Typed state, planning, interrupt, tool binding, conditional edges and Send |
| scout/source.py | HTTP retries, provider adapters, normalization, filters and deduplication |
| scout/report.py | Validated extraction, pay math, skill aliases, confidence and outlook |
| scout/output.py | Session setup, Markdown rendering and JSON export |
| app.py and scout/__main__.py | User input and same-thread resume |

State fields are grouped by lifetime. `request` holds validated inputs and `asof` freezes the date. `questions` contains pending prompts and `history` pairs them with answers. `variants` holds planned titles. Each `attempts` entry records the actual query and cumulative counts. `jobs` contains unique records. Parallel workers append to `batches` and `warnings`. A run ends with a validated `brief` or an explanatory `stopped` message.

## Reading the numbers

- Demand counts unique matching ads. Recency uses a calendar date difference of zero through seven days. Employers are grouped by display name.
- Disclosure counts complete, positive, ordered, non-predicted structured ranges across currencies. Comparable pay additionally requires a known period and the requested currency. Each ad contributes one annual midpoint. Hourly, weekly and monthly rates use 2,080, 52 and 12 respectively. Adzuna structured ranges are assumed annual in the market currency. No FX conversion is attempted.
- The middle 50% uses inclusive linear interpolation between ordered midpoints. At least three comparable ads are required for a suggested band. Each skill counts once per ID. The suggested title preserves the clarified request.
- Each insight lists its supporting IDs. Join these to evidence in the JSON to inspect URLs, dates, raw ranges, pay exclusions and skills. The model extracts textual signals. Python computes all counts and pay statistics.
- Low confidence applies below five supporting ads, when one employer holds a majority, for keyword-only skills, or for pay coverage below one third or an interquartile spread over half the median. High requires at least 30 supporting ads, at least half the sample and no warnings. Other cases are Medium. These heuristics reduce overstatement on sparse or inconsistent data.
- Under ten ads or after provider issues, Competitive is explicitly provisional because the schema requires a label. Otherwise, 30 recent ads and at least ten employers imply Hard to fill. Two or fewer recent ads with at most five employers and a met target imply Favourable. Remaining cases are Competitive. These rules describe observed demand. They cannot establish candidate supply or time to hire.

## Verification and limitations

The tests run offline, including a Streamlit interaction, a 217-ad fan-out, simulated API faults and a real ChatOpenAI client with mocked HTTP responses. The live Jobicy path was exercised without a model. Paid OpenAI calls and authenticated Adzuna access were not verified. Review [failure handling and residual risks](FAILURES.md) before running a live demo. The captioned video is an edited terminal replay with no voice track.
