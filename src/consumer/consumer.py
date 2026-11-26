import json
import sys
from time import timezone
from confluent_kafka import Consumer
from google.cloud import secretmanager
from datetime import datetime, timezone
from google.cloud import bigquery

PROJECT_ID = "credit-risk-515014"


def get_secret(name):
    client = secretmanager.SecretManagerServiceClient()
    path = f"projects/{PROJECT_ID}/secrets/{name}/versions/latest"
    response = client.access_secret_version(name=path)
    return response.payload.data.decode("UTF-8")


# 1. Get the API key and secret from Secret Manager
api_key = get_secret("confluent_consumer_api_key")
api_secret = get_secret("confluent_consumer_api_secret")
print("key length:", len(api_key))
print("secret length:", len(api_secret))

# 2. Connect to Kafka and read the waiting messages
BOOTSTRAP_SERVERS = "pkc-n3603.us-central1.gcp.confluent.cloud:9092"
TOPIC = "loans"
GROUP_ID = "loans-bq-loader"
MAX_MESSAGES = 20000


def read_messages(consumer):
    messages = []
    timeout = 30
    while len(messages) < MAX_MESSAGES:
        batch = consumer.consume(num_messages=1000, timeout=timeout)
        timeout = 10
        if not batch:
            break
        for msg in batch:
            if msg.error():
                raise RuntimeError(msg.error())
            messages.append(msg)
    return messages


consumer = Consumer({
    "bootstrap.servers": BOOTSTRAP_SERVERS,
    "security.protocol": "SASL_SSL",
    "sasl.mechanisms": "PLAIN",
    "sasl.username": api_key,
    "sasl.password": api_secret,
    "group.id": GROUP_ID,
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False,
})
consumer.subscribe([TOPIC])
messages = read_messages(consumer)
print("messages read:", len(messages))
# 3. "Nothing new" check: if no messages are waiting, log it and exit
if not messages:
    print("Nothing new to load.")
    consumer.close()
    sys.exit(0)

# 4. Turn each JSON message back into a row
loaded_at = datetime.now(timezone.utc).isoformat()
rows = []
for msg in messages:
    row = json.loads(msg.value())
    row["kafka_offset"] = msg.offset()
    row["loaded_at"] = loaded_at
    rows.append(row)

print("rows:", len(rows), "| offsets", rows[0]["kafka_offset"], "to", rows[-1]["kafka_offset"])
print("columns per row:", len(rows[0]))

RAW_TABLE = f"{PROJECT_ID}.raw.loans_raw"


def load_rows(rows):
    client = bigquery.Client(project=PROJECT_ID)
    job_config = bigquery.LoadJobConfig(write_disposition="WRITE_APPEND")
    job = client.load_table_from_json(rows, RAW_TABLE, job_config=job_config)
    job.result()
    return job.output_rows


# 5. Load the rows into BigQuery
loaded = load_rows(rows)
if loaded != len(rows):
    print("Only", loaded, "of", len(rows), "loaded. Not committing.")
    consumer.close()
    sys.exit(1)
print("loaded into BigQuery:", loaded)

# 6. Commit the offsets, only after the load succeeds
consumer.commit(asynchronous=False)
print("committed up to offset", rows[-1]["kafka_offset"])