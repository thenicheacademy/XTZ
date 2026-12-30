"""HTTP application: admin dashboard, widget assets, and APIs."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from xtz import brand
from xtz.auth import (
    check_admin_token,
    create_session,
    destroy_session,
    ensure_admin_token,
    session_valid,
)
from xtz.chat import answer_question, ensure_conversation, get_conversation, list_conversations, log_message
from xtz.config import Settings, load_settings
from xtz.crawl import CrawlError
from xtz.db import connect, init_db, thread_connection
from xtz.demo import seed_demo
from xtz.ingest import delete_source, ingest_crawl, ingest_paste, ingest_upload, list_sources, reindex_embeddings
from xtz.llm import ModelError, ping
from xtz.security import RateLimiter, domain_allowed
from xtz.settings_store import (
    admin_settings,
    allowed_domains,
    ensure_defaults,
    model_config,
    public_settings,
    update_model,
    update_widget,
)

PACKAGE_DIR = Path(__file__).resolve().parent
SESSION_COOKIE = "xtz_session"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)

    conn = connect(settings.db_path)
    init_db(conn)
    generated = ensure_admin_token(conn, provided=settings.admin_token, token_file=settings.token_file)
    ensure_defaults(conn)
    if settings.demo:
        seed_demo(conn)

    app = FastAPI(title=brand.NAME, version=brand.VERSION, docs_url=None, redoc_url=None)
    app.state.settings = settings
    app.state.db = conn
    app.state.generated_admin_token = generated
    app.state.limiter = RateLimiter(settings.chat_rate_limit, settings.chat_rate_window_s)
    app.state.login_limiter = RateLimiter(10, 60)

    templates = Jinja2Templates(directory=str(PACKAGE_DIR / "templates"))
    templates.env.globals["brand"] = brand
    app.mount("/static", StaticFiles(directory=str(PACKAGE_DIR / "static")), name="static")

    def db() -> sqlite3.Connection:
        return thread_connection(settings.db_path)

    def require_admin(request: Request) -> None:
        token = request.cookies.get(SESSION_COOKIE)
        if not session_valid(db(), token):
            raise HTTPException(status_code=401, detail="Sign in required.")

    def client_ip(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def base_url(request: Request) -> str:
        if settings.public_base_url:
            return settings.public_base_url
        return str(request.base_url).rstrip("/")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "name": brand.NAME, "version": brand.VERSION}

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request) -> HTMLResponse:
        if session_valid(db(), request.cookies.get(SESSION_COOKIE)):
            return RedirectResponse("/", status_code=303)
        return templates.TemplateResponse(request, "login.html", {"error": None})

    @app.post("/login")
    async def login(request: Request) -> Response:
        if not app.state.login_limiter.allow(client_ip(request)):
            return templates.TemplateResponse(
                request,
                "login.html",
                {"error": "Too many attempts. Wait a minute and try again."},
                status_code=429,
            )
        form = await request.form()
        token = str(form.get("token") or "")
        if not check_admin_token(db(), token):
            return templates.TemplateResponse(
                request,
                "login.html",
                {"error": "That token is not valid."},
                status_code=401,
            )
        session = create_session(db(), settings.session_days)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(
            SESSION_COOKIE,
            session,
            httponly=True,
            samesite="lax",
            max_age=settings.session_days * 86400,
            path="/",
        )
        return response

    @app.post("/logout")
    def logout(request: Request) -> Response:
        destroy_session(db(), request.cookies.get(SESSION_COOKIE))
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/")
        return response

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        if not session_valid(db(), request.cookies.get(SESSION_COOKIE)):
            return RedirectResponse("/login", status_code=303)
        embed = f'<script src="{base_url(request)}/widget.js" data-bot="{public_settings(db())["bot_id"]}" async></script>'
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "embed": embed,
                "settings": admin_settings(db()),
                "demo": settings.demo,
            },
        )

    @app.get("/api/admin/overview")
    def overview(request: Request) -> dict[str, Any]:
        require_admin(request)
        sources = list_sources(db())
        conversations = list_conversations(db(), limit=5)
        model = model_config(db())
        return {
            "brand": {"name": brand.NAME, "version": brand.VERSION},
            "settings": admin_settings(db()),
            "source_count": len(sources),
            "chunk_count": sum(int(s["chunk_count"]) for s in sources),
            "conversation_count": db().execute("SELECT COUNT(*) AS n FROM conversations").fetchone()["n"],
            "model_ready": model.enabled,
            "demo": settings.demo and any(s["kind"] == "demo" for s in sources),
            "recent_conversations": conversations,
            "embed": f'<script src="{base_url(request)}/widget.js" data-bot="{public_settings(db())["bot_id"]}" async></script>',
        }

    @app.get("/api/admin/sources")
    def sources(request: Request) -> dict[str, Any]:
        require_admin(request)
        return {"sources": list_sources(db())}

    @app.post("/api/admin/sources/paste")
    async def paste_source(request: Request) -> dict[str, Any]:
        require_admin(request)
        payload = await request.json()
        try:
            source_id = ingest_paste(
                db(),
                str(payload.get("title") or "Pasted notes"),
                str(payload.get("text") or ""),
                model_config(db()),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"id": source_id, "sources": list_sources(db())}

    @app.post("/api/admin/sources/upload")
    async def upload_source(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
        require_admin(request)
        data = await file.read()
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(status_code=400, detail="That file is too large.")
        filename = file.filename or "upload.txt"
        suffix = Path(filename).suffix.lower()
        if suffix not in {".txt", ".md", ".markdown", ".pdf"}:
            raise HTTPException(status_code=400, detail="Upload a PDF, TXT, or Markdown file.")
        safe_name = Path(filename).name
        (settings.uploads_dir / safe_name).write_bytes(data)
        try:
            source_id = ingest_upload(db(), safe_name, data, model_config(db()))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"id": source_id, "sources": list_sources(db())}

    @app.post("/api/admin/sources/crawl")
    async def crawl_source(request: Request) -> dict[str, Any]:
        require_admin(request)
        payload = await request.json()
        seed = str(payload.get("url") or "")
        cap = int(payload.get("page_cap") or settings.crawl_page_cap)
        cap = max(1, min(cap, settings.crawl_page_cap))
        try:
            ids = ingest_crawl(
                db(),
                seed,
                page_cap=cap,
                timeout=settings.crawl_timeout_s,
                model=model_config(db()),
            )
        except (CrawlError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ids": ids, "sources": list_sources(db())}

    @app.delete("/api/admin/sources/{source_id}")
    def remove_source(source_id: int, request: Request) -> dict[str, Any]:
        require_admin(request)
        delete_source(db(), source_id)
        return {"sources": list_sources(db())}

    @app.post("/api/admin/widget")
    async def save_widget(request: Request) -> dict[str, Any]:
        require_admin(request)
        payload = await request.json()
        return {"settings": update_widget(db(), payload)}

    @app.post("/api/admin/model")
    async def save_model(request: Request) -> dict[str, Any]:
        require_admin(request)
        payload = await request.json()
        saved = update_model(db(), payload)
        model = model_config(db())
        indexed = 0
        if model.embeddings_enabled:
            try:
                indexed = reindex_embeddings(db(), model)
            except ModelError:
                indexed = 0
        return {"settings": saved, "embedded_chunks": indexed}

    @app.post("/api/admin/model/test")
    def test_model(request: Request) -> dict[str, Any]:
        require_admin(request)
        try:
            reply = ping(model_config(db()))
        except ModelError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "reply": reply}

    @app.get("/api/admin/conversations")
    def conversations(request: Request) -> dict[str, Any]:
        require_admin(request)
        return {"conversations": list_conversations(db())}

    @app.get("/api/admin/conversations/{conversation_id}")
    def conversation_detail(conversation_id: str, request: Request) -> dict[str, Any]:
        require_admin(request)
        item = get_conversation(db(), conversation_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        return item

    def widget_cors(request: Request) -> dict[str, str]:
        origin = request.headers.get("origin")
        headers = {
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Vary": "Origin",
        }
        allowed = allowed_domains(db())
        if origin and domain_allowed(origin, request.headers.get("referer"), allowed):
            headers["Access-Control-Allow-Origin"] = origin
        elif not allowed:
            headers["Access-Control-Allow-Origin"] = origin or "*"
        return headers

    @app.options("/api/widget/{path:path}")
    def widget_options(path: str, request: Request) -> Response:
        return Response(status_code=204, headers=widget_cors(request))

    @app.get("/api/widget/config")
    def widget_config(request: Request, bot: str | None = None) -> JSONResponse:
        settings_public = public_settings(db())
        if bot and bot != settings_public["bot_id"]:
            raise HTTPException(status_code=404, detail="Unknown bot.")
        if not domain_allowed(request.headers.get("origin"), request.headers.get("referer"), allowed_domains(db())):
            raise HTTPException(status_code=403, detail="This domain is not allowed to load the widget.")
        payload = {
            "bot_id": settings_public["bot_id"],
            "name": settings_public["bot_name"],
            "color": settings_public["bot_color"],
            "greeting": settings_public["bot_greeting"],
        }
        return JSONResponse(payload, headers=widget_cors(request))

    @app.post("/api/widget/chat")
    async def widget_chat(request: Request) -> JSONResponse:
        if not app.state.limiter.allow(client_ip(request)):
            return JSONResponse({"detail": "Too many messages. Please wait a moment."}, status_code=429, headers=widget_cors(request))
        if not domain_allowed(request.headers.get("origin"), request.headers.get("referer"), allowed_domains(db())):
            return JSONResponse({"detail": "This domain is not allowed to use the widget."}, status_code=403, headers=widget_cors(request))
        payload = await request.json()
        bot = str(payload.get("bot") or "")
        public = public_settings(db())
        if bot and bot != public["bot_id"]:
            raise HTTPException(status_code=404, detail="Unknown bot.")
        question = str(payload.get("message") or "")
        conversation_id = payload.get("conversation_id")
        visitor_id = str(payload.get("visitor_id") or "")[:80] or None
        origin = request.headers.get("origin") or request.headers.get("referer")
        try:
            result = answer_question(
                db(),
                question,
                bot_name=public["bot_name"],
                greeting=public["bot_greeting"],
                model=model_config(db()),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        cid = ensure_conversation(db(), str(conversation_id) if conversation_id else None, visitor_id=visitor_id, origin=origin)
        log_message(db(), cid, "user", question.strip())
        log_message(db(), cid, "assistant", result["answer"], result["citations"])
        body = {
            "conversation_id": cid,
            "answer": result["answer"],
            "citations": result["citations"],
            "grounded": result["grounded"],
        }
        return JSONResponse(body, headers=widget_cors(request))

    @app.get("/widget.js")
    def widget_js() -> FileResponse:
        return FileResponse(PACKAGE_DIR / "static" / "widget.js", media_type="application/javascript")

    @app.get("/preview", response_class=HTMLResponse)
    def preview(request: Request) -> HTMLResponse:
        if not session_valid(db(), request.cookies.get(SESSION_COOKIE)):
            return RedirectResponse("/login", status_code=303)
        public = public_settings(db())
        return templates.TemplateResponse(
            request,
            "preview.html",
            {"bot_id": public["bot_id"], "base": base_url(request)},
        )

    return app
