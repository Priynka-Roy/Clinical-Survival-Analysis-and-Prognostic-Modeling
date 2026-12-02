"""SurvivalCare: aggregate clinical evidence and a bounded simulation lab."""
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from streamlit_stats import simulate

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="SurvivalCare | Evidence & uncertainty", page_icon="🌿", layout="wide")


@st.cache_data
def load(name):
    return pd.read_csv(ROOT / "artifacts" / f"{name}.csv")


def table(frame, name):
    st.dataframe(frame, hide_index=True, width="stretch")
    st.download_button("Download aggregate results (CSV)", frame.to_csv(index=False).encode(),
                       file_name=f"survivalcare-{name}.csv", mime="text/csv", key=f"download_{name}")


def forest(df):
    labels = {"age10": "Age · +10 years", "size10": "Tumor size · +10 mm",
              "gradeGrade II": "Grade II vs I", "gradeGrade III": "Grade III vs I",
              "log_nodes": "Doubling nodes + 1", "hormonHormonal therapy": "Hormonal therapy vs none"}
    df = df.copy()
    df["Factor"] = df.term.map(labels).fillna(df.term)
    fig = go.Figure(go.Scatter(x=df.HR, y=df.Factor, mode="markers",
                              error_x=dict(type="data", array=df.upper-df.HR, arrayminus=df.HR-df.lower),
                              marker=dict(size=10, color="#147d80")))
    fig.add_vline(x=1, line_dash="dash", line_color="#7e8b99")
    fig.update_layout(xaxis_title="Adjusted hazard ratio · log scale · 95% CI", xaxis_type="log", height=400)
    st.plotly_chart(fig, width="stretch")


st.caption("PRIYNKA ROY · CLINICAL RESEARCH METHODS")
st.title("SurvivalCare")
st.markdown("### Understanding survival, censoring and uncertainty")
st.info("Educational analysis of historical research data. This app is not a validated patient prognosis or treatment tool.")
page = st.sidebar.radio("Explore", ["Clinical overview", "Survival explorer", "Prognostic factors", "Model diagnostics", "Statistical reliability lab", "Methods & limitations"])
st.sidebar.caption("Historical GBSG study · 1984–1989 · 686 complete records")
st.sidebar.markdown("[Source & reproducibility](https://github.com/Priynka-Roy/Clinical-Survival-Analysis-and-Prognostic-Modeling)")

if page == "Clinical overview":
    audit = load("data_audit").set_index("metric").value
    for col, label, key in zip(st.columns(3), ["Historical patients", "Recurrence or death", "Censored observations"],
                               ["Patients", "Recurrence or death events", "Censored"]):
        col.metric(label, f"{audit[key]:,.0f}")
    st.write("How can researchers estimate recurrence-free survival when follow-up ends before every outcome is known?")
    left, right = st.columns([2, 1])
    with left:
        st.subheader("Overall recurrence-free survival")
        st.image(str(ROOT / "artifacts/kaplan_meier.png"), width="stretch")
    with right:
        st.subheader("Who is represented?")
        st.write("The upstream dataset retains 686 of 720 participants with complete prognostic data from a historical German study of node-positive breast cancer. This selection can limit representativeness.")
        st.metric("Median observed event/censoring time", f"{audit['Median observed follow-up (days)']:,.0f} days")
        st.caption("This is not median survival. Event = recurrence or death; censoring means no recorded event by last follow-up.")
    table(load("overall_survival"), "overall-survival")
    with st.expander("Data audit and clinical measurements"):
        st.dataframe(load("data_audit"), hide_index=True, width="stretch")
        st.dataframe(load("descriptive"), hide_index=True, width="stretch")

