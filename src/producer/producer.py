from google.cloud import secretmanager
from google.cloud import bigquery
from google.cloud import storage
import pandas as pd
import io
import sys

PROJECT_ID = "credit-risk-515014"
BOOTSTRAP_SERVERS = "pkc-n3603.us-central1.gcp.confluent.cloud:9092"
TOPIC = "loans"

#	Step	Needs
#1	Get the API key and secret from Secret Manager	Nothing
#2	Read the high-water mark from BigQuery	Nothing
#3	Read train.csv from the bucket	Nothing
#4	“Nothing left” check: if the mark ≥ number of rows, log it and exit	The mark (2) and the file (3)
#5	Pick the next 5,000 rows, starting at the mark	The mark (2) and the file (3)
#6	Turn each picked row into a JSON message with row_number	The rows (5)
#7	Send the messages to the loans topic, and wait for Kafka to confirm	The key (1) and the messages (6)
#8	Save the new high-water mark (old mark + rows sent)	Kafka’s confirmation (7)


def get_secret(name):
    client = secretmanager.SecretManagerServiceClient()
    path = f"projects/{PROJECT_ID}/secrets/{name}/versions/latest"
    response = client.access_secret_version(name=path)
    return response.payload.data.decode("UTF-8")


# 1. Get the API key and secret from Secret Manager
api_key = get_secret("confluent_producer_api_key")
api_secret = get_secret("confluent_producer_api_secret")

print("key length:", len(api_key))
print("secret length:", len(api_secret))


STATE_TABLE = f"{PROJECT_ID}.pipeline_state.producer_state"


def read_mark():
    client = bigquery.Client(project=PROJECT_ID)
    rows = client.query(f"SELECT last_row FROM `{STATE_TABLE}`").result()
    return next(iter(rows)).last_row


# 2. Read the high-water mark from BigQuery
mark = read_mark()
print("mark:", mark)



BUCKET = "credit-risk-515014-raw"


def read_loans():
    client = storage.Client(project=PROJECT_ID)
    data = client.bucket(BUCKET).blob("train.csv").download_as_bytes()
    df = pd.read_csv(io.BytesIO(data))
    df.columns = df.columns.str.lower()
    return df


# 3. Read train.csv from the bucket
loans = read_loans()
print("rows:", len(loans))



BATCH_SIZE = 5000

# 4. "Nothing left" check
if mark >= len(loans):
    print("Nothing left to send:", len(loans), "rows already sent.")
    sys.exit(0)

# 5. Pick the next 5,000 rows, starting at the mark
batch = loans.iloc[mark : mark + BATCH_SIZE].copy()
batch["row_number"] = range(mark, mark + len(batch))
print("batch:", len(batch), "rows, from", batch["row_number"].min(), "to", batch["row_number"].max())

# 6. Turn each picked row into a JSON message with row_number
messages = batch.to_json(orient="records", lines=True).splitlines()
print("messages:", len(messages))
print(messages[0])

from confluent_kafka import Producer

def send_messages(messages, keys):
    producer = Producer({
        "bootstrap.servers": BOOTSTRAP_SERVERS,
        "security.protocol": "SASL_SSL",
        "sasl.mechanisms": "PLAIN",
        "sasl.username": api_key,
        "sasl.password": api_secret,
        "acks": "all",
    })

    failed = []

    def on_delivery(err, msg):
        if err is not None:
            failed.append(err)

    for key, value in zip(keys, messages):
        producer.produce(TOPIC, key=key, value=value, on_delivery=on_delivery)
        producer.poll(0)

    not_sent = producer.flush(60)
    return len(messages) - len(failed) - not_sent

# 7. Send the messages to the loans topic, and wait for Kafka to confirm
delivered = send_messages(messages, batch["id"].tolist())
if delivered != len(messages):
    print("Only", delivered, "of", len(messages), "delivered. Not saving the mark.")
    sys.exit(1)
print("delivered:", delivered)

def save_mark(new_mark):
    client = bigquery.Client(project=PROJECT_ID)
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("new_mark", "INT64", new_mark)]
    )
    sql = f"""
        UPDATE `{STATE_TABLE}`
        SET last_row = @new_mark, updated_at = CURRENT_TIMESTAMP()
        WHERE TRUE
    """
    client.query(sql, job_config=job_config).result()


# 8. Save the new high-water mark (old mark + rows sent)
new_mark = mark + delivered
save_mark(new_mark)
print("new mark:", new_mark)