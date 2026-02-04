"""Persistent settings management."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional, Dict

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class SessionConfig(BaseModel):
    """Configuration for a specific Telegram session."""
    phone: str
    session_string: str
    created_at: Optional[str] = None


class AppSettings(BaseModel):
    """Application settings schema."""
    target_chat: str = Field(default="", description="Target Telegram chat ID or username")
    message_template: str = Field(
        default=(
            "🎲 **Canada-28 预测更新**\n"
            "📌 期号：**{issue}**\n\n"
            "{predictions}\n\n"
            "⏰ 更新时间：{time}"
        ),
        description="Message template string",
    )
    current_session_phone: Optional[str] = Field(default=None, description="Currently active session phone number")
    sessions: Dict[str, SessionConfig] = Field(default_factory=dict, description="Stored sessions keyed by phone")


class SettingsManager:
    """Manages persistent application settings."""

    def __init__(self, settings_path: str = "settings.json") -> None:
        self.settings_path = settings_path
        self.settings = AppSettings()
        self._load()

    def _load(self) -> None:
        """Load settings from file."""
        if os.path.exists(self.settings_path):
            try:
                with open(self.settings_path, encoding="utf-8") as f:
                    data = json.load(f)
                    self.settings = AppSettings.model_validate(data)
                logger.info("Loaded settings from %s", self.settings_path)
            except Exception as e:
                logger.error("Failed to load settings: %s", e)
                # Keep default settings
        else:
            logger.info("No settings file found at %s, using defaults", self.settings_path)

    def save(self) -> None:
        """Save current settings to file."""
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                f.write(self.settings.model_dump_json(indent=2))
            logger.info("Saved settings to %s", self.settings_path)
        except Exception as e:
            logger.error("Failed to save settings: %s", e)
            raise

    def update_target(self, target: str) -> None:
        """Update target chat."""
        self.settings.target_chat = target
        self.save()

    def update_template(self, template: str) -> None:
        """Update message template."""
        self.settings.message_template = template
        self.save()

    def add_session(self, phone: str, session_string: str) -> None:
        """Add or update a session."""
        self.settings.sessions[phone] = SessionConfig(
            phone=phone,
            session_string=session_string,
        )
        if not self.settings.current_session_phone:
            self.settings.current_session_phone = phone
        self.save()

    def switch_session(self, phone: str) -> str:
        """Switch active session. Returns the session string."""
        if phone not in self.settings.sessions:
            raise ValueError(f"Session {phone} not found")
        
        self.settings.current_session_phone = phone
        self.save()
        return self.settings.sessions[phone].session_string

    def get_current_session(self) -> Optional[str]:
        """Get current session string."""
        if not self.settings.current_session_phone:
            return None
        
        session = self.settings.sessions.get(self.settings.current_session_phone)
        return session.session_string if session else None

    def remove_session(self, phone: str) -> None:
        """Remove a session."""
        if phone in self.settings.sessions:
            del self.settings.sessions[phone]
            if self.settings.current_session_phone == phone:
                self.settings.current_session_phone = None
                # Pick another random one if available
                if self.settings.sessions:
                    self.settings.current_session_phone = next(iter(self.settings.sessions))
            self.save()

_settings_manager: Optional[SettingsManager] = None

def get_settings() -> SettingsManager:
    """Singleton accessor for settings manager."""
    global _settings_manager
    if _settings_manager is None:
        _settings_manager = SettingsManager()
    return _settings_manager
