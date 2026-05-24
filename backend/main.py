import logging
import os
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import restaurants

_sprout_log = logging.getLogger("sprout")
if not _sprout_log.handlers:
    _h = logging.StreamHandler(sys.stderr)
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s sprout %(message)s"))
    _sprout_log.addHandler(_h)
    _sprout_log.setLevel(logging.INFO)
    _sprout_log.propagate = False

app = FastAPI(title="Sprout Scout API")

# Comma-separated list of origins allowed to call the API.
# Dev default is the Angular dev server; production sets this via env var
# on Scaleway to e.g. "https://www.sprout-scout.at,https://sprout-scout.at".
_origins_env = os.getenv("ALLOWED_ORIGINS", "http://localhost:4200")
ALLOWED_ORIGINS = [o.strip() for o in _origins_env.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(restaurants.router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok"}
