FROM python:3.14-slim

WORKDIR /app

# Print straight to Cloud Run's logs instead of buffering (otherwise errors never show up)
ENV PYTHONUNBUFFERED=1

# Requirements first, so code edits don't reinstall the libraries (layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py training_ranges.json calibration.json imara_logo.png imara_mark.png ./
COPY .streamlit ./.streamlit

# Cloud Run sends traffic to $PORT (8080 by default); listen on all addresses.
# exec makes streamlit the main process, so it receives Cloud Run's shutdown signal.
CMD ["sh", "-c", "exec streamlit run app.py --server.port=${PORT:-8080} --server.address=0.0.0.0"]