elif page == "Survival explorer":
    labels = {"All patients": "all", "Hormonal therapy": "hormon", "Menopausal status": "meno", "Tumor grade": "grade"}
    comparison = st.selectbox("Predefined comparison", list(labels))
    variable = labels[comparison]
    curves = load("streamlit_survival_curves")
    curves = curves[curves.variable == variable]
    show_ci = st.checkbox("Show log-log 95% confidence intervals", value=True)
    fig = go.Figure()
    palette = ["#147d80", "#8258b1", "#d28026"]
    for color, (label, frame) in zip(palette, curves.groupby("group", sort=False)):
        frame = frame[frame.supported].sort_values("time")
        if show_ci:
            fig.add_trace(go.Scatter(x=frame.time, y=frame.loglog_upper, mode="lines", line=dict(width=0, shape="hv"),
                                    showlegend=False, hoverinfo="skip", legendgroup=label))
            fig.add_trace(go.Scatter(x=frame.time, y=frame.loglog_lower, mode="lines", fill="tonexty",
                                    fillcolor=f"rgba({int(color[1:3],16)},{int(color[3:5],16)},{int(color[5:7],16)},0.12)", line=dict(width=0, shape="hv"),
                                    showlegend=False, hoverinfo="skip", legendgroup=label))
        fig.add_trace(go.Scatter(x=frame.time, y=frame.survival, mode="lines", name=label,
                                line=dict(color=color, shape="hv"), legendgroup=label))
        marks = frame[frame.censored > 0]
        fig.add_trace(go.Scatter(x=marks.time, y=marks.survival, mode="markers", marker=dict(symbol="line-ns-open", color=color, size=6),
                                name=f"{label} · censoring", showlegend=False, legendgroup=label))
    fig.update_layout(xaxis_title="Days since study entry", yaxis_title="Recurrence-free survival", yaxis_range=[0,1.02], height=460)
    st.plotly_chart(fig, width="stretch")
    st.caption("Steps show events; tick marks show censoring. Estimates and confidence limits are exported from the audited R analysis. No extrapolation beyond each group's follow-up.")
    days = sorted(curves.time.unique().astype(int).tolist())
    day = st.select_slider("Evaluate at an observed follow-up day or standard horizon", options=days, value=1095)
    rows = []
    for label, frame in curves.groupby("group", sort=False):
        observed = frame[frame.supported].sort_values("time")
        last = observed[observed.time <= day].iloc[-1]
        future = observed[observed.time >= day]
        supported = day <= observed.time.max()
        rows.append({"Group": label, "Day": day, "At risk": int(future.iloc[0].risk) if len(future) else 0,
                     "Supported": bool(supported), "Survival": last.survival if supported else float("nan"),
                     "95% lower": last.loglog_lower if supported else float("nan"),
                     "95% upper": last.loglog_upper if supported else float("nan")})
    table(pd.DataFrame(rows), "selected-survival")
    if variable != "all":
        st.dataframe(load("group_counts").query("variable == @variable"), hide_index=True, width="stretch")
        test = load("logrank").query("group == @variable").iloc[0]
        st.write(f"Exploratory log-rank test: χ² = {test.chisq:.3f}, df = {test.df:.0f}, p = {test.p_value:.4g}.")
        st.caption("Null: equal group survival functions. This exploratory comparison does not establish treatment effects; no multiplicity correction is applied.")

elif page == "Prognostic factors":
    st.subheader("Prespecified explanatory Cox model")
    st.write("686 patients · 299 events · Efron handling of ties. Age per 10 years, size per 10 mm, grade II/III versus I, log₂(nodes + 1), and hormonal therapy versus none.")
    df = load("cox_hazard_ratios")
    forest(df)
    table(df, "cox-model")
    st.warning("Proportional hazards is flagged globally and for age and grade. Constant hazard ratios have limited interpretation over follow-up.")
    st.write("Hazard ratios describe conditional instantaneous event hazard, not recurrence probabilities or risk ratios. These are associations, not causal treatment effects or individual predictions.")

elif page == "Model diagnostics":
    st.subheader("Does the model's proportional hazards assumption hold?")
    ph = load("ph_tests")
    global_p = ph.loc[ph.term == "GLOBAL", "p"].iloc[0]
    st.warning(f"Global Schoenfeld test p = {global_p:.4g}. Age and grade show evidence of time variation.")
    table(ph, "proportional-hazards")
    st.image(str(ROOT / "artifacts/schoenfeld.png"), width="stretch")
    st.caption("Scaled Schoenfeld residual tests use the Kaplan–Meier time transform. Large p-values do not prove proportional hazards.")
    with st.expander("Grade-stratified sensitivity analysis and influence"):
        st.write("Separate baseline hazards by grade remove grade hazard-ratio estimates. This sensitivity analysis still flags age non-proportionality; it does not repair every model assumption.")
        st.dataframe(load("cox_grade_stratified"), hide_index=True, width="stretch")
        st.dataframe(load("ph_grade_stratified"), hide_index=True, width="stretch")
        st.dataframe(load("influence_summary"), hide_index=True, width="stretch")

