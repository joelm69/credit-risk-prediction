"""Imara Credit default-risk API.

Loads the trained pipeline (preprocessing + XGBoost) once at startup and scores loans.
Run locally from the project root:
    .venv/bin/uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs
"""

import json
import os
from pathlib import Path
from typing import Literal, Optional

import joblib
import numpy as np
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field

# --- Load the model and its settings once, when the app starts ------------------------
# MODEL_DIR can be overridden (e.g. inside Docker); default is the project's models/ folder.
MODEL_DIR = Path(os.getenv("MODEL_DIR", Path(__file__).resolve().parent.parent / "models"))
model = joblib.load(MODEL_DIR / "best_model.pkl")
config = json.loads((MODEL_DIR / "model_config.json").read_text())

THRESHOLD = config["threshold"]
FEATURES = config["features"]
NUMERIC = config["numeric"]
LOAN_TYPES_KEPT = set(config["loan_types_kept"])
# Min/max duration and amount seen in training, per loan type (from notebook step 7)
RANGES = json.loads((MODEL_DIR / "training_ranges.json").read_text())

app = FastAPI(
    title="Imara Credit default-risk API",
    description="Scores a loan's probability of default and flags it for review.",
    version="1.0.0",
)


# --- What a request must look like (Pydantic validates it before our code runs) --------
class Loan(BaseModel):
    loan_type: str = Field(examples=["Type_7"])
    new_versus_repeat: Literal["New Loan", "Repeat Loan"]
    total_amount: float = Field(gt=0, examples=[20000])
    duration: int = Field(gt=0, description="Days from disbursement to due date", examples=[30])
    lender_count: int = Field(default=1, ge=1)
    portion_funded_by_lenders: float = Field(default=1.0, ge=0)
    lending_rate: float = Field(default=13.59, description="Kenya lending rate (latest year in the data: 2023)")
    # Customer history: loans disbursed before this one. Leave the last three empty for a first loan.
    prev_loan_count: int = Field(default=0, ge=0)
    prev_loans_settled: int = Field(default=0, ge=0)
    prev_defaults: int = Field(default=0, ge=0)
    prev_default_rate: Optional[float] = Field(default=None, ge=0, le=1)
    prev_avg_amount: Optional[float] = Field(default=None, gt=0)
    days_since_prev_loan: Optional[int] = Field(default=None, ge=0)


class Prediction(BaseModel):
    probability: float
    flag: bool
    threshold: float
    loan_type_used: str
    warnings: list[str] = Field(
        default_factory=list,
        description="Inputs outside what the model saw in training: the probability is a guess.")


def check_ranges(loan: Loan, loan_type_used: str) -> list[str]:
    """List the inputs that fall outside the training data, so the caller knows to be careful."""
    warnings = []
    if loan_type_used == "Other" and loan.loan_type not in RANGES:
        warnings.append(f"loan_type '{loan.loan_type}' had fewer than 100 training loans (or none); scored as 'Other'.")
    r = RANGES[loan_type_used]
    if not r["duration_min"] <= loan.duration <= r["duration_max"]:
        warnings.append(f"duration {loan.duration} days is outside the training range for "
                        f"{loan_type_used} ({r['duration_min']}-{r['duration_max']} days).")
    if not r["amount_min"] <= loan.total_amount <= r["amount_max"]:
        warnings.append(f"total_amount {loan.total_amount:,.0f} is outside the training range for "
                        f"{loan_type_used} ({r['amount_min']:,.0f}-{r['amount_max']:,.0f}).")
    return warnings


def to_frame(loans: list[Loan]) -> pd.DataFrame:
    """Turn requests into the exact table the pipeline was trained on."""
    df = pd.DataFrame([loan.model_dump() for loan in loans])
    # Same rule as training: loan types with < 100 training loans (or never seen) become 'Other'
    df["loan_type_grouped"] = df["loan_type"].where(df["loan_type"].isin(LOAN_TYPES_KEPT), "Other")
    # None -> NaN and force numbers to float, so the imputer and log step work
    df[NUMERIC] = df[NUMERIC].astype(float)
    return df[FEATURES]


def score(loans: list[Loan]) -> list[Prediction]:
    X = to_frame(loans)
    proba = model.predict_proba(X)[:, 1]
    return [
        Prediction(probability=round(float(p), 4), flag=bool(p >= THRESHOLD),
                   threshold=THRESHOLD, loan_type_used=t, warnings=check_ranges(loan, t))
        for loan, p, t in zip(loans, proba, X["loan_type_grouped"])
    ]


# --- Endpoints -------------------------------------------------------------------------
@app.get("/health")
def health():
    """Quick check that the app is up and which model it serves."""
    return {"status": "ok", "model": config["model"], "threshold": THRESHOLD,
            "trained_on_rows": config["trained_on_rows"]}


@app.post("/predict", response_model=Prediction)
def predict(loan: Loan):
    """Score one loan."""
    return score([loan])[0]


@app.post("/predict/batch", response_model=list[Prediction])
def predict_batch(loans: list[Loan]):
    """Score many loans in one request (used for the dashboard 2 scoring step)."""
    return score(loans)
