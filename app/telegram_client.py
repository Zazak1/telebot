"""Telegram client using Telethon with StringSession."""

from __future__ import annotations

import logging
from typing import Optional, Union

from telethon import TelegramClient
from telethon.errors import ChannelPrivateError, ChatWriteForbiddenError, FloodWaitError
from telethon.sessions import StringSession
from telethon.tl.types import InputPeerChannel, InputPeerChat, InputPeerUser

logger = logging.getLogger(__name__)


class TelegramSender:
    """Manages Telegram client and message sending."""

    def __init__(self, api_id: int, api_hash: str, string_session: str, target: str) -> None:
        self.api_id = api_id
        self.api_hash = api_hash
        self.string_session = string_session
        self.target = target

        self._client: Optional[TelegramClient] = None
        self._target_entity: Optional[Union[InputPeerChannel, InputPeerChat, InputPeerUser]] = None

    async def start(self) -> None:
        """Initialize and start the Telegram client."""
        logger.info("Starting Telegram client...")
        self._client = TelegramClient(
            StringSession(self.string_session),
            self.api_id,
            self.api_hash,
        )
        await self._client.start()
        logger.info("Telegram client started successfully")

        # Resolve and cache target entity
        await self._resolve_target()

    async def _resolve_target(self) -> None:
        """Resolve and cache the target entity."""
        if not self._client:
            raise RuntimeError("Telegram client not initialized")

        try:
            self._target_entity = await self._client.get_input_entity(self.target)
            logger.info("Resolved target entity: %s", self.target)
        except Exception as e:
            logger.error("Failed to resolve target %s: %s", self.target, e)
            raise

    async def stop(self) -> None:
        """Disconnect the Telegram client."""
        if self._client:
            await self._client.disconnect()
            logger.info("Telegram client disconnected")

    async def update_credentials(self, string_session: str, target: str) -> None:
        """Update credentials and restart client."""
        logger.info("Updating Telegram credentials...")
        await self.stop()
        self.string_session = string_session
        self.target = target
        await self.start()

    async def get_dialogs(self, limit: int = 20) -> list[dict[str, Union[str, int]]]:
        """Get list of available dialogs (groups/channels)."""
        if not self._client:
            return []
        
        dialogs = []
        try:
            async for dialog in self._client.iter_dialogs(limit=limit):
                dialogs.append({
                    "id": dialog.id,
                    "name": dialog.name,
                    "type": "channel" if dialog.is_channel else "group" if dialog.is_group else "user",
                })
        except Exception as e:
            logger.error("Failed to fetch dialogs: %s", e)
            
        return dialogs

    async def send_message(self, message: str) -> dict:
        """
        Send a message to the target.

        Returns:
            dict with keys:
                - success: bool
                - error: Optional[str]
                - retry_after: Optional[int] (seconds, if FloodWait)
        """
        if not self._client:
             return {"success": False, "error": "Client not initialized", "retry_after": None}
             
        # Resolve target if needed (e.g. if it wasn't resolved at start or changed)
        if not self._target_entity:
            try:
                await self._resolve_target()
            except Exception as e:
                return {"success": False, "error": f"Target resolution failed: {e}", "retry_after": None}

        try:
            await self._client.send_message(
                self._target_entity,
                message,
                parse_mode="md",
            )
            logger.info("Message sent successfully to %s", self.target)
            return {"success": True, "error": None, "retry_after": None}

        except FloodWaitError as e:
            logger.warning("FloodWait error: must wait %d seconds", e.seconds)
            return {"success": False, "error": f"FloodWait: {e.seconds}s", "retry_after": e.seconds}

        except ChatWriteForbiddenError:
            logger.error("Write forbidden in chat %s", self.target)
            return {"success": False, "error": "Chat write forbidden", "retry_after": None}

        except ChannelPrivateError:
            logger.error("Channel %s is private or inaccessible", self.target)
            return {"success": False, "error": "Channel private or inaccessible", "retry_after": None}

        except Exception as e:
            logger.exception("Failed to send message: %s", e)
            return {"success": False, "error": str(e), "retry_after": None}

    @property
    def is_connected(self) -> bool:
        """Check if client is connected."""
        return self._client is not None and self._client.is_connected()
