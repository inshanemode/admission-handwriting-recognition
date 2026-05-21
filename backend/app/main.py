from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .core.config import settings
from .core.database import Base, engine
from .routers import auth, batches, exports, records
from .services.storage import ensure_directories

Base.metadata.create_all(bind=engine)
ensure_directories()

app = FastAPI(title=settings.app_name)

app.mount("/media", StaticFiles(directory="data"), name="media")

app.include_router(auth.router)
app.include_router(batches.router)
app.include_router(records.router)
app.include_router(exports.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


app = CORSMiddleware(
    app,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex_value,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
