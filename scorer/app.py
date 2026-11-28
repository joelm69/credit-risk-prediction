"""Imara Credit loan scorer: a public page in front of the private prediction API.

Visitors fill in 6 plain-language fields; the page fills in the rest, calls loans-api
(/predict) with its own Google identity and shows the probability, flag and warnings.
The API itself stays private: only this page's service account may call it.

Run locally (laptop login impersonating a service account that has Invoker on loans-api):
    streamlit run scorer/app.py
"""

import json
import os
from pathlib import Path

import google.auth
import streamlit as st
from google.auth import compute_engine, impersonated_credentials
from google.auth.transport.requests import AuthorizedSession, Request

API_URL = os.getenv("API_URL", "https://loans-api-jtde5gr7vq-uc.a.run.app")
HERE = Path(__file__).parent
RANGES = json.loads((HERE / "training_ranges.json").read_text())
BASE_RATE = 0.0164   # portfolio default rate (1,087 of 66,448 loans)
# The model's score ranks risk well but overstates it (training up-weighted the rare defaulters),
# so a score of 0.29 is not a 29% chance. This table says how often loans with each score band
# actually defaulted, using honest out-of-fold scores (scorer/calibration.json).
CALIBRATION = json.loads((HERE / "calibration.json").read_text())["bins"]


def observed(score: float) -> dict:
    """The calibration bin a score falls in: how many such loans there were and how many defaulted."""
    return CALIBRATION[min(int(score * 10), len(CALIBRATION) - 1)]

# Products the model knows well (≥ 100 training loans), with their real default rates.
PRODUCTS = {
    "Type_1": "Type 1: core product (0.9% default)",
    "Type_9": "Type 9 (2.8%)",
    "Type_5": "Type 5 (8.5%)",
    "Type_7": "Type 7 (8.7%)",
    "Type_6": "Type 6 (11.9%)",
    "Type_4": "Type 4 (12.1%)",
    "Type_2": "Type 2: highest risk (40.8%)",
    "Type_10": "Other / rare product (scored as 'Other')",
}

# ?compact=1 is the version embedded in the portfolio page: no header or footer (the page
# around it already says that) and the form and result side by side to halve the height.
COMPACT = st.query_params.get("compact") == "1"

st.set_page_config(page_title="Imara Credit · Loan scorer", page_icon=str(HERE / "imara_mark.png"),
                   layout="wide" if COMPACT else "centered")
if COMPACT:
    st.html("<style>"
            ".block-container{padding-top:0.75rem;padding-bottom:0}"
            # tighter gaps between fields and between a label and its box
            "[data-testid='stForm'] [data-testid='stVerticalBlock']{gap:0.55rem}"
            "[data-testid='stForm'] [data-testid='stWidgetLabel']{margin-bottom:0.1rem;min-height:1.25rem}"
            "[data-testid='stMain'] [data-testid='stVerticalBlock']{gap:0.6rem}"
            "</style>")

# Phones: Streamlit stacks every pair of columns, which makes the scorer very tall. Keep the
# field pairs and the three results side by side, with smaller type so they fit.
st.html("<style>"
        "@media (max-width: 640px) {"
        ".block-container{padding-left:0.75rem;padding-right:0.75rem}"
        "[data-testid='stForm']{padding:0.75rem}"
        "[data-testid='stForm'] [data-testid='stHorizontalBlock'],"
        ".st-key-results [data-testid='stHorizontalBlock']{flex-wrap:nowrap;gap:0.6rem}"
        "[data-testid='stForm'] [data-testid='stColumn'],"
        ".st-key-results [data-testid='stColumn']{min-width:0;flex:1 1 0;width:auto}"
        "[data-testid='stForm'] [data-testid='stWidgetLabel'] p{font-size:0.8rem}"
        ".st-key-results [data-testid='stMetricLabel'] p,.st-key-results .band-label{font-size:0.72rem}"
        ".st-key-results [data-testid='stMetricValue'] div,.st-key-results .band{font-size:1.25rem !important}"
        ".placeholder{padding:1.25rem 0.5rem !important}"
        "}"
        "</style>")


@st.cache_resource
def api_session() -> AuthorizedSession:
    """Session that adds a fresh identity token to every request (refreshed automatically)."""
    creds, _ = google.auth.default()
    if isinstance(creds, impersonated_credentials.Credentials):          # laptop
        token = impersonated_credentials.IDTokenCredentials(creds, target_audience=API_URL,
                                                            include_email=True)
    else:                                                                 # Cloud Run
        token = compute_engine.IDTokenCredentials(Request(), target_audience=API_URL,
                                                  use_metadata_identity_endpoint=True)
    return AuthorizedSession(token)


# --- Header ------------------------------------------------------------------------------
if not COMPACT:
    st.image(str(HERE / "imara_logo.png"), width=220)
    st.title("Loan default risk scorer")
    st.caption("Fill in a loan and the model estimates how likely the borrower is to default. "
               "Imara Credit is a fictional lender; the model is trained on 66,448 real "
               "anonymised loans from the DSEAfrica credit-risk dataset.")

# Compact: form left, result right. Full page: result below the form.
if COMPACT:
    form_area, result_area = st.columns(2, gap="large")
else:
    form_area, result_area = st.container(), st.container()

