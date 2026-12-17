"""Application wiring only."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api import health, reservations, vehicles
from .api.errors import register_error_handling
from .db import Database, create_pool, database_url, init_schema


@asynccontextmanager
async def lifespan(app: FastAPI):
    url = database_url()
    init_schema(url)
    pool = create_pool(url)
    pool.open(wait=True)
    app.state.db = Database(pool)
    yield
    pool.close()


app = FastAPI(title="Vehicle Reservations", lifespan=lifespan)
register_error_handling(app)
for module in (health, vehicles, reservations):
    app.include_router(module.router)
