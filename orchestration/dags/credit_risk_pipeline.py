"""
## Imara Credit pipeline

Runs hourly at :20, after Cloud Scheduler's producer (:00) and consumer (:10) have loaded a batch.

1. **check_new_rows**: has raw.loans_raw changed since fct_loans was last built? If not, skip the rest.
2. **dbt_build**: every dbt model, each followed by its tests (Cosmos). A failed test stops the run,
   so bad data is never scored or published (Airflow's default rule: run only if upstream succeeded).
3. **score_new_loans**: loans in fct_loans not yet in ml.live_scores → private prediction API
   (/predict/batch, identity token) → appended to ml.live_scores.
4. **refresh_sheet**: rewrites the dashboard 1 Google Sheet from mart_portfolio_dashboard.

3 and 4 both need only dbt, so they run side by side: if the API is down, the portfolio Sheet
still refreshes, and the other way round.

Trigger with `{"force_run": true}` to run everything even when nothing is new (for testing).
"""

from datetime import timedelta

from airflow.sdk import dag, task
from cosmos import DbtTaskGroup, ExecutionConfig, ProfileConfig, ProjectConfig
from pendulum import datetime

PROJECT = "credit-risk-515014"
DBT_DIR = "/usr/local/airflow/include/credit_risk"
API_URL = "https://loans-api-jtde5gr7vq-uc.a.run.app"
LIVE_SCORES = f"{PROJECT}.ml.live_scores"
SHEET_KEY = "1rrdXK2ad0nvVe7oqchyRC4eEPD_jTYb2mwvJXVkCJQk"   # dashboard 1 Sheet (not a secret)
SHEET_TAB_ID = 1385464028
BATCH_SIZE = 500     # loans per API request
SAVE_EVERY = 10_000  # loans per BigQuery save (a multiple of BATCH_SIZE)

# The fields the API's Loan model accepts (app/main.py)
API_FIELDS = [
    "loan_type", "new_versus_repeat", "total_amount", "duration", "lender_count",
    "portion_funded_by_lenders", "lending_rate", "prev_loan_count", "prev_loans_settled",
    "prev_defaults", "prev_default_rate", "prev_avg_amount", "days_since_prev_loan",
]

profile_config = ProfileConfig(
    profile_name="credit_risk",
    target_name="dev",
    profiles_yml_filepath="/usr/local/airflow/include/profiles.yml",
)
execution_config = ExecutionConfig(dbt_executable_path="/usr/local/airflow/dbt_venv/bin/dbt")


def api_session():
    """A requests session that carries an identity token for the private Cloud Run API.

    Locally the Google login is the laptop's, impersonating loans-dbt, so the token is minted
    through impersonation. On a machine with a service-account identity it comes from Google directly.
    """
    import google.auth
    import requests
    from google.auth import impersonated_credentials
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2 import id_token

    creds, _ = google.auth.default()
    if isinstance(creds, impersonated_credentials.Credentials):
        token_creds = impersonated_credentials.IDTokenCredentials(
            creds, target_audience=API_URL, include_email=True)
        return AuthorizedSession(token_creds)
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {id_token.fetch_id_token(Request(), API_URL)}"
    return session


