"""PV Signal Triage: Streamlit app.

    streamlit run app.py

Keys: locally from .env; on Streamlit Community Cloud from its secrets manager (OPENFDA_API_KEY,
ANTHROPIC_API_KEY). Neither is ever displayed. Without an Anthropic key the app still runs the
statistics and retrieval, and reports the label status as "not checked".
"""
from __future__ import annotations

import os
from datetime import date

import pandas as pd
import requests
import streamlit as st

# Streamlit Cloud secrets -> environment, before any client reads them. Never echoed.
try:
    for _k in ("OPENFDA_API_KEY", "ANTHROPIC_API_KEY", "PV_LLM_MODEL"):
        if _k in st.secrets and not os.getenv(_k):
            os.environ[_k] = str(st.secrets[_k])
except Exception:  # no secrets file locally: .env is used instead
    pass

from src.faers import DRUG_FIELD, EVENT_FIELD, FAERSClient  # noqa: E402
from src.labels import SECTION_TITLES, LabelClient  # noqa: E402
from src.llm import LLMClient  # noqa: E402
from src.retrieval import HybridRetriever  # noqa: E402
from src.triage import CAVEATS, INSUFFICIENT, KNOWN, NO_SIGNAL, POTENTIAL, Triage  # noqa: E402

MAX_LABEL_CHECKS_PER_SESSION = 15  # caps LLM spend on a public demo
METHOD_NAMES = {"evans": "Evans: PRR ≥ 2, χ² ≥ 4, a ≥ 3 (default)", "ror": "ROR: lower 95% CI > 1, a ≥ 3",
                "ic": "IC025 > 0 (Bayesian shrinkage)"}
VERDICT_STYLE = {KNOWN: ("info", "Already on the label"), POTENTIAL: ("warning", "Not on the label, and the "
                 "statistics flag it"), NO_SIGNAL: ("success", "Not on the label, and the statistics don't flag it"),
                 INSUFFICIENT: ("info", "Too few reports to judge")}
EXAMPLES = [("CANAGLIFLOZIN", "Diabetic ketoacidosis", "2014-06-01"), ("METFORMIN HYDROCHLORIDE", "Lactic acidosis", ""),
            ("ATORVASTATIN CALCIUM", "Amyotrophic lateral sclerosis", ""), ("METFORMIN HYDROCHLORIDE", "Headache", "")]

st.set_page_config(page_title="PV Signal Triage", layout="wide")


@st.cache_resource
def clients():
    llm = LLMClient() if os.getenv("ANTHROPIC_API_KEY", "").startswith("sk-ant") else None
    faers, labels = FAERSClient(), LabelClient()
    return faers, labels, llm, HybridRetriever(llm=llm)


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def drug_names() -> list[str]:
    faers = clients()[0]
    try:
        return sorted(t for t, _ in faers.top_terms("_exists_:" + DRUG_FIELD.removesuffix(".exact"), field=DRUG_FIELD, limit=1000))
    except Exception:
        return []


@st.cache_data(ttl=7 * 24 * 3600, show_spinner=False)
def event_names(drug: str) -> list[str]:
    faers = clients()[0]
    try:
        return [t for t, _ in faers.top_terms(f'{DRUG_FIELD}:"{drug}"', field=EVENT_FIELD, limit=1000)]
    except Exception:
        return []


def fmt(x, d=2):
    return "–" if x is None else f"{x:,.{d}f}"


def ci(est):
    return "undefined" if est.value is None else f"{est.value:,.2f} ({est.ci_low:,.2f}–{est.ci_high:,.2f})"


faers, labels, llm, retriever = clients()

st.title("PV Signal Triage")
st.caption("Is a drug–event pair reported unusually often in FAERS, and is it already on the FDA label?")
st.warning("**Research/portfolio tool.** FAERS reports reflect associations, not causation. Not medical advice and "
           "not a validated pharmacovigilance system.", icon="⚠️")

with st.sidebar:
    st.header("Examples")
    for d, e, a in EXAMPLES:
        if st.button(f"{d.title()} · {e}" + (f" (before {a})" if a else ""), width="stretch"):
            st.session_state.update(drug=d, event=e.upper(), use_as_of=bool(a))  # suggestions are upper case
            if a:
                st.session_state["as_of"] = date.fromisoformat(a)
    st.header("Settings")
    method = st.radio("Signal rule", list(METHOD_NAMES), format_func=METHOD_NAMES.get, index=0)
    use_as_of = st.checkbox("Only use reports received before a date", key="use_as_of",
                            help="Reproduces what the data showed at that time (the backtest's point-in-time rule).")
    st.session_state.setdefault("as_of", date(2015, 1, 1))
    as_of = st.date_input("As-of date", key="as_of", min_value=date(2004, 1, 1),
                          max_value=date.today(), disabled=not use_as_of)
    checks_left = MAX_LABEL_CHECKS_PER_SESSION - st.session_state.get("label_checks", 0)
    if llm is None:
        st.info("No Anthropic key configured: the label check is off, so label status shows as not checked.")
    else:
        checks_caption = st.empty()  # filled at the end of the script, after this run's check is counted

names = drug_names()
c1, c2 = st.columns(2)
with c1:
    drug = st.selectbox("Drug (FDA generic name)", names or [st.session_state.get("drug", "")], key="drug",
                        index=None, placeholder="e.g. CANAGLIFLOZIN", accept_new_options=True,
                        help="openFDA harmonized generic name, upper case. The list holds the 1,000 most-reported names; "
                             "you can type any other.")
with c2:
    events = event_names(drug.strip().upper()) if drug else []
    event = st.selectbox("Adverse event (MedDRA preferred term)", events or [st.session_state.get("event", "")],
                         key="event", index=None, placeholder="e.g. Diabetic ketoacidosis", accept_new_options=True,
                         help="Suggestions are this drug's most-reported terms. You can type any MedDRA PT.")

