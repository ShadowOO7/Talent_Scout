import json

import streamlit as st
from langgraph.types import Command

from scout.output import md, start
from scout.source import CURRENCY, Request

st.set_page_config(page_title="Talent Scout", page_icon="◎")
st.caption("TALENT SCOUT    /    MARKET RESEARCH")
st.title("Explore a hiring market")
session = st.session_state
if "run" not in session:
    with st.form("intake"):
        source = st.selectbox(
            "Data source",
            ["snapshot", "jobicy", "adzuna"],
            format_func={
                "snapshot": "Jobicy sample · 12 Dec 2026",
                "jobicy": "Jobicy · latest remote jobs",
                "adzuna": "Adzuna · city and country search",
            }.get,
        )
        st.caption(
            "Replay covers US Software Engineer and Account Executive ads. Try Engineer for a clarification."
        )
        a, b = st.columns(2)
        role = a.text_input("Role", "Software Engineer", max_chars=90)
        location = b.text_input("Location", "USA", max_chars=90)
        country = a.selectbox("Adzuna country", list(CURRENCY))
        currency = b.text_input("Pay currency", "USD", max_chars=3)
        seniority = a.text_input("Seniority (optional)", max_chars=30)
        mode = b.selectbox("Work arrangement", ["any", "remote", "hybrid", "on-site"])
        target = st.number_input("Target sample", 1, 500, 20)
        model = st.checkbox(
            "Use OpenAI for planning, tool calls and extraction",
            help="Sends request and job excerpts to OpenAI. API charges may apply.",
        )
        if st.form_submit_button("Research market", type="primary"):
            try:
                req = Request(
                    role=role,
                    location=location,
                    country=country,
                    currency=currency.upper(),
                    mode=mode,
                    seniority=seniority,
                    target=target,
                    source=source,
                )
                with st.spinner("Checking the request and gathering evidence…"):
                    session.run = start(req, model)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
else:
    graph, config, state = session.run
    if st.button("New search"):
        del session.run
        st.rerun()
    if state.get("__interrupt__"):
        st.subheader("Refine the search")
        with st.form("clarification" + str(len(state.get("history", [])))):
            reply = {
                k: st.text_input(q, max_chars=90)
                for k, q in state["__interrupt__"][0].value.items()
            }
            if st.form_submit_button("Continue", type="primary"):
                with st.spinner("Resuming search…"):
                    session.run = (
                        graph,
                        config,
                        graph.invoke(Command(resume=reply), config),
                    )
                st.rerun()
    elif state.get("stopped"):
        st.warning(state["stopped"])
    else:
        data = state["brief"]
        a, b = st.columns(2)
        a.download_button("Download Markdown", md(data), "brief.md")
        b.download_button("Download JSON", json.dumps(data, indent=2), "brief.json")
        st.markdown(md(data))
