#!/usr/bin/env bash
# Build the pipeline image for the Cloud Run job (plan B: Airflow without an always-on scheduler).
#
# Same image as `astro dev` (Airflow + Cosmos + dbt in its own venv), plus the dbt project
# copied into include/ because Cloud Run can't see the laptop. The job runs
#   airflow db migrate && airflow dags test credit_risk_pipeline
# once per hour (Cloud Scheduler at :20), using a throwaway SQLite database, then exits.
#
# Usage: ./build_cloud_job.sh v1
set -euo pipefail
cd "$(dirname "$0")"
TAG="${1:?usage: ./build_cloud_job.sh <tag>}"
IMG="us-central1-docker.pkg.dev/credit-risk-515014/creditrisk/pipeline:${TAG}"

rsync -a --delete \
  --exclude target/ --exclude logs/ --exclude .user.yml \
  ../credit_risk/ include/credit_risk/

docker build --platform linux/amd64 -t "$IMG" .
docker push "$IMG"
echo "pushed $IMG"
