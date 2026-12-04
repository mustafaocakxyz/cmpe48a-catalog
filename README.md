# Catalog API

HTTP API for a small item catalog, built for the CMPE 48A term project.

An item has an id, a name, a price in cents, and a stock count. The app is the part we wrote. Google Cloud is where it will run.

## What runs where

Three Google Cloud pieces, plus the laptop that sends the test traffic:

- **Kubernetes (GKE)** runs this API in containers. Two copies stay up. If CPU use stays high, Kubernetes starts more copies, up to six. All of them fit on one `e2-medium` machine in `us-central1-a`.
- **A virtual machine** (`e2-micro`, no public address) runs PostgreSQL. Every list, fetch, and create uses that database. If the machine is off, the API cannot answer.
- **A Cloud Function** runs only when an item is created. It stores a short JSON note in a Cloud Storage bucket. Listing and fetching items do not call it.
- **Locust**, on the laptop, sends the test traffic to the Kubernetes node on port `30080`.

Creating an item does two things, in order. The API saves the row first. Then it calls the function and waits, up to 5 seconds. The response field `activity_logged` says whether that call succeeded. If the function is down, the item still exists.

## Run locally

Docker is required.

```bash
docker compose up --build
```

The API listens on http://localhost:8080. Postgres is on localhost:5433 with user `catalog`, password `catalog`, and database `catalog`. Those values are for this laptop only.

With no `FUNCTION_URL`, creates succeed and `activity_logged` is `false`.

## Endpoints

| Method | Path | Behavior |
|---|---|---|
| `GET` | `/live` | `200` when the process is up. Kubernetes uses this to decide whether to restart a container. |
| `GET` | `/health` | `200` when Postgres answers, `503` otherwise. Kubernetes uses this to decide whether to send traffic. |
| `GET` | `/items?limit=20&offset=0` | List items, oldest id first. `limit` is 1–100. |
| `GET` | `/items/{id}` | One item, or `404` |
| `POST` | `/items` | Create an item, then call the function. Body: `name`, `price_cents`, `stock` |

```bash
curl http://localhost:8080/health

curl -X POST http://localhost:8080/items \
  -H 'Content-Type: application/json' \
  -d '{"name":"Notebook","price_cents":1299,"stock":10}'

curl http://localhost:8080/items
curl http://localhost:8080/items/1
```

## Configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Postgres address. Required. |
| `FUNCTION_URL` | Address of the Cloud Function. Empty means "do not call it". |
| `FUNCTION_TOKEN` | Shared password sent as `X-Log-Token`. The function rejects any other caller. |

## Deploy on Google Cloud

Project `cmpe48a-catalog`, region `us-central1`, zone `us-central1-a`. Do this in one sitting, then delete the cluster when you stop. The commands below are the ones used to build the system.

1. Pick a long random string and keep it. It is the function token. It is not stored in this repo.

2. Create the log bucket and the function:

```bash
gcloud config set project cmpe48a-catalog
gcloud services enable compute.googleapis.com container.googleapis.com \
  cloudfunctions.googleapis.com storage.googleapis.com artifactregistry.googleapis.com \
  cloudbuild.googleapis.com

gcloud storage buckets create gs://cmpe48a-catalog-activity --location=us-central1

gcloud functions deploy log-activity \
  --no-gen2 \
  --runtime=python312 \
  --trigger-http \
  --allow-unauthenticated \
  --entry-point=log_activity \
  --memory=256MB \
  --region=us-central1 \
  --source=function \
  --set-env-vars=BUCKET=cmpe48a-catalog-activity,FUNCTION_TOKEN=THE_TOKEN
```

`--allow-unauthenticated` lets the API call the function over HTTP. The token inside the request is what stops anyone else from writing logs. Copy the function URL from the command output.

The function's service account needs to write objects in the bucket. If the first create stores nothing, grant that account **Storage Object Creator** on `cmpe48a-catalog-activity`.

3. Build the API image and push it:

```bash
gcloud artifacts repositories create catalog \
  --repository-format=docker --location=us-central1

gcloud auth configure-docker us-central1-docker.pkg.dev
docker build --platform linux/amd64 -t us-central1-docker.pkg.dev/cmpe48a-catalog/catalog/api:latest .
docker push us-central1-docker.pkg.dev/cmpe48a-catalog/catalog/api:latest
```

4. Create the cluster. One zonal cluster, one `e2-medium` node, a 30 GB standard disk:

```bash
gcloud container clusters create catalog \
  --zone=us-central1-a \
  --machine-type=e2-medium \
  --num-nodes=1 \
  --disk-type=pd-standard \
  --disk-size=30

gcloud container clusters get-credentials catalog --zone=us-central1-a
```

5. Create the database virtual machine in the console: name `catalog-db`, zone `us-central1-a`, machine type `e2-micro`, boot disk Debian, 20 GB standard persistent disk, no external IP. Install PostgreSQL with `scripts/setup-postgres.sh`. The firewall rule `catalog-db-from-pods` allows port 5432 only from the cluster's pod addresses (`10.80.0.0/14`) and only to instances tagged `catalog-db`. The database listens on the VM's internal address, `10.128.0.4`.

6. Give the API the three settings, then start it. Replace the host and the password with the VM's internal IP and the database password:

```bash
kubectl create secret generic catalog-api \
  --from-literal=DATABASE_URL='postgresql://catalog:PASSWORD@10.0.0.0:5432/catalog' \
  --from-literal=FUNCTION_URL='https://FUNCTION_URL' \
  --from-literal=FUNCTION_TOKEN='THE_TOKEN'

kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml -f k8s/hpa.yaml
kubectl get pods
```

Each container asks for 0.1 CPU and 128 MiB, and it is not allowed to use more than that. Six of those fit on the one node. The autoscaler adds a container when average CPU stays above 70% of that 0.1 CPU, and it will not go below 2 or above 6.

7. Open port 30080 on the node to your laptop, then call it:

```bash
curl "http://NODE_IP:30080/health"
```

`NODE_IP` is the external address of the single cluster node.

## Load test

Install Locust on the laptop, not in the API image:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-locust.txt
sh scripts/seed.sh http://NODE_IP:30080
```

The seed creates items 1 through 50. The "open one item" task picks an id in that range, so a missing row is not counted as an error.

Two series, four user counts each (10, 50, 100, 200). Each run lasts 5 minutes. Leave a short pause between runs.

Autoscaling on (the HPA file from step 6 is already applied):

```bash
.venv/bin/locust -f locustfile.py --headless \
  -H http://NODE_IP:30080 -u 10 -r 2 -t 5m \
  --csv results/hpa-u10
```

Repeat with `-u 50`, `-u 100`, and `-u 200`.

Autoscaling off, fixed at 2 copies:

```bash
kubectl delete -f k8s/hpa.yaml
kubectl scale deployment catalog-api --replicas=2
```

Run the same four Locust commands and write the CSV files under `results/fixed-u10` and so on. Apply `k8s/hpa.yaml` again when the fixed series is done.

The user count and the autoscaling switch are the two things we change. Locust records latency, requests per second, and errors. The GKE metrics page records CPU, memory, and the replica count for the same time range.

## Stop the bill

```bash
gcloud container clusters delete catalog --zone=us-central1-a
```

Stop the database virtual machine in the console as well. The function and the bucket cost nothing at this size while they sit idle.
