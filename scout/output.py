import json
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from .graph import build
from .report import Brief
from .source import Request


def start(request: Request, use_model: bool):
    load_dotenv()
    model = None
    if use_model:
        if not os.getenv("OPENAI_API_KEY"):
            raise ValueError("Set OPENAI_API_KEY in .env or disable model calls.")
        from langchain_openai import ChatOpenAI

        model = ChatOpenAI(
            model=os.getenv("OPENAI_MODEL") or "gpt-4o-mini", timeout=30, max_retries=1
        )
    g = build(model)
    config = {"configurable": {"thread_id": uuid4().hex}, "max_concurrency": 3}
    return g, config, g.invoke({"request": request.model_dump()}, config)


def md(data):
    b = Brief.model_validate(data)
    r = b.recommendations
    m = b.metrics
    notes = b.run_notes

    def band(v):
        return f"{m.currency} {v[0]:,.2f} – {v[1]:,.2f}" if v else "Insufficient data"

    lines = [
        "# Talent market brief",
        f"{notes['asof']} · {notes['request']['source']} · {m.postings} ads",
        b.summary,
        f"**{b.outlook}** — {b.reason}",
        "## Recommendations",
        f"- Suggested title — {r.title}\n- Annual pay — {band(r.annual_band)}\n- Lead with — {', '.join(r.skills) or 'No supported skills'}",
        "## Evidence",
        f"Middle 50% of annual midpoints — {band(m.middle_50)}",
        "Top employers — "
        + (", ".join(f"{k} ({v})" for k, v in list(m.employers.items())[:5]) or "None"),
        "\n".join(
            f"- **{i.confidence} · n={i.count}** — {i.finding}" for i in b.insights
        ),
        "## Run notes",
    ]
    for h in notes["questions"]:
        for k, q in h["questions"].items():
            lines.append(f"**{q}** {h['answers'][k]}")
    if not notes["questions"]:
        lines.append("No clarification needed.")
    lines.append(
        f"Analysed {m.postings} ads in {len(notes['batches'])} {'batch' if len(notes['batches']) == 1 else 'batches'} ({', '.join(sorted(set(notes['batches']))) or 'none'})."
    )
    for a in notes["attempts"]:
        lines.append(
            f"- {a['days']} days · {', '.join(a['titles'])} → {a['matched']} matches, {a['duplicates']} repeats, {a['unique']} cumulative."
        )
    lines.extend("**Caution** — " + w for w in notes["warnings"])
    lines.extend(notes["assumptions"])
    lines.append("## Source postings")
    for e in b.evidence:
        pay = (
            f"{m.currency} {e.annual_midpoint:,.2f} annual midpoint"
            if e.annual_midpoint
            else e.pay_note
        )
        lines.append(
            f"- [{e.id}]({e.url}) · {e.title}, {e.employer} · {e.location} · {e.posted} · {pay}"
        )
    return "\n\n".join(lines) + "\n"


def save(data, path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    (path / "brief.md").write_text(md(data), encoding="utf8")
    (path / "brief.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
