from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .db import Base, engine
from .routes import adsorptions, frontend, structures

# Create tables on startup for the demo environment.
# In production you'd likely run migrations instead.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.project_name,
    description="Demo API for storing Fe-N-C substrate structures and adsorption configs.",
    version=settings.api_version,
)

# Enable CORS for browser clients (React/Vue/Svelte front-ends, etc.).
cors_origins = settings.backend_cors_origins or ["*"]
allow_credentials = "*" not in cors_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"message": "Fe-N-C materials API is live"}


app.include_router(frontend.router)
app.include_router(structures.router)
app.include_router(adsorptions.router)
