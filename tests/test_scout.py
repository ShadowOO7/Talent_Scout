import json
from datetime import date
from types import SimpleNamespace
import httpx
import pytest
from langgraph.types import Command
from scout.graph import build, Plan
from scout.report import Batch, Finding, annual, Brief
from scout.source import Feed, Request, ROOT, get_json, normalize, dedupe
from scout.output import md
from scout import source

CONFIG = {"configurable": {"thread_id": "test"}, "max_concurrency": 3}
DATA = json.loads((ROOT / "samples/feed.json").read_text())
TODAY = date(2026, 12, 12)


def run(role="Software Engineer", location="USA", graph=None, **kw):
    return (graph or build()).invoke(
        {
            "asof": "2026-12-12",
            "request": Request(role=role, location=location, **kw).model_dump(),
        },
        CONFIG,
    )


def test_clear():
    s = run("Account Executive", target=3)
    assert len(s["attempts"]) == 1 and not s.get("history")
    assert s["brief"]["metrics"]["annual_median"] == 116250
    assert "No clarification" in md(s["brief"])


def test_resume():
    graph = build()
    s = run("Engineer", "Texas", graph)
    assert set(s["__interrupt__"][0].value) == {"role", "location"}
    assert not s.get("jobs")
    s = graph.invoke(
        Command(resume={"role": "not sure", "location": "statewide Texas"}), CONFIG
    )
    assert list(s["__interrupt__"][0].value) == ["role"]
    s = graph.invoke(Command(resume={"role": "Software Engineer"}), CONFIG)
    assert s["request"]["location"] == "Texas" and len(s["history"]) == 2
    assert len(s["attempts"]) == 3 and not s["jobs"]
    assert s["brief"]["metrics"]["disclosure_pct"] is None
    assert s["brief"]["recommendations"]["annual_band"] is None


def test_stop_on_vague():
    graph = build()
    run("Engineer", graph=graph)
    for answer in ["", "I don't know", "any"]:
        s = graph.invoke(Command(resume={"role": answer}), CONFIG)
    assert s["stopped"] and not s.get("attempts")


def test_dedupe_and_trace():
    j = DATA[0]
    assert (
        len(dedupe([j, j | {"id": "x"}, j | {"id": "y", "url": "https://example.org"}]))
        == 1
    )
    s = run()
    assert [a["days"] for a in s["attempts"]] == [7, 30, 60]
    b = Brief(**s["brief"])
    assert b.metrics.postings == 8 and b.metrics.comparable == 6
    assert b.metrics.middle_50 == (203500, 244583.75)
    for i in b.insights:
        assert i.count == len(set(i.ids)) and set(i.ids) <= {e.id for e in b.evidence}
        assert i.confidence == "Low"


class Large(Feed):
    def fetch(self, *args):
        return [
            DATA[0]
            | dict(
                id=str(i),
                employer=f"Business {i}",
                url=f"https://example.org/{i}",
                text="Postgres PostgreSQL postgres Python, spark curiosity",
            )
            for i in range(217)
        ], []


def test_large():
    s = run(graph=build(feed=Large()))
    assert len(s["batches"]) == 14
    assert s["brief"]["metrics"]["skill_counts"] == {"PostgreSQL": 217, "Python": 217}
    assert s["brief"]["outlook"] == "Hard to fill"
    assert s["brief"]["metrics"]["annual_median"] is None


@pytest.mark.parametrize(
    "period,mult",
    [
        ("hourly", 2080),
        ("weekly", 52),
        ("monthly", 12),
        ("yearly", 1),
        ("unknown", None),
    ],
)
def test_pay(period, mult):
    j = dict(period=period, low=10, high=30, currency="USD", pay_note="reported")
    assert annual(j, "USD")[0] == (20 * mult if mult else None)
    assert annual(j, "EUR")[0] is None


def ad(**extra):
    return (
        dict(
            id=7,
            title="Data Analyst",
            company={"display_name": "A"},
            location={"display_name": "Bangalore"},
            redirect_url="https://example.org/job",
            created="2026-12-11",
            salary_min=100,
            salary_max=200,
        )
        | extra
    )


@pytest.mark.parametrize(
    "extra",
    [
        {"salary_is_predicted": "1"},
        {"salary_max": 5},
        {"salary_min": None},
        {"salary_min": "bad"},
        {"salary_max": "inf"},
        {"salary_min": -1},
    ],
)
def test_bad_pay(extra):
    j = normalize(ad(**extra), "adzuna", "in", TODAY)
    assert j.pay_note != "reported"


def test_partial(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "unused")
    monkeypatch.setenv("ADZUNA_APP_KEY", "unused")
    results = iter(
        [
            {
                "results": [
                    ad(),
                    {},
                    ad(id=8, created="2028-01-01"),
                    ad(id=9, title="Scientist"),
                ]
            },
            {},
        ]
    )
    monkeypatch.setattr(source, "get_json", lambda *a: next(results))
    s = run(
        "Data Analyst",
        "Bangalore",
        source="adzuna",
        country="in",
        currency="INR",
        graph=build(),
    )
    assert len(s["jobs"]) == 1 and s["brief"]["metrics"]["annual_median"] == 150
    assert "Invalid or unavailable feed" in s["warnings"]


