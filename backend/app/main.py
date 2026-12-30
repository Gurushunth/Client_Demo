from fastapi import APIRouter, FastAPI
from sqlalchemy import text

from .deps import DB
from .routers import admin, audit, auth, campaigns, dashboard, duplicates, exports, filters, imports, meta, persons, templates

app = FastAPI(
    title="People Data Portal API", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

api = APIRouter(prefix="/api")


@api.get("/health", tags=["health"])
def health(db: DB):
    db.execute(text("select 1"))
    return {"status": "ok"}


for module in (auth, meta, persons, filters, exports, campaigns, templates, duplicates, dashboard, imports, audit, admin):
    api.include_router(module.router)
app.include_router(api)