# --- Form --------------------------------------------------------------------------------
with form_area, st.form("loan"):
    product = st.selectbox("Loan product", list(PRODUCTS), format_func=PRODUCTS.get)
    customer = st.radio("Customer", ["Repeat Loan", "New Loan"], horizontal=True,
                        format_func=lambda v: "Returning customer" if v == "Repeat Loan" else "First loan with Imara")
    c1, c2 = st.columns(2)
    amount = c1.number_input("Loan amount (KES)", min_value=10, max_value=15_000_000, value=10_000, step=1_000)
    duration = c2.number_input("Loan length (days)", min_value=1, max_value=1_100, value=7, step=1)

    c3, c4 = st.columns(2)
    prev_loans = c3.number_input("Previous loans with Imara", min_value=0, max_value=300, value=5,
                                 help="Ignored for a first loan.")
    days_since = c4.number_input("Days since last loan", min_value=0, max_value=2_000, value=14,
                                 help="Ignored for a first loan.")
    with st.expander("Advanced: repayment history"):
        prev_defaults = st.number_input("Of those previous loans, how many defaulted?", min_value=0,
                                        max_value=300, value=0)
    submitted = st.form_submit_button("Score this loan", type="primary", use_container_width=True)

if not submitted and COMPACT:
    with result_area:
        st.markdown("<div class='placeholder' style='padding:5rem 1rem;text-align:center;color:#6B6F80'>"
                    "Fill in a loan and press <b>Score this loan</b>.<br>The result appears here.</div>",
                    unsafe_allow_html=True)

if submitted:
    with result_area:
        loan = {"loan_type": product, "new_versus_repeat": customer,
                "total_amount": float(amount), "duration": int(duration)}
        if customer == "Repeat Loan" and prev_loans > 0:
            defaults = min(prev_defaults, prev_loans)
            loan.update(prev_loan_count=int(prev_loans), prev_loans_settled=int(prev_loans - defaults),
                        prev_defaults=int(defaults), prev_default_rate=defaults / prev_loans,
                        prev_avg_amount=float(amount), days_since_prev_loan=int(days_since))
        # A first loan sends no history: the API treats missing history like the model's training data did.

        with st.spinner("Scoring… (the model may take a few seconds to wake up)"):
            try:
                resp = api_session().post(f"{API_URL}/predict", json=loan, timeout=60)
                resp.raise_for_status()
                result = resp.json()
            except Exception as err:   # never show a stack trace to visitors
                st.error("The model couldn't be reached just now. Please try again in a minute.")
                print("scoring failed:", repr(err))
                st.stop()

        p = result["probability"]
        band = "High" if p >= result["threshold"] else ("Medium" if p >= 0.5 else "Low")
        colour = {"High": "#D2642B", "Medium": "#EE9A5C", "Low": "#2F3A8F"}[band]
        seen = observed(p)
        rate = seen["default_rate"]

        if not COMPACT:
            st.divider()
        with st.container(key="results"):
            m1, m2, m3 = st.columns(3)
        m1.metric("Risk score", f"{p:.2f}", help="0 to 1. Ranks loans by risk; it is not itself a probability.")
        m2.metric("Past default rate" if COMPACT else "Similar loans that defaulted", f"{rate:.2%}",
                  help=f"Of {seen['loans']:,} past loans scored {seen['score_from']:.1f}–{seen['score_to']:.1f}, "
                       f"{seen['defaults']:,} defaulted (honest out-of-fold scores).")
        m3.markdown(f"<div style='padding-top:.4rem'><span class='band-label'>Risk band</span><br>"
                    f"<span class='band' style='font-size:1.8rem;font-weight:600;color:{colour}'>{band}</span></div>",
                    unsafe_allow_html=True)

        ratio = rate / BASE_RATE
        st.markdown(f"Past loans with a score like this defaulted **{rate:.2%}** of the time: "
                    f"**{ratio:.1f}×** the portfolio average of 1.64%." if ratio >= 1 else
                    f"Past loans with a score like this defaulted **{rate:.2%}** of the time: "
                    f"**{1 / ratio:.1f}× safer** than the portfolio average of 1.64%.")

        if result["flag"]:
            st.warning(f"**Flagged for review**: score is at or above the {result['threshold']} threshold. "
                       "Across all flagged loans, about 1 in 6 defaults.")
        else:
            st.success(f"**Not flagged**: score is below the {result['threshold']} review threshold.")

        for w in result["warnings"]:
            st.info(f"⚠ The model is guessing here: {w}")

        r = RANGES[result["loan_type_used"]]
        st.caption(f"In training, {result['loan_type_used'].replace('_', ' ')} loans ran "
                   f"{r['duration_min']}–{r['duration_max']} days and KES {r['amount_min']:,.0f}–"
                   f"{r['amount_max']:,.0f} ({r['n_loans']:,} loans). Inputs outside these ranges are extrapolation.")

# --- Footer ------------------------------------------------------------------------------
if not COMPACT:
    st.divider()
    st.caption("XGBoost · review threshold 0.8 · on new loans it catches about 40% of defaulters while "
               "flagging 4% of loans. The model leans heavily on the loan product (≈76% of its decisions), "
               "so it is weaker at spotting risky borrowers inside low-risk products. "
               "A portfolio demo, not a lending decision. "
               "[Dashboards](https://public.tableau.com/app/profile/joel.mutiso/viz/Credit_Loan_17955314040200/Model_Dashboard)")
