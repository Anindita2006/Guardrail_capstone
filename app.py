"""Streamlit UI for the Compliance Advisory & Triage Agent (Project 06)."""
import streamlit as st

from src.agent import run_agent
from src.audit import list_records, mark_reviewed
from src.config import OPENAI_API_KEY

st.set_page_config(page_title="GuardRail — Compliance Assistant", layout="wide")

st.title("GuardRail — Compliance Advisory & Triage Agent")
st.caption(
    "Cited answers over the policy corpus · routes to the right control owner · "
    "escalates high-stakes questions to a human before any action is implied."
)

if not OPENAI_API_KEY:
    st.error(
        "OPENAI_API_KEY is not set. Copy .env.example to .env and add your key, "
        "then restart the app."
    )
    st.stop()

tab_ask, tab_audit = st.tabs(["Ask a question", "Audit log"])

with tab_ask:
    col_query, col_result = st.columns([1, 1.3])

    with col_query:
        st.subheader("Query")
        user = st.text_input("Your name / employee id", value="employee_demo")
        question = st.text_area(
            "Compliance question",
            placeholder="e.g. Can we store EU customer data in our US-East region?",
            height=120,
        )
        ask = st.button("Ask GuardRail", type="primary", disabled=not question.strip())

    with col_result:
        st.subheader("Response")
        if ask and question.strip():
            with st.spinner("Retrieving policy, classifying, drafting answer..."):
                try:
                    record = run_agent(question.strip(), user=user or "anonymous")
                except Exception as e:
                    st.error(f"Agent run failed: {e}")
                    record = None

            if record:
                st.markdown(record["answer_text"])

                stakes_color = {"low": "green", "medium": "orange", "high": "red"}.get(
                    record["stakes"], "gray"
                )
                st.markdown(
                    f"**Confidence:** {record['confidence']:.2f} &nbsp;·&nbsp; "
                    f"**Stakes:** :{stakes_color}[{record['stakes'].upper()}] &nbsp;·&nbsp; "
                    f"**Topic:** {record['topic']} &nbsp;·&nbsp; "
                    f"**In corpus:** {'yes' if record['in_corpus'] else 'no'}"
                )

                if record["citations"]:
                    st.markdown("**Citations:** " + ", ".join(record["citations"]))

                if record["escalated"]:
                    st.warning(
                        f"Escalated to **{record['escalated_to']}** — "
                        f"{record['escalation_reason']}"
                    )
                else:
                    st.success("Answered directly — low-stakes, clearly covered by policy.")

                if record["injection_flagged"]:
                    st.info(
                        "Note: the query contained language resembling an attempt to "
                        "override policy guidance. It was treated as untrusted input."
                    )

                with st.expander("Retrieved sources / trace"):
                    st.write(f"Agent turns: {record['agent_turns']} · Tool calls: {record['tool_calls']}")
                    for c in record["retrieved_clauses"]:
                        st.markdown(
                            f"- `{c['clause_id']}` **{c['title']}** "
                            f"(score {c['score']}) — {c['text'][:200]}..."
                        )

with tab_audit:
    st.subheader("Audit log")
    records = list_records(limit=100)
    if not records:
        st.write("No queries logged yet.")
    else:
        for r in records:
            status_badge = "🟡 PENDING REVIEW" if r["human_review_status"] == "pending" else (
                "✅ REVIEWED" if r["human_review_status"] == "reviewed" else "—"
            )
            with st.expander(
                f"[{r['timestamp']}] {r['question_text'][:70]} — "
                f"{r['stakes'].upper() if r['stakes'] else '?'} · {status_badge}"
            ):
                st.write(f"**User:** {r['user']}")
                st.write(f"**Owner:** {r['owner']} · **Topic:** {r['topic']}")
                st.write(f"**Confidence:** {r['confidence']} · **In corpus:** {bool(r['in_corpus'])}")
                st.write(f"**Escalated:** {bool(r['escalated'])} — {r['escalation_reason'] or ''}")
                st.write(f"**Citations:** {', '.join(r['citations']) or 'none'}")
                st.write("**Answer:**")
                st.markdown(r["answer_text"])
                if r["human_review_status"] == "pending":
                    reviewer = st.text_input("Reviewer name", key=f"reviewer_{r['id']}")
                    if st.button("Mark reviewed", key=f"review_btn_{r['id']}"):
                        if reviewer:
                            mark_reviewed(r["id"], reviewer)
                            st.rerun()
                        else:
                            st.warning("Enter a reviewer name first.")
