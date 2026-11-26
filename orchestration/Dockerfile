FROM astrocrpublic.azurecr.io/runtime:3.4-1

# dbt doesn't support Python 3.14 (Airflow's version), so it gets its own virtual environment
# on Python 3.12, the same split as the laptop's .venv-dbt. Versions match the laptop.
# uv downloads Python 3.12 into the image; Cosmos calls dbt from this venv.
ENV UV_PYTHON_INSTALL_DIR=/usr/local/airflow/.uv-python
RUN uv venv --python 3.12 /usr/local/airflow/dbt_venv \
    && uv pip install --no-cache --python /usr/local/airflow/dbt_venv/bin/python \
       dbt-core==1.12.7 dbt-bigquery==1.12.4
