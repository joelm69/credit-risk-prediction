# Credit Risk Prediction Platform

Which loans will default? An end-to-end platform for **Imara Credit**, a fictional lender built on 66,448 real anonymised loans from a Kenyan digital lender (DSEAfrica credit-risk brief).

<img src="branding/imara_logo.png" alt="Imara Credit" width="260">

| Try it | Link |
|---|---|
| Case study with both dashboards and the scorer | [joeldataportfolio.streamlit.app/credit_risk](https://joeldataportfolio.streamlit.app/credit_risk) |
| Loan scorer (live model) | [loans-scorer on Cloud Run](https://loans-scorer-36200435694.us-central1.run.app) |
| Dashboard 1: portfolio risk | [Tableau Public](https://public.tableau.com/views/Credit_Loan_17955314040200/Portfolio_Risk) |
| Dashboard 2: model performance | [Tableau Public](https://public.tableau.com/views/Credit_Loan_17955314040200/Model_Dashboard) |

> The scorer and the model API scale to zero, so the first score after a quiet spell takes 15–20 seconds while they wake up.

## Architecture

```
Cloud Scheduler (hourly)
 :00  producer (Cloud Run job) ──▶ Confluent Kafka ──▶ :10 consumer (Cloud Run job) ──▶ BigQuery raw
 :20  pipeline (Cloud Run job running the Airflow DAG)
        check_new_rows ──▶ dbt build + tests (Cosmos) ──┬──▶ score_new_loans ──▶ private API (FastAPI, Cloud Run)
                                                        └──▶ refresh_sheet ──▶ Google Sheets ──▶ Tableau Public
 Public loan scorer (Streamlit, Cloud Run) ──identity token──▶ private API
```

| Stage | Tools | Folder |
|---|---|---|
| Ingest | Python, Confluent Kafka, Cloud Run jobs, Secret Manager | `src/producer`, `src/consumer` |
| Transform | dbt (BigQuery): staging → intermediate → marts, 33 tests | `credit_risk/` |
| Analyse | SQL brief exercises with results, pandas EDA | `sql/`, `notebooks/eda.ipynb` |
| Model | scikit-learn pipelines, XGBoost, stratified CV, out-of-fold scores | `notebooks/modelling.ipynb`, `models/` |
| Serve | FastAPI + Pydantic in Docker, private Cloud Run (IAM) | `app/` |
| Orchestrate | Airflow 3 (Astro Runtime) + Cosmos; runs locally with `astro dev` or as a Cloud Run job | `orchestration/` |
| Demo | Streamlit scorer showing calibrated risk | `scorer/` |

## Findings

1. **A low overall default rate (1.64%) hides very risky segments.** Type 2 loans default at 40.8%, 46× the core Type 1 product (0.89%). Default rates climb from 1.1% for one-week loans to 59% beyond 92 days.
2. **Reviewing 4% of loans catches 40% of defaulters.** XGBoost at a 0.8 threshold flags 2,680 loans and catches 437 of 1,087 defaulters (precision 16.3%, 10× random). PR-AUC 0.207 against 0.016 for guessing.
3. **The score ranks risk well.** Default rate by band: Low 0.62%, Medium 3.15%, High 16.31% (26×).
4. **The model judges the product more than the borrower.** Loan type drives about 76% of its decisions. Half of all defaulters are Type 1 loans and the model catches only 2.5% of them.
5. **The loan mix drifts.** Trained on 2021–2023, the model flags 35% of 2024 loans instead of 4% because 2024 has no Type 1 loans. The flag rate is the early-warning signal to monitor.

## Decisions worth knowing

- **Accuracy is the wrong metric:** always predicting "repaid" scores 98.4%. Models are compared on PR-AUC, recall and precision.
- **Honest numbers:** the dashboards use out-of-fold scores (each loan scored by a model that never saw it): 40% recall, not the in-sample 49%.
- **Scores are not probabilities:** class weighting inflates them, so the scorer shows the observed default rate for each score band (`scorer/calibration.json`).
- **Unfinished loans:** 121 loans due after the data ends are excluded (`is_outcome_known`).
- **Extrapolation warnings:** the API flags inputs outside the training ranges for each product.
- **Least privilege:** one service account per job, each limited to its own secrets, bucket, dataset or service. The model API accepts only identity tokens.
- **Hosting:** short jobs on Cloud Run (scale to zero). Managed Airflow was replaced by running the same DAG as a scheduled Cloud Run job, so there is no always-on scheduler to pay for.

## Project status

| Part | Status |
|---|---|
| Model API, loan scorer, Tableau dashboards | **Live** (Cloud Run scales to zero, so they cost almost nothing at rest) |
| Ingestion (producer, Kafka, consumer) | **Completed and shut down.** All 68,654 records were streamed in hourly 5,000-row batches in November 2026, then the Confluent cluster was deleted. The code is kept in `src/`. |
| Orchestration | DAG tested locally with `astro dev` and proven once as a Cloud Run job (9 models, 33 tests, scoring and Sheet refresh in 4 minutes). Its hourly trigger is paused because no new data arrives. |

## Repository layout

```
src/producer, src/consumer   Kafka producer and consumer (Cloud Run jobs)
credit_risk/                 dbt project: staging, intermediate, marts and tests
sql/                         SQL brief exercises with their results
notebooks/                   loading, EDA and modelling
models/                      trained pipeline, config and training ranges
app/                         FastAPI prediction service
orchestration/               Airflow DAG, Astro project, Cloud Run job build script
scorer/                      Streamlit loan scorer
branding/                    Imara Credit logo and brand guide
ROADMAP.md                   project log: decisions, results and reconciliations
```

## Run it

```bash
# dbt (from credit_risk/, Python 3.12 venv)
dbt build

# Prediction API locally (from the project root)
uvicorn app.main:app --reload            # http://127.0.0.1:8000/docs

# Airflow locally (Docker running)
cd orchestration && astro dev start

# Pipeline image for the Cloud Run job
cd orchestration && ./build_cloud_job.sh v2
```

Google Cloud access uses Application Default Credentials; no keys are stored in this repo.

## Limitations

- Patterns are correlations: borrowers chose their own products.
- 2024 has no core Type 1 loans, so performance on the current mix is uncertain.
- Economic indicators are yearly and end in 2023.
- Imara Credit is a fictional brand on real anonymised data.