elif page == "Statistical reliability lab":
    st.subheader("When does a nominal 95% interval deliver 95% coverage?")
    st.write("Generate independent exponential event and censoring times, then compare direct-normal and log-log Kaplan–Meier confidence intervals.")
    with st.form("simulation"):
        a, b, c = st.columns(3)
        n = a.number_input("Sample size", 25, 500, 100, 25)
        event_rate = b.number_input("Event rate", 0.01, 1.0, 0.1, 0.01)
        censor_rate = c.number_input("Independent censoring rate", 0.005, 1.0, 0.05, 0.025, format="%.3f")
        t0 = a.number_input("Evaluation time (simulation units)", 0.0, 30.0, 5.0, 1.0)
        count = b.number_input("Replicates", 50, 500, 200, 50)
        submitted = st.form_submit_button("Run simulation", type="primary")
    if submitted:
        with st.spinner("Simulating independent follow-up…"):
            st.session_state["simulation_result"] = simulate(int(n), event_rate, censor_rate, t0, int(count))
            st.session_state["simulation_parameters"] = f"n={n}, event rate={event_rate}, censoring rate={censor_rate}, time={t0}, B={count}; NumPy seed 20261101"
    if "simulation_result" in st.session_state:
        st.caption(st.session_state["simulation_parameters"])
        result = st.session_state["simulation_result"]
        fig = px.bar(result, x="method", y="coverage_defined", error_y="mcse_defined", range_y=[0,1.05])
        fig.add_hline(y=.95, line_dash="dash")
        st.plotly_chart(fig, width="stretch")
        st.caption("Error bars show ±1 Monte Carlo standard error, not 95% intervals.")
        table(result, "interactive-simulation")
    st.caption("Interactive runs use NumPy's generator, so their draws differ from R even with the same numeric seed. Simulation time units are separate from clinical days. Results persist until the next run.")
    st.markdown("**Denominators:** coverage_defined uses defined intervals only; success_all counts undefined intervals as failures across every replicate. Unsupported follow-up is reported explicitly. Normal intervals remain untruncated; boundary violations are counted.")
    with st.expander("Original R baseline · 2,000 replicates", expanded=True):
        st.dataframe(load("baseline_simulation"), hide_index=True, width="stretch")
    scenarios = load("simulation_scenarios")
    family = st.selectbox("Explore precomputed R scenarios", scenarios.family.unique().tolist())
    table(scenarios[scenarios.family == family], "simulation-scenarios")

else:
    st.subheader("Methods, provenance and limits")
    st.write("Source: survival::gbsg, survival 3.7-0. The endpoint combines recurrence or death; it is not overall survival or recurrence alone. Independent, non-informative censoring is required for the survival interpretation.")
    st.markdown("**Kaplan–Meier:** multiply (1 − events / at risk) over event times. Greenwood supplies the variance; log-log intervals transform log(−log(S)). Normal limits are untruncated. Log-log is undefined at S=1; this implementation leaves Greenwood intervals undefined at S=0. Neither method extrapolates beyond observed follow-up.")
    st.write("Historical care, upstream complete-case selection, confounding, functional-form assumptions and proportional hazards violations limit interpretation. There is no external validation or patient-level prediction. No uploads, identifiers or raw clinical records are served by this app.")
    st.write("The clinical results and aggregate curves are generated by the original R pipeline; the bounded interactive simulation is implemented in Python. Original coursework coverage figures are historical results, distinct from the newly computed simulation outputs.")
    st.link_button("Dataset documentation", "https://stat.ethz.ch/R-manual/R-devel/library/survival/html/gbsg.html")
    st.link_button("Analysis protocol, source and reproducibility", "https://github.com/Priynka-Roy/Clinical-Survival-Analysis-and-Prognostic-Modeling")

st.divider()
st.caption("SurvivalCare · Built by Priynka Roy · Evidence with uncertainty")
