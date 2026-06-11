import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.api import admin, auth, chat, livechat, widget, ws_operator, ws_visitor
from app.config import settings
from app.models.database import AdminUser, get_db, init_db
from app.rate_limiter import limiter
from app.services.auth import decode_token, validate_secret_key

app = FastAPI(title="RAG Chatbot API", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


WRITE_METHODS = {"POST", "PUT", "DELETE", "PATCH"}
# Auth endpoints stay open so the demo account can still sign in, refresh and sign out
DEMO_ALLOWED_PATHS = {"/api/auth/login", "/api/auth/refresh", "/api/auth/logout"}

class DemoReadOnlyMiddleware(BaseHTTPMiddleware):
    """Rejects writes from demo accounts so the public demo stays unchanged."""
    async def dispatch(self, request: Request, call_next):
        if request.method in WRITE_METHODS and request.url.path not in DEMO_ALLOWED_PATHS:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                try:
                    payload = decode_token(token, expected_type="access")
                    user_id = payload.get("sub")
                    if user_id:
                        db = next(get_db())
                        try:
                            # The role comes from the database, not the token, so a role change applies immediately
                            user = db.query(AdminUser).filter(AdminUser.id == user_id).first()
                            if user and user.role == "demo":
                                return JSONResponse(
                                    status_code=403,
                                    content={"detail": "Cont demo - modificările nu sunt permise"},
                                )
                        finally:
                            db.close()
                except Exception:
                    # A bad token is left for the route's own auth check to reject
                    pass
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'"
        return response


# Starlette runs the last added middleware first, so CORS wraps everything and even demo 403s get CORS headers
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(DemoReadOnlyMiddleware)

# The widget runs on customer sites, so CORS has to allow any origin
# Admin routes are protected by JWT instead
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router, prefix="/api", tags=["Auth"])
app.include_router(chat.router, prefix="/api", tags=["Chat"])
app.include_router(admin.router, prefix="/api", tags=["Admin"])
app.include_router(widget.router, prefix="/api", tags=["Widget"])
app.include_router(livechat.router, prefix="/api", tags=["LiveChat"])
app.include_router(ws_visitor.router, tags=["WebSocket"])
app.include_router(ws_operator.router, tags=["WebSocket"])

static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.on_event("startup")
async def startup():
    validate_secret_key()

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
