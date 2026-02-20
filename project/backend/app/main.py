from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import admin, chat, widget
from app.models.database import init_db

app = FastAPI(title="RAG Chatbot API", version="1.0.0")

# The widget runs on customer sites, so CORS has to allow any origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api", tags=["Chat"])
app.include_router(admin.router, prefix="/api", tags=["Admin"])
app.include_router(widget.router, prefix="/api", tags=["Widget"])

import os

static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.on_event("startup")
async def startup():
    init_db()
    from app.services.embeddings import migrate_chunks_add_bot_id
    try:
        count = migrate_chunks_add_bot_id()
        if count > 0:
            print(f"Migrated {count} ChromaDB chunks to include bot_id")
    # A Chroma problem shouldn't keep the API from starting
    except Exception as e:
        print(f"ChromaDB migration note: {e}")


@app.get("/")
async def root():
    return {"message": "RAG Chatbot API is running"}
