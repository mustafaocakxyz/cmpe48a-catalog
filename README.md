# Catalog API

HTTP API for a small item catalog. Built for the CMPE 48A term project. This repository currently holds the application. Cloud deployment is added later.

An item has an id, a name, a price in cents, and a stock count.

## Run locally

Docker is required.

```bash
docker compose up --build
```

The API listens on http://localhost:8080. Postgres is available on localhost:5433 with user `catalog`, password `catalog`, and database `catalog`. Those credentials are for local use.

## Endpoints

| Method | Path | Behavior |
|---|---|---|
| `GET` | `/health` | `200` when Postgres answers, `503` otherwise |
| `GET` | `/items?limit=20&offset=0` | List items, oldest id first. `limit` is 1–100. |
| `GET` | `/items/{id}` | One item, or `404` |
| `POST` | `/items` | Create an item. Body: `name`, `price_cents`, `stock` |

```bash
curl http://localhost:8080/health

curl -X POST http://localhost:8080/items \
  -H 'Content-Type: application/json' \
  -d '{"name":"Notebook","price_cents":1299,"stock":10}'

curl http://localhost:8080/items
curl http://localhost:8080/items/1
```

## Configuration

`DATABASE_URL` is required, for example:

```
postgresql://catalog:catalog@localhost:5433/catalog
```
