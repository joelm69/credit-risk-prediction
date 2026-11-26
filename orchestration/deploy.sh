#!/usr/bin/env bash
# Deploy the pipeline to Astro.
#
# Locally, docker-compose.override.yml lends Airflow the dbt project from ../credit_risk.
# Astro's cloud can't see the laptop, so the project is copied into include/ first and
# built into the image. ../credit_risk stays the one copy to edit; include/credit_risk is
# a build artefact (git-ignored) refreshed on every deploy.
set -euo pipefail
cd "$(dirname "$0")"

rsync -a --delete \
  --exclude target/ --exclude logs/ --exclude .user.yml \
  ../credit_risk/ include/credit_risk/

echo "dbt project copied into include/credit_risk ($(find include/credit_risk/models -name '*.sql' | wc -l | tr -d ' ') models)"
astro deploy "$@"
