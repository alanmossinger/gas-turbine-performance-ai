"""What happened to the EPA and EIA conflicts: python -m gtperf.conflict_figure"""

import pandas as pd
from matplotlib.figure import Figure

from gtperf.decisions import final_answers, load_decisions
from gtperf.plots import (
    BLUE,
    GRAY,
    ORANGE,
    SOFT_TEXT,
    TEAL,
    new_figure,
    save_figure,
)
from gtperf.resolving import load_exceptions
from gtperf.rule_proposals import RULE_RUN

RESULTS = {
    "A": "EIA value kept",
    "B": "EPA value used",
    "C": "Both are right",
    "D": "Cannot decide yet",
    "": "No answer yet",
}
COLORS = {
    "Rule": BLUE,
    "Agent": ORANGE,
    "Person, as a correction": TEAL,
    "Nobody yet": GRAY,
}


def count_results(cases: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Conflicts per final result (rows) and per who gave the answer (columns)."""
    fields = cases.assign(field=cases["issue"].str.split(" + ", regex=False))
    fields = fields.explode("field")[["case_id", "field"]]
    final = final_answers(decisions)
    is_rule = final["run_id"].str.startswith(RULE_RUN)
    source = is_rule.map({True: "Rule", False: "Agent"})
    source = source.where(final["corrected_answer"] == "", "Person, as a correction")
    final = final.assign(source=source)[["case_id", "field", "final_answer", "source"]]
    both = fields.merge(final, on=["case_id", "field"], how="left")
    both = both.fillna({"final_answer": "", "source": "Nobody yet"})
    counts = pd.crosstab(both["final_answer"].map(RESULTS), both["source"])
    order = [name for name in RESULTS.values() if name in counts.index]
    return counts.reindex(index=order, columns=list(COLORS), fill_value=0)


def draw_results(counts: pd.DataFrame) -> Figure:
    """One bar per result, split by who gave the answer."""
    totals = counts.sum(axis=1)
    undecided = totals.get(RESULTS["D"], 0)
    unanswered = totals.get(RESULTS[""], 0)
    settled = totals.sum() - undecided - unanswered
    fig, ax = new_figure(
        f"{settled} of {totals.sum()} conflicts are settled, {undecided} need more "
        f"evidence, and {unanswered} have no answer yet",
        "Florida generators where EPA and EIA disagree on capacity or start year",
    )
    left = pd.Series(0, index=counts.index)
    for who, color in COLORS.items():
        ax.barh(
            counts.index,
            counts[who],
            left=left,
            height=0.45,
            color=color,
            edgecolor="white",  # a thin gap between the parts of a bar
            linewidth=1.5,
            label=who,
        )
        left = left + counts[who]
    for row, total in enumerate(totals):
        ax.text(total + 0.6, row, str(total), va="center", fontweight="bold")
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.tick_params(length=0)
    ax.spines["bottom"].set_visible(False)
    ax.set_xlabel("Number of conflicts")
    ax.set_ylabel("Result")
    ax.legend(title="Who gave the answer", loc="upper right", alignment="left")
    fig.supxlabel(
        "A person approves or corrects every answer before it counts. "
        "Public data: EPA 2023 and EIA-860 2024.",
        x=0.01,
        ha="left",
        fontsize=9,
        color=SOFT_TEXT,
    )
    return fig


if __name__ == "__main__":
    counts = count_results(load_exceptions(), load_decisions())
    print(counts.to_string())
    print(save_figure(draw_results(counts), "stage3b_conflict_results"))