@dag(
    schedule="20 * * * *",
    start_date=datetime(2026, 11, 26, tz="Africa/Nairobi"),
    catchup=False,               # don't backfill every missed hour
    max_active_runs=1,           # never two builds at once
    params={"force_run": False},
    default_args={"owner": "imara", "retries": 1, "retry_delay": timedelta(minutes=2)},
    doc_md=__doc__,
    tags=["credit-risk"],
)
def credit_risk_pipeline():

    @task.short_circuit
    def check_new_rows(**context) -> bool:
        """True (carry on) if raw has rows loaded after fct_loans was last built."""
        from google.cloud import bigquery

        if context["params"]["force_run"]:
            print("force_run is on: running regardless.")
            return True

        client = bigquery.Client(project=PROJECT)
        latest_load = list(client.query(
            f"SELECT MAX(loaded_at) AS t FROM `{PROJECT}.raw.loans_raw`").result())[0].t
        last_build = client.get_table(f"{PROJECT}.analytics.fct_loans").modified
        print(f"latest raw load: {latest_load}   fct_loans last built: {last_build}")
        return latest_load > last_build

    dbt_build = DbtTaskGroup(
        group_id="dbt_build",
        project_config=ProjectConfig(DBT_DIR),
        profile_config=profile_config,
        execution_config=execution_config,
    )

    @task(retries=2, retry_delay=timedelta(minutes=1))   # extra retry: the API may be cold-starting
    def score_new_loans() -> int:
        """Score every loan in fct_loans that isn't in ml.live_scores yet. Returns how many."""
        import pandas as pd
        from google.cloud import bigquery

        client = bigquery.Client(project=PROJECT)
        client.query(f"""
            CREATE TABLE IF NOT EXISTS `{LIVE_SCORES}` (
              tbl_loan_id INT64 NOT NULL, probability FLOAT64, flagged BOOL, threshold FLOAT64,
              loan_type_used STRING, warnings STRING, model_version STRING, scored_at TIMESTAMP)
        """).result()

        new = client.query(f"""
            SELECT f.tbl_loan_id, {", ".join("f." + c for c in API_FIELDS)}
            FROM `{PROJECT}.analytics.fct_loans` AS f
            LEFT JOIN `{LIVE_SCORES}` AS s USING (tbl_loan_id)
            WHERE s.tbl_loan_id IS NULL
            ORDER BY f.tbl_loan_id
        """).to_dataframe()
        print(f"{len(new)} loans to score")
        if new.empty:
            return 0

        session = api_session()
        health = session.get(f"{API_URL}/health", timeout=120)   # also wakes the API up
        health.raise_for_status()
        model_version = f"{health.json()['model']}-threshold-{health.json()['threshold']}"

        scored_at = pd.Timestamp.now(tz="UTC")
        pending = []   # scored batches not yet saved

        def save():
            # Each BigQuery load job has a few seconds of fixed overhead, so batches are saved
            # together every SAVE_EVERY loans (133 jobs → 7 for a full backfill). A failure loses
            # at most SAVE_EVERY loans of work; the retry scores only what is still missing.
            if pending:
                client.load_table_from_dataframe(
                    pd.concat(pending, ignore_index=True), LIVE_SCORES,
                    job_config=bigquery.LoadJobConfig(write_disposition="WRITE_APPEND")).result()
                pending.clear()

        for start in range(0, len(new), BATCH_SIZE):
            chunk = new.iloc[start:start + BATCH_SIZE]
            # Leave out empty values so the API applies its own defaults (e.g. a first loan's history)
            loans = [{k: v for k, v in row.items() if pd.notna(v)}
                     for row in chunk[API_FIELDS].astype(object).to_dict("records")]
            resp = session.post(f"{API_URL}/predict/batch", json=loans, timeout=120)
            resp.raise_for_status()
            preds = pd.DataFrame(resp.json())

            pending.append(pd.DataFrame({
                "tbl_loan_id": chunk["tbl_loan_id"].to_numpy(),
                "probability": preds["probability"],
                "flagged": preds["flag"],
                "threshold": preds["threshold"],
                "loan_type_used": preds["loan_type_used"],
                "warnings": preds["warnings"].map(" | ".join),
                "model_version": model_version,
                "scored_at": scored_at,
            }))
            done = start + len(chunk)
            if done % SAVE_EVERY == 0 or done == len(new):
                save()
                print(f"scored and saved {done} / {len(new)}")
        return len(new)

    @task
    def refresh_sheet() -> int:
        """Rewrite the dashboard 1 Sheet from mart_portfolio_dashboard. Returns rows written."""
        import google.auth
        import gspread
        from google.cloud import bigquery

        df = bigquery.Client(project=PROJECT).query(
            f"SELECT * FROM `{PROJECT}.analytics.mart_portfolio_dashboard` ORDER BY tbl_loan_id"
        ).to_dataframe()
        df["disbursement_date"] = df["disbursement_date"].astype(str)
        values = [df.columns.tolist()] + df.astype(object).where(df.notna(), "").values.tolist()

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/spreadsheets"])
        ws = gspread.authorize(creds).open_by_key(SHEET_KEY).get_worksheet_by_id(SHEET_TAB_ID)

        # Write over the old rows in chunks, then trim any leftovers. The Sheet is never empty
        # halfway through, so Tableau never refreshes onto a blank Sheet.
        if ws.row_count < len(values):
            ws.add_rows(len(values) - ws.row_count)
        for start in range(0, len(values), 10_000):
            ws.update(values[start:start + 10_000], f"A{start + 1}", value_input_option="USER_ENTERED")
        ws.resize(rows=len(values), cols=len(df.columns))
        print(f"wrote {len(df)} rows + header to tab {ws.title}")
        return len(df)

    check_new_rows() >> dbt_build >> [score_new_loans(), refresh_sheet()]


credit_risk_pipeline()
