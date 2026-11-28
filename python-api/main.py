import asyncio
import hashlib
import os
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

SCHEMA = "python_api"
OUT = 'id, name, email, "user"'


class UserIn(BaseModel):
    name: str = Field(min_length=1)
    email: str = Field(min_length=1)
    user: str = Field(min_length=1)
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    user: str


def sha(p: str) -> str:
    return hashlib.sha256(p.encode()).hexdigest()


async def migrate(pool: asyncpg.Pool):
    # O advisory lock evita corrida entre replicas.
    async with pool.acquire() as conn:
        await conn.execute("SELECT pg_advisory_lock(42)")
        try:
            await conn.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
            await conn.execute(f"""CREATE TABLE IF NOT EXISTS {SCHEMA}.users (
                id       SERIAL PRIMARY KEY,
                name     TEXT NOT NULL,
                email    TEXT NOT NULL,
                "user"   TEXT NOT NULL,
                password TEXT NOT NULL
            )""")
        finally:
            await conn.execute("SELECT pg_advisory_unlock(42)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    for _ in range(30):
        try:
            app.state.pool = await asyncpg.create_pool(
                host=os.getenv("DB_HOST", "postgres"),
                port=int(os.getenv("DB_PORT", "5432")),
                user=os.getenv("DB_USER", "app"),
                password=os.getenv("DB_PASSWORD", "app"),
                database=os.getenv("DB_NAME", "usersdb"),
                min_size=1,
                max_size=int(os.getenv("DB_POOL_SIZE", "10")),
            )
            await migrate(app.state.pool)
            break
        except Exception as e:  # banco ainda subindo
            print("banco indisponivel, tentando de novo:", e, flush=True)
            await asyncio.sleep(2)
    else:
        raise RuntimeError("nao foi possivel conectar ao banco")
    yield
    await app.state.pool.close()


app = FastAPI(lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"error": "dados invalidos"})


def valid_id(user_id: int):
    if not (0 < user_id <= 2147483647):
        raise HTTPException(status_code=400, detail="id invalido")


@app.get("/health")
async def health():
    return Response("ok")


@app.post("/users", status_code=201, response_model=UserOut)
async def create_user(u: UserIn, request: Request):
    row = await request.app.state.pool.fetchrow(
        f'INSERT INTO {SCHEMA}.users (name, email, "user", password) VALUES ($1,$2,$3,$4) RETURNING {OUT}',
        u.name, u.email, u.user, sha(u.password))
    return dict(row)


@app.get("/users", response_model=list[UserOut])
async def list_users(request: Request):
    rows = await request.app.state.pool.fetch(f"SELECT {OUT} FROM {SCHEMA}.users ORDER BY id")
    return [dict(r) for r in rows]


@app.get("/users/{user_id}", response_model=UserOut)
async def get_user(user_id: int, request: Request):
    valid_id(user_id)
    row = await request.app.state.pool.fetchrow(f"SELECT {OUT} FROM {SCHEMA}.users WHERE id=$1", user_id)
    if not row:
        raise HTTPException(status_code=404, detail="nao encontrado")
    return dict(row)


@app.put("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: int, u: UserIn, request: Request):
    valid_id(user_id)
    row = await request.app.state.pool.fetchrow(
        f'UPDATE {SCHEMA}.users SET name=$1, email=$2, "user"=$3, password=$4 WHERE id=$5 RETURNING {OUT}',
        u.name, u.email, u.user, sha(u.password), user_id)
    if not row:
        raise HTTPException(status_code=404, detail="nao encontrado")
    return dict(row)


@app.delete("/users/{user_id}", status_code=204)
async def delete_user(user_id: int, request: Request):
    valid_id(user_id)
    result = await request.app.state.pool.execute(f"DELETE FROM {SCHEMA}.users WHERE id=$1", user_id)
    if result == "DELETE 0":
        raise HTTPException(status_code=404, detail="nao encontrado")
    return Response(status_code=204)
