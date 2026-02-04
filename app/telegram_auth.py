"""Telegram login flow: send code, verify code, 2FA. Holds pending clients in memory."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

logger = logging.getLogger(__name__)

# Pending login TTL (seconds); entries older than this are removed
PENDING_TTL = 600


@dataclass
class PendingLogin:
    """One in-progress Telegram login."""

    client: TelegramClient
    phone: str
    created_at: float = field(default_factory=time.time)


_pending: dict[str, PendingLogin] = {}


async def _cleanup_stale() -> None:
    """Remove pending logins older than PENDING_TTL."""
    now = time.time()
    to_remove = [sid for sid, p in _pending.items() if now - p.created_at > PENDING_TTL]
    for sid in to_remove:
        p = _pending.pop(sid, None)
        if p and p.client.is_connected():
            try:
                await p.client.disconnect()
            except Exception as e:
                logger.warning("Cleanup pending %s: %s", sid[:8], e)


async def start_login(
    phone: str,
    api_id: int,
    api_hash: str,
) -> dict:
    """
    Send verification code to phone. Returns session_id for verify step.
    Raises HTTP-friendly dict with 'error' key on failure.
    """
    await _cleanup_stale()
    phone = phone.strip()
    if not phone:
        return {"error": "phone_required"}
    if not api_id or not api_hash:
        return {"error": "api_credentials_required"}

    client = TelegramClient(
        StringSession(),
        int(api_id),
        api_hash.strip(),
    )
    try:
        await client.connect()
        if not await client.is_user_authorized():
            await client.send_code_request(phone)
        else:
            await client.disconnect()
            return {"error": "already_authorized"}
    except FloodWaitError as e:
        await client.disconnect()
        return {"error": f"flood_wait", "retry_after": e.seconds}
    except Exception as e:
        logger.exception("Send code failed: %s", e)
        if client.is_connected():
            await client.disconnect()
        return {"error": str(e)}

    session_id = str(uuid.uuid4())
    _pending[session_id] = PendingLogin(client=client, phone=phone)
    return {"session_id": session_id, "phone": phone}


async def verify_code(
    session_id: str,
    code: str,
) -> dict:
    """
    Submit verification code. Returns session_string and phone on success.
    On 2FA required, returns needs_password: true (keep session_id for 2fa step).
    """
    await _cleanup_stale()
    p = _pending.get(session_id)
    if not p:
        return {"error": "session_expired_or_invalid"}

    code = (code or "").strip()
    if not code:
        return {"error": "code_required"}

    try:
        await p.client.sign_in(p.phone, code=code)
        me = await p.client.get_me()
        session_string = p.client.session.save()
        await p.client.disconnect()
        _pending.pop(session_id, None)
        phone_display = p.phone
        if me and me.phone:
            phone_display = me.phone
        return {
            "session_string": session_string,
            "phone": phone_display,
            "user_id": me.id if me else None,
        }
    except SessionPasswordNeededError:
        return {"needs_password": True, "session_id": session_id}
    except PhoneCodeInvalidError:
        return {"error": "invalid_code"}
    except PhoneCodeExpiredError:
        p2 = _pending.pop(session_id, None)
        if p2 and p2.client.is_connected():
            await p2.client.disconnect()
        return {"error": "code_expired"}
    except FloodWaitError as e:
        return {"error": "flood_wait", "retry_after": e.seconds}
    except Exception as e:
        logger.exception("Verify code failed: %s", e)
        return {"error": str(e)}


async def submit_2fa(session_id: str, password: str) -> dict:
    """
    Submit 2FA password. Returns session_string and phone on success.
    """
    await _cleanup_stale()
    p = _pending.get(session_id)
    if not p:
        return {"error": "session_expired_or_invalid"}

    password = (password or "").strip()
    if not password:
        return {"error": "password_required"}

    try:
        await p.client.sign_in(password=password)
        me = await p.client.get_me()
        session_string = p.client.session.save()
        await p.client.disconnect()
        _pending.pop(session_id, None)
        phone_display = p.phone
        if me and me.phone:
            phone_display = me.phone
        return {
            "session_string": session_string,
            "phone": phone_display,
            "user_id": me.id if me else None,
        }
    except Exception as e:
        logger.exception("2FA failed: %s", e)
        return {"error": str(e)}