@pytest.mark.parametrize(
    "status,count", [(401, 1), (429, 3), (500, 3), (408, 3), (200, 3), (0, 3)]
)
def test_retry(monkeypatch, status, count):
    calls = []

    def get(*a, **kw):
        calls.append(1)
        if not status:
            raise httpx.ReadTimeout("secret")
        return httpx.Response(status, text="malformed")

    monkeypatch.setattr(source.httpx, "get", get)
    monkeypatch.setattr(source.time, "sleep", lambda x: None)
    with pytest.raises(RuntimeError) as err:
        get_json("test")
    assert len(calls) == count and "secret" not in str(err.value)


def test_long_retry_after(monkeypatch):
    monkeypatch.setattr(
        source.httpx,
        "get",
        lambda *a, **kw: httpx.Response(429, headers={"Retry-After": "120"}),
    )
    with pytest.raises(RuntimeError, match="429"):
        get_json("test")


class Fake:
    def __init__(self, broken=False):
        self.broken = broken
        self.analyses = 0

    def with_structured_output(self, schema):
        def invoke(messages):
            if schema is Plan:
                return Plan(variants=[], role_question="", location_question="")
            self.analyses += 1
            if self.broken:
                return Batch(postings=[])
            return Batch(
                postings=[
                    Finding(
                        id=r["id"],
                        skills=["UnseenTool", "Python"],
                        pay_mentioned=True,
                        hiring_signal="invented",
                    )
                    for r in json.loads(messages[1][1])
                ]
            )

        return SimpleNamespace(invoke=invoke)

    def bind_tools(self, tools, tool_choice):
        assert tools[0].name == tool_choice == "search_jobs"
        return SimpleNamespace(
            invoke=lambda messages: SimpleNamespace(
                tool_calls=[
                    dict(
                        name="search_jobs",
                        args={
                            "titles": [
                                "unapproved" if self.broken else "Software Engineer"
                            ]
                        },
                    )
                ]
            )
        )


@pytest.mark.parametrize("broken", [False, True])
def test_model(broken):
    model = Fake(broken)
    s = run(graph=build(model), target=2)
    assert model.analyses == (2 if broken else 1)
    assert bool(s["warnings"]) == broken
    assert "unseentool" not in s["brief"]["metrics"]["skill_counts"]
    assert not any(e["urgency"] for e in s["brief"]["evidence"])


def test_interface():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    app.text_input[0].set_value("Engineer")
    app.button[0].click().run()
    assert "specific" in app.text_input[0].label
    app.text_input[0].set_value("Software Engineer")
    app.button[-1].click().run()
    assert not app.exception and "8 distinct" in app.markdown[-1].value


def test_openai_transport():
    """Exercise the actual ChatOpenAI serializers with a local HTTP transport."""
    from langchain_openai import ChatOpenAI

    seen = []

    def respond(req):
        body = json.loads(req.content)
        msg = {"role": "assistant"}
        if "tools" in body:
            seen.append("tool")
            assert body["tools"][0]["function"]["name"] == "search_jobs"
            msg["tool_calls"] = [
                {
                    "id": "call_test",
                    "type": "function",
                    "function": {
                        "name": "search_jobs",
                        "arguments": json.dumps({"titles": ["Software Engineer"]}),
                    },
                }
            ]
        else:
            name = body["response_format"]["json_schema"]["name"]
            seen.append(name)
            result = (
                {"variants": [], "role_question": "", "location_question": ""}
                if name == "Plan"
                else {
                    "postings": [
                        dict(
                            id=j["id"],
                            skills=["PostgreSQL"],
                            pay_mentioned=False,
                            hiring_signal="",
                        )
                        for j in json.loads(body["messages"][-1]["content"])
                    ]
                }
            )
            msg["content"] = json.dumps(result)
        return httpx.Response(
            200,
            json=dict(
                id="test",
                object="chat.completion",
                model="gpt-4o-mini",
                created=1,
                choices=[dict(index=0, message=msg, finish_reason="stop")],
            ),
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        llm = ChatOpenAI(
            api_key="test-only",
            model="gpt-4o-mini",
            http_client=client,
            max_retries=0,
            use_responses_api=False,
        )
        s = run(graph=build(llm), target=2)
        assert seen == ["Plan", "tool", "Batch"]
        assert not s["warnings"]
        assert s["brief"]["run_notes"]["batches"] == ["model + keywords"]


def test_replay_files():
    for folder, role, target in [
        ("clear", "Account Executive", 3),
        ("ambiguous", "Engineer", 20),
    ]:
        g = build()
        s = run(role, graph=g, target=target)
        if folder == "ambiguous":
            s = g.invoke(Command(resume={"role": "Software Engineer"}), CONFIG)
        path = ROOT / "samples" / folder
        assert s["brief"] == json.loads((path / "brief.json").read_text())
        assert md(s["brief"]) == (path / "brief.md").read_text()


def test_live_feed_semantics(monkeypatch):
    raw = {
        "id": 1,
        "jobTitle": "Data Analyst",
        "jobGeo": "USA",
        "companyName": "Acme",
        "url": "https://example.org/1",
        "pubDate": "2026-12-11",
        "expiryDate": "2027-01-01",
        "salaryMin": 20,
        "salaryMax": 40,
        "salaryCurrency": "USD",
        "salaryPeriod": "hourly",
    }
    calls = []

    def fetch(url):
        calls.append(url)
        return {"jobs": [raw, raw | dict(id=2, expiryDate="2026-12-01"), {"id": 3}]}

    monkeypatch.setattr(source, "get_json", fetch)
    s = run("Data Analyst", source="jobicy")
    assert len(calls) == 1 and len(s["jobs"]) == 1
    assert s["brief"]["metrics"]["annual_median"] == 62400
    assert s["brief"]["recommendations"]["annual_band"] is None
