from __future__ import annotations

import logging
import sys
import time
from collections import deque
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.config import get_config
from app.formatter import format_telegram_message
from app.schemas import HealthResponse, WebhookPayload, WebhookResponse
from app.settings import AppSettings, get_settings
from app.state import StateManager
from app.telegram_auth import start_login as do_start_login
from app.telegram_auth import submit_2fa as do_submit_2fa
from app.telegram_auth import verify_code as do_verify_code
from app.telegram_client import TelegramSender


# Configure logging
def setup_logging(level: str) -> None:
    """Setup structured logging."""
    log_format = (
        '{"timestamp":"%(asctime)s","level":"%(levelname)s",'
        '"logger":"%(name)s","message":"%(message)s"}'
    )
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=log_format,
        handlers=[logging.StreamHandler(sys.stdout)],
    )


# Global instances
telegram_sender: Optional[TelegramSender] = None
state_manager: Optional[StateManager] = None
recent_webhooks: deque = deque(maxlen=50)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global telegram_sender, state_manager

    config = get_config()
    settings = get_settings()
    setup_logging(config.LOG_LEVEL)

    logger = logging.getLogger(__name__)
    logger.info("Starting application...")

    # Initialize state manager
    state_manager = StateManager(config.STATE_PATH)
    logger.info("State manager initialized with path: %s", config.STATE_PATH)

    # Initialize Telegram client only when API credentials are configured
    if config.is_telegram_configured():
        session_string = settings.get_current_session() or config.TG_STRING_SESSION
        target = settings.settings.target_chat or config.TG_TARGET
        current_session = session_string if session_string else ""
        telegram_sender = TelegramSender(
            api_id=config.TG_API_ID,
            api_hash=config.TG_API_HASH,
            string_session=current_session,
            target=target,
        )
        if current_session:
            try:
                await telegram_sender.start()
            except Exception as e:
                logger.error("Failed to start Telegram client on startup: %s", e)
        else:
            logger.warning("Telegram client started in disconnected mode (waiting for session)")
    else:
        telegram_sender = None
        logger.info("Telegram API not configured; configure in UI or set TG_API_ID / TG_API_HASH")

    yield

    # Cleanup
    if telegram_sender:
        await telegram_sender.stop()
    logger.info("Application shutdown complete")