run = st.button("Run triage", type="primary", disabled=not (drug and event))
if run:
    st.session_state["last"] = (drug.strip().upper(), event.strip(), as_of.isoformat() if use_as_of else None, method)

if "last" in st.session_state:
    d, e, a, m = st.session_state["last"]
    do_label = llm is not None and checks_left > 0
    if llm is not None and checks_left <= 0:
        st.info("Label-check limit for this session reached; showing statistics only.")
    try:
        with st.spinner("Querying FAERS, fetching the label and checking it…"):
            res = Triage(faers=faers, labels=labels, llm=llm if do_label else None, retriever=retriever,
                         method=m).run(d, e, a)
        if run and res.judge is not None:
            st.session_state["label_checks"] = st.session_state.get("label_checks", 0) + 1
    except requests.RequestException:
        st.error("Couldn't reach openFDA (network error or rate limit). Please try again in a minute.")
        st.stop()
    except Exception as exc:  # message only; keys never appear in error text (see src/faers.py)
        st.error(f"Something went wrong: {type(exc).__name__}. Please check the drug and event names and retry.")
        st.stop()

    kind, plain = VERDICT_STYLE.get(res.verdict, ("warning", "Label status could not be checked"))
    getattr(st, kind)(f"### {res.verdict}\n{plain}. Signal rule: {METHOD_NAMES[m].split(' (')[0]}.")

    window = f"reports received before {res.as_of}" if res.as_of else "all reports to date"
    if res.stats is None or res.counts.drug_total == 0:
        st.write(f"No FAERS reports found for **{res.drug}** ({window}). Use the FDA generic name in full, "
                 "e.g. ATORVASTATIN CALCIUM rather than Lipitor or atorvastatin.")
    else:
        s, c = res.stats, res.counts
        left, right = st.columns([1, 1.3])
        with left:
            st.subheader("FAERS 2×2 table")
            a_, b_, c_, d_ = c.cells()
            st.dataframe(pd.DataFrame({"Event": [a_, c_, a_ + c_], "Not event": [b_, d_, b_ + d_],
                                       "Total": [a_ + b_, c_ + d_, c.n]},
                                      index=["Drug", "Not drug", "Total"]).map(lambda v: f"{v:,}"),
                         width="stretch")
            st.caption(f"{window.capitalize()}. Background: reports with an openFDA-harmonized drug name. "
                       f"Expected cases by chance: {s.ic.expected:,.1f}.")
        with right:
            st.subheader("Disproportionality")
            st.dataframe(pd.DataFrame([
                {"Measure": "PRR (95% CI)", "Value": ci(s.prr), "Signal": "Evans: " + ("yes" if s.evans_signal else "no")},
                {"Measure": "ROR (95% CI)", "Value": ci(s.ror), "Signal": "yes" if s.ror_signal else "no"},
                {"Measure": "χ² (Yates)", "Value": fmt(s.chi2_yates), "Signal": ""},
                {"Measure": "IC (IC025–IC975)", "Value": f"{s.ic.ic:.2f} ({s.ic.ic025:.2f}–{s.ic.ic975:.2f})",
                 "Signal": "yes" if s.ic_signal else "no"},
            ]).set_index("Measure"), width="stretch")

    st.subheader("Label evidence")
    lab = res.label
    if lab is None:
        st.write("No FDA label was found for this generic name.")
    else:
        st.markdown(f"**{lab.brand_name or lab.drug}** · {lab.application_number} · {lab.manufacturer} · "
                    f"effective {lab.effective_date} · [open on DailyMed]"
                    f"(https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={lab.set_id})")
        j = res.judge
        if j is None:
            st.write("Label check not run" + (" (no Anthropic key)." if llm is None else "."))
        else:
            st.write(f"Judge verdict: **{j.verdict.replace('_', ' ')}**. {j.rationale}")
            if j.quotes:
                if not j.is_labeled:
                    st.caption("The passages below were cited, but they do not count as labeling "
                               "(e.g. a contraindication or a pre-existing condition).")
                for q in j.quotes:
                    st.markdown(f"> {q.text}\n>\n> — *{SECTION_TITLES.get(q.section, q.section)}*, label effective "
                                f"{q.effective_time[:4]}-{q.effective_time[4:6]}-{q.effective_time[6:8]}")
                st.caption("Every quote was checked word for word against the label text before display.")
        if res.retrieval and res.retrieval.hits:
            with st.expander(f"Retrieved label passages ({len(res.retrieval.hits)})"):
                st.caption("Queries: " + ", ".join(res.retrieval.queries))
                for i, h in enumerate(res.retrieval.hits, 1):
                    st.markdown(f"**{i}. {h.chunk.section_title}** (score {h.score:.3f})  \n{h.chunk.text}")
    for n in res.notes:
        st.caption(f"Note: {n}")

    with st.expander("Plain-text summary"):
        st.code(res.summary, language=None)

st.divider()
st.markdown("**Caveats**\n" + "\n".join(f"- {c}" for c in CAVEATS))
st.caption("Source code, evaluation and limitations: [GitHub repository](https://github.com/anshcpatel11/pv-signal-triage) · "
           "[results](https://github.com/anshcpatel11/pv-signal-triage/blob/main/results/RESULTS.md) · [design](https://github.com/anshcpatel11/pv-signal-triage/blob/main/docs/DESIGN.md)")
if llm is not None:
    left_now = MAX_LABEL_CHECKS_PER_SESSION - st.session_state.get("label_checks", 0)
    checks_caption.caption(f"Label checks left this session: {max(left_now, 0)}")
