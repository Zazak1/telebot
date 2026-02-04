"""Configuration - from environment variables and/or config file (UI-saved)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional

# Config file path: project root / config.json
def _config_file_path() -> Path:
    return Path(__file__).resolve().parent.parent / "config.json"


def _load_from_file() -> dict[str, Any]:
    """Load config from JSON file. Returns empty dict if missing or invalid."""
    path = _config_file_path()
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _save_to_file(data: dict[str, Any]) -> None:
    """Write config to JSON file."""
    path = _config_file_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _int_or_zero(v: Any) -> int:
    if v is None or v == "":
        return 0
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _str_or_empty(v: Any) -> str:
    if v is None:
        return ""
    return str(v).strip()


class Config:
    """Application configuration: env first, then config file, then defaults."""

    TG_API_ID: int
    TG_API_HASH: str
    TG_STRING_SESSION: str
    TG_TARGET: str
    WEBHOOK_TOKEN: str
    STATE_PATH: str
    LOG_LEVEL: str
    MAX_BODY_BYTES: int

    def __init__(self) -> None:
        file_cfg = _load_from_file()

        def get(key: str, env_key: str, default: Any, coerce: Any = None) -> Any:
            v = os.getenv(env_key)
            if v is not None and v != "":
                raw = v
            else:
                raw = file_cfg.get(key, default)
            if coerce is not None:
                return coerce(raw)
            return raw

        self.TG_API_ID = get("tg_api_id", "TG_API_ID", 0, _int_or_zero)
        self.TG_API_HASH = get("tg_api_hash", "TG_API_HASH", "", _str_or_empty)
        self.TG_STRING_SESSION = get("tg_string_session", "TG_STRING_SESSION", "", _str_or_empty)
        self.TG_TARGET = get("tg_target", "TG_TARGET", "", _str_or_empty)
        self.WEBHOOK_TOKEN = get("webhook_token", "WEBHOOK_TOKEN", "", _str_or_empty)

        self.STATE_PATH = get("state_path", "STATE_PATH", "./state.json", _str_or_empty) or "./state.json"
        self.LOG_LEVEL = get("log_level", "LOG_LEVEL", "INFO", _str_or_empty) or "INFO"
        self.MAX_BODY_BYTES = get("max_body_bytes", "MAX_BODY_BYTES", "200000", lambda x: max(0, _int_or_zero(x) or 200000))

    def is_telegram_configured(self) -> bool:
        """True if API ID and Hash are set (enough to use Telegram / login)."""
        return bool(self.TG_API_ID and self.TG_API_HASH)

    def is_webhook_configured(self) -> bool:
        """True if webhook token is set."""
        return bool(self.WEBHOOK_TOKEN)


_config: Optional[Config] = None


def get_config() -> Config:
    """Get singleton config instance (loads from env + file on first call)."""
    global _config
    if _config is None:
        _config = Config()
    return _config


def update_config(
    tg_api_id: Optional[int] = None,
    tg_api_hash: Optional[str] = None,
    tg_string_session: Optional[str] = None,
    tg_target: Optional[str] = None,
    webhook_token: Optional[str] = None,
) -> None:
    """
    Update config in memory and persist to file.
    None or empty values are stored as default (0 or "").
    """
    global _config
    file_cfg = _load_from_file()
    file_cfg["tg_api_id"] = _int_or_zero(tg_api_id)
    file_cfg["tg_api_hash"] = _str_or_empty(tg_api_hash)
    file_cfg["tg_string_session"] = _str_or_empty(tg_string_session)
    file_cfg["tg_target"] = _str_or_empty(tg_target)
    file_cfg["webhook_token"] = _str_or_empty(webhook_token)
    _save_to_file(file_cfg)
    _config = None
    _config = Config()


def reset_config() -> None:
    """Reset config for testing purposes."""
    global _config
    _config = None
