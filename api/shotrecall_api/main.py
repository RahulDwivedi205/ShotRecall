from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import init_db
from .routers import auth, clips, coaching, comparisons, media, meta, pilot, review, search, sessions


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="ShotRecall API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().web_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (auth, sessions, clips, media, search, comparisons, coaching, review, pilot, meta):
    app.include_router(r.router)