app = FastAPI(
    title="Canada28 Telegram Pusher",
    description="Receives Canada-28 webhook and pushes notifications to Telegram",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/healthz", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint."""
    return HealthResponse(ok=True)


# --- API Endpoints for Control Panel ---

class UpdateSettingsRequest(BaseModel):
    target_chat: Optional[str] = None
    message_template: Optional[str] = None

@app.get("/api/settings", response_model=AppSettings)
async def get_app_settings() -> AppSettings:
    """Get current application settings."""
    return get_settings().settings

@app.post("/api/settings")
async def update_app_settings(req: UpdateSettingsRequest) -> dict:
    """Update settings."""
    manager = get_settings()
    if req.target_chat is not None:
        manager.update_target(req.target_chat)
        # Update running client if target changed
        if telegram_sender and telegram_sender.is_connected:
             telegram_sender.target = req.target_chat
             
    if req.message_template is not None:
        manager.update_template(req.message_template)
        
    return {"ok": True}

class AddSessionRequest(BaseModel):
    phone: str
    session_string: str

@app.post("/api/sessions")
async def add_session(req: AddSessionRequest) -> dict:
    """Add a new session."""
    manager = get_settings()
    manager.add_session(req.phone, req.session_string)
    return {"ok": True}

class SwitchSessionRequest(BaseModel):
    phone: str

@app.post("/api/sessions/switch")
async def switch_session(req: SwitchSessionRequest) -> dict:
    """Switch active session."""
    manager = get_settings()
    try:
        session_str = manager.switch_session(req.phone)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
        
    # Restart client
    if telegram_sender:
        try:
            target = manager.settings.target_chat or get_config().TG_TARGET
            await telegram_sender.update_credentials(session_str, target)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to connect: {e}") from e
            
    return {"ok": True}

@app.get("/api/chats")
async def list_chats() -> list[dict]:
    """List available chats from current session."""
    if not telegram_sender or not telegram_sender.is_connected:
        raise HTTPException(status_code=503, detail="Telegram client not connected")
    
    return await telegram_sender.get_dialogs()

@app.get("/api/logs")
async def get_logs() -> list[dict]:
    """Get recent webhook logs."""
    return list(recent_webhooks)


# --- Service config (TG_API_ID, TG_API_HASH, TG_STRING_SESSION, TG_TARGET, WEBHOOK_TOKEN) ---

class ConfigResponse(BaseModel):
    """Current config for UI (all values for editing)."""
    tg_api_id: int
    tg_api_hash: str
    tg_string_session: str
    tg_target: str
    webhook_token: str


class ConfigUpdateRequest(BaseModel):
    """Update config from UI."""
    tg_api_id: Optional[int] = None
    tg_api_hash: Optional[str] = None
    tg_string_session: Optional[str] = None
    tg_target: Optional[str] = None
    webhook_token: Optional[str] = None


@app.get("/api/config", response_model=ConfigResponse)
async def get_app_config() -> ConfigResponse:
    """Get current service config (for UI editing)."""
    c = get_config()
    return ConfigResponse(
        tg_api_id=c.TG_API_ID,
        tg_api_hash=c.TG_API_HASH or "",
        tg_string_session=c.TG_STRING_SESSION or "",
        tg_target=c.TG_TARGET or "",
        webhook_token=c.WEBHOOK_TOKEN or "",
    )


@app.post("/api/config")
async def update_app_config(req: ConfigUpdateRequest) -> dict:
    """Update service config from UI and persist to file; restart Telegram client if needed."""
    global telegram_sender
    config = get_config()
    updates: dict = {}
    if req.tg_api_id is not None:
        updates["tg_api_id"] = req.tg_api_id
    if req.tg_api_hash is not None:
        updates["tg_api_hash"] = req.tg_api_hash
    if req.tg_string_session is not None:
        updates["tg_string_session"] = req.tg_string_session
    if req.tg_target is not None:
        updates["tg_target"] = req.tg_target
    if req.webhook_token is not None:
        updates["webhook_token"] = req.webhook_token
    if not updates:
        return {"ok": True}
    from app.config import update_config
    update_config(
        tg_api_id=req.tg_api_id,
        tg_api_hash=req.tg_api_hash,
        tg_string_session=req.tg_string_session,
        tg_target=req.tg_target,
        webhook_token=req.webhook_token,
    )
    config = get_config()
    # Restart Telegram client with new credentials
    if telegram_sender:
        await telegram_sender.stop()
        telegram_sender = None
    if config.is_telegram_configured():
        settings = get_settings()
        session_string = settings.get_current_session() or config.TG_STRING_SESSION
        target = settings.settings.target_chat or config.TG_TARGET
        telegram_sender = TelegramSender(
            api_id=config.TG_API_ID,
            api_hash=config.TG_API_HASH,
            string_session=session_string or "",
            target=target or "",
        )
        if session_string:
            try:
                await telegram_sender.start()
            except Exception as e:
                logging.getLogger(__name__).error("Failed to start Telegram client after config update: %s", e)
    return {"ok": True}


# --- Telegram Login (API ID + API Hash) ---

class AuthSendCodeRequest(BaseModel):
    """Request to send Telegram login code."""
    phone: str
    api_id: Optional[int] = None
    api_hash: Optional[str] = None


class AuthVerifyCodeRequest(BaseModel):
    """Request to submit verification code."""
    session_id: str
    code: str


class Auth2FARequest(BaseModel):
    """Request to submit 2FA password."""
    session_id: str
    password: str


@app.post("/api/auth/send-code")
async def auth_send_code(req: AuthSendCodeRequest) -> dict:
    """
    Send Telegram verification code to phone.
    Uses env TG_API_ID / TG_API_HASH if api_id/api_hash not provided.
    Returns { session_id, phone } or { error, retry_after? }.
    """
    api_id = req.api_id
    api_hash = req.api_hash
    if api_id is None or api_hash is None:
        config = get_config()
        api_id = config.TG_API_ID
        api_hash = config.TG_API_HASH
        if not api_id or not api_hash:
            raise HTTPException(
                status_code=400,
                detail="请在界面「服务配置」中填写 API ID 和 API Hash，或在请求中提供",
            )
    result = await do_start_login(phone=req.phone, api_id=api_id, api_hash=api_hash)
    if "error" in result:
        retry_after = result.get("retry_after")
        if retry_after and "flood_wait" in result.get("error", ""):
            raise HTTPException(
                status_code=429,
                detail=result.get("error", "Too many requests"),
                headers={"Retry-After": str(retry_after)},
            )
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.post("/api/auth/verify-code")
async def auth_verify_code(req: AuthVerifyCodeRequest) -> dict:
    """
    Submit verification code.
    Returns { session_string, phone, user_id? } or { needs_password, session_id } or { error }.
    """
    result = await do_verify_code(req.session_id, req.code)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    if result.get("needs_password"):
        return result
    # Success: optionally save session and return
    session_string = result.get("session_string")
    phone = result.get("phone", "")
    if session_string and phone:
        get_settings().add_session(phone, session_string)
    return result


@app.post("/api/auth/2fa")
async def auth_2fa(req: Auth2FARequest) -> dict:
    """
    Submit 2FA password. Returns { session_string, phone, user_id? } or { error }.
    On success, session is saved to settings.
    """
    result = await do_submit_2fa(req.session_id, req.password)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    session_string = result.get("session_string")
    phone = result.get("phone", "")
    if session_string and phone:
        get_settings().add_session(phone, session_string)
    return result


# --- Webhook ---

@app.post("/webhook/{token}", response_model=WebhookResponse)
async def webhook(token: str, request: Request) -> WebhookResponse:
    """
    Receive webhook from Canada-28 and push to Telegram.
    """
    config = get_config()
    settings = get_settings()
    logger = logging.getLogger(__name__)

    # Validate token (return 404 to not expose existence)
    if token != config.WEBHOOK_TOKEN:
        logger.warning("Invalid webhook token attempted")
        raise HTTPException(status_code=404, detail="Not Found")

    # Check content length
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > config.MAX_BODY_BYTES:
        logger.warning("Request body too large: %s bytes", content_length)
        raise HTTPException(status_code=413, detail="Payload too large")

    # Parse body
    try:
        body = await request.body()
        if len(body) > config.MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail="Payload too large")

        body_json = await request.json()
    except Exception as e:
        logger.error("Failed to parse request body: %s", e)
        raise HTTPException(status_code=400, detail="Invalid JSON") from e

    # Record log entry
    log_entry = {
        "timestamp": int(time.time()),
        "body": body_json,
        "status": "received",
        "error": None
    }
    recent_webhooks.appendleft(log_entry)

    # Validate payload
    try:
        payload = WebhookPayload.model_validate(body_json)
    except Exception as e:
        logger.error("Invalid payload structure: %s", e)
        log_entry["status"] = "invalid_payload"
        log_entry["error"] = str(e)
        raise HTTPException(status_code=422, detail=f"Invalid payload: {e}") from e

    # Check for duplicate
    if state_manager is None:
        raise HTTPException(status_code=503, detail="State manager not initialized")

    payload_hash = state_manager.compute_hash(body_json)

    if state_manager.is_duplicate(payload.issue, payload_hash):
        logger.info("Skipping duplicate issue=%s hash=%s", payload.issue, payload_hash[:16])
        log_entry["status"] = "duplicate"
        return WebhookResponse(ok=True, skipped=True, message="Duplicate payload")

    # Format message
    template = settings.settings.message_template
    message = format_telegram_message(payload.issue, payload.predictions, template)

    # Send to Telegram
    if telegram_sender is None:
        raise HTTPException(status_code=503, detail="Telegram client not initialized")

    result = await telegram_sender.send_message(message)

    if not result["success"]:
        error_msg = result["error"] or "Unknown error"
        retry_after = result.get("retry_after")

        logger.error("Failed to send message: %s, issue=%s", error_msg, payload.issue)
        log_entry["status"] = "failed"
        log_entry["error"] = error_msg

        if retry_after:
            # FloodWait - return 429
            response = JSONResponse(
                status_code=429,
                content={"ok": False, "error": error_msg},
                headers={"Retry-After": str(retry_after)},
            )
            return response  # type: ignore

        # Other errors - return 503
        raise HTTPException(status_code=503, detail=error_msg)

    # Record successful send
    state_manager.record(payload.issue, payload_hash)
    log_entry["status"] = "sent"
    logger.info("Successfully processed issue=%s", payload.issue)

    return WebhookResponse(ok=True, skipped=False, message="Message sent")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Global exception handler."""
    logger = logging.getLogger(__name__)
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"ok": False, "error": "Internal server error"},
    )


@app.get("/login")
async def login_page() -> FileResponse:
    """Serve Telegram login page."""
    path = Path(__file__).parent / "static" / "login.html"
    return FileResponse(path)


# Mount static files (Frontend)
app.mount("/", StaticFiles(directory="app/static", html=True), name="static")
