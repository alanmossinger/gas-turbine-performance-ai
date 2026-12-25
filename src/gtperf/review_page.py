"""The review page: streamlit run src/gtperf/review_page.py"""

import re
from urllib.parse import quote

import pandas as pd
import streamlit as st

from gtperf.agent.conflict_tools import get_case, load_run
from gtperf.agent.review_queue import WAITING, load_queue
from gtperf.decisions import decide, load_decisions, rejected_without_answer
from gtperf.documents import PLANS_URL, SITE_PLANS
from gtperf.golden_record import update_golden_record
from gtperf.rule_proposals import RULE_RUN

ANSWER_WORDS = {
    "A": "Keep the EIA value",
    "B": "Use the EPA value",
    "C": "Both are right",
    "D": "Cannot decide",
}
FIELD_ROWS = {
    "capacity": ("epa_mw", "nameplate_mw", "{:.1f} MW"),
    "start_year": ("epa_start_year", "eia_operating_year", "{:.0f}"),
}


def plain(text: str) -> str:
    """Show text exactly as written: no links, images or formatting from it."""
    return re.sub(r"([^\w\s])", r"\\\1", text)


def proposed_by(run_id: str) -> str:
    """Who made a proposal: a rule or the agent."""
    return "rule" if run_id.startswith(RULE_RUN) else "agent"


def show_quotes(quotes: str) -> None:
    """Each quote, with a link to the page of the public document it came from."""
    for line in quotes.splitlines():
        source = re.match(r"(\w+) page (\d+): (.*)", line)
        if source and source[1] in SITE_PLANS:
            url = f"{PLANS_URL}{quote(SITE_PLANS[source[1]])}#page={source[2]}"
            st.markdown(f"[{plain(source[1])}, page {source[2]}]({url})")
            line = source[3]
        st.code(line, language=None, wrap_lines=True)


def show_proposal(proposal: pd.Series) -> None:
    """The two values, the proposed answer, and the evidence behind it."""
    author = proposed_by(proposal["run_id"])
    case = get_case(proposal["case_id"])
    epa, eia, style = FIELD_ROWS[proposal["field"]]
    st.subheader(f"{case['plant_name']}, generator {case['eia_generator_id']}")
    st.caption(
        f"{case['prime_mover']} · case {case['case_id']} · proposed by the {author}"
    )
    left, middle, right = st.columns(3)
    left.metric("EPA", style.format(case[epa]))
    middle.metric("EIA", style.format(case[eia]))
    right.metric("Proposed answer", ANSWER_WORDS[proposal["answer"]])
    st.markdown("**Reason**")
    st.markdown(plain(proposal["reason"]))
    if proposal["calculations"]:
        st.markdown("**Calculations, checked by code**")
        st.code(proposal["calculations"], language=None)
    if proposal["quotes"]:
        st.markdown("**Quotes, found word for word on the page**")
        show_quotes(proposal["quotes"])
    if author == "rule":
        return
    with st.expander("What the agent looked at"):
        for call in load_run(proposal["run_id"]):
            if call["tool"] != "propose_change":
                values = ", ".join(str(value) for value in call["inputs"].values())
                st.text(f"{call['tool']}: {values}")


def review_tab(to_review: pd.DataFrame, reviewer: str) -> None:
    """Choose one proposal, read it, and approve, reject or correct it."""
    if to_review.empty:
        st.success("Nothing is waiting for review.")
        return
    names = {
        i: f"{row.case_id} · {row.field.replace('_', ' ')} · "
        f"{ANSWER_WORDS[row.answer]} ({proposed_by(row.run_id)})"
        f"{'' if row.status == WAITING else ' · rejected, needs an answer'}"
        for i, row in zip(to_review.index, to_review.itertuples(), strict=True)
    }
    chosen = st.selectbox("Proposal", to_review.index, format_func=names.get)
    proposal = to_review.loc[chosen]
    show_proposal(proposal)
    rejected_before = proposal["status"] != WAITING
    if rejected_before:
        st.info("You rejected this proposal. Choose the right answer to settle it.")
    others = [answer for answer in ANSWER_WORDS if answer != proposal["answer"]]
    corrected = st.selectbox(
        "Right answer, if you reject and know it",
        ["", *others],
        format_func=lambda answer: ANSWER_WORDS.get(answer, "Not known"),
        key=f"corrected {chosen}",
    )
    note = st.text_input("Note (needed to reject)", key=f"note {chosen}")
    approve, reject = st.columns(2)
    decision = None
    if approve.button(
        "Approve", type="primary", width="stretch", disabled=rejected_before
    ):
        decision = "approved"
    reject_words = "Save the right answer" if rejected_before else "Reject"
    nothing_to_save = rejected_before and not corrected
    if reject.button(reject_words, width="stretch", disabled=nothing_to_save):
        decision = "rejected"
    if decision:
        try:
            decide(
                proposal["run_id"],
                proposal["field"],
                decision,
                reviewer,
                note,
                corrected,
            )
        except ValueError as error:
            st.error(str(error))
        else:
            update_golden_record()
            st.rerun()


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title="Master data review", layout="wide")
    st.title("Master data review")
    st.caption(
        "Where EPA and EIA disagree about a Florida generator, simple rules propose an "
        "answer first. An AI agent collects evidence for the rest. A person decides. "
        "Public data only."
    )
    queue, decisions = load_queue(), load_decisions()
    waiting = queue[queue["status"] == WAITING]
    unanswered = rejected_without_answer(queue, decisions)
    # A correction added later is a second line for the same proposal: count it once.
    decided = decisions.drop_duplicates(["run_id", "field"], keep="last")
    with st.sidebar:
        reviewer = st.text_input("Reviewer name")
        st.metric("Waiting for review", len(waiting))
        st.metric("Approved", int((decided["decision"] == "approved").sum()))
        st.metric("Rejected", int((decided["decision"] == "rejected").sum()))
        st.metric("Rejected, needs an answer", len(unanswered))
    review, log, golden = st.tabs(["Review", "Decision log", "Golden record"])
    with review:
        review_tab(pd.concat([unanswered, waiting]), reviewer)
    with log:
        st.dataframe(decisions.iloc[::-1], hide_index=True)
    with golden:
        st.caption(
            "One row per generator. It starts from EIA, and a field in conflict "
            "changes only after a person's decision."
        )
        st.dataframe(update_golden_record(), hide_index=True)


if __name__ == "__main__":
    main()
