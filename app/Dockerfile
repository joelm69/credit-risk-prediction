FROM python:3.14-slim

# XGBoost needs the OpenMP library on Linux (the Mac fix was brew install libomp)
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Requirements first, so code edits don't reinstall every library (layer caching)
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the code AND the model files
COPY app/main.py ./app/main.py
COPY models ./models

# Tell main.py where the model files are inside the container
ENV MODEL_DIR=/app/models

# A Cloud Run service must keep listening on $PORT (8080 by default), on all addresses.
# sh -c lets ${PORT} be filled in; exec makes uvicorn the main process, so it receives
# Cloud Run's shutdown signal directly and can finish requests cleanly.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
