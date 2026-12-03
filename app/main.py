import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, field_validator

from app.activity import notify_activity

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")

pool = ConnectionPool(
    conninfo=DATABASE_URL,
    min_size=1,
    max_size=10,
    kwargs={"row_factory": dict_row},
    open=False,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0)
)
"""


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    price_cents: int = Field(ge=0)
    stock: int = Field(ge=0)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped


class Item(ItemIn):
    id: int


class CreatedItem(Item):
    activity_logged: bool


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open()
    pool.wait(timeout=10)
    with pool.connection() as conn:
        conn.execute(SCHEMA)
        conn.commit()
    yield
    pool.close()


app = FastAPI(title="Catalog API", lifespan=lifespan)


@app.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok"}


@app.get("/items", response_model=list[Item])
def list_items(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict]:
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, name, price_cents, stock
            FROM items
            ORDER BY id
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        ).fetchall()
    return rows


@app.get("/items/{item_id}", response_model=Item)
def get_item(item_id: int) -> dict:
    with pool.connection() as conn:
        row = conn.execute(
            """
            SELECT id, name, price_cents, stock
            FROM items
            WHERE id = %s
            """,
            (item_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="item not found")
    return row


@app.post("/items", response_model=CreatedItem, status_code=201)
def create_item(item: ItemIn) -> dict:
    with pool.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO items (name, price_cents, stock)
            VALUES (%s, %s, %s)
            RETURNING id, name, price_cents, stock
            """,
            (item.name, item.price_cents, item.stock),
        ).fetchone()
        conn.commit()
    row["activity_logged"] = notify_activity(row)
    return row
