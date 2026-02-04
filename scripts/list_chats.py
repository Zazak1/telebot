#!/usr/bin/env python3
"""
List all Telegram chats/dialogs and their IDs.

Usage:
    python scripts/list_chats.py

Environment variables required:
    TG_API_ID
    TG_API_HASH
    TG_STRING_SESSION

This script will print all chats you have access to, including:
    - Private chats
    - Groups
    - Channels (supergroups)

Use the printed ID as TG_TARGET in your .env file.
For channels/supergroups, the ID will be in format -100XXXXXXXXXX.
"""

import asyncio
import os
import sys

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import Channel, Chat, User


async def main() -> None:
    api_id = os.getenv("TG_API_ID")
    api_hash = os.getenv("TG_API_HASH")
    string_session = os.getenv("TG_STRING_SESSION")

    if not all([api_id, api_hash, string_session]):
        print("Error: Missing environment variables")
        print("Required: TG_API_ID, TG_API_HASH, TG_STRING_SESSION")
        print()
        print("Example:")
        print("  export TG_API_ID=12345678")
        print("  export TG_API_HASH=abcdef1234567890")
        print("  export TG_STRING_SESSION=1BVtsOH...")
        print("  python scripts/list_chats.py")
        sys.exit(1)

    print("Connecting to Telegram...")
    print()

    async with TelegramClient(
        StringSession(string_session), int(api_id), api_hash
    ) as client:
        print("=" * 80)
        print(f"{'Type':<12} {'ID':<20} {'Title/Name':<40}")
        print("=" * 80)

        async for dialog in client.iter_dialogs():
            entity = dialog.entity

            if isinstance(entity, User):
                entity_type = "User"
                name = f"{entity.first_name or ''} {entity.last_name or ''}".strip()
                if entity.username:
                    name += f" (@{entity.username})"
                # User IDs are just the number
                entity_id = str(entity.id)

            elif isinstance(entity, Channel):
                if entity.megagroup:
                    entity_type = "Supergroup"
                else:
                    entity_type = "Channel"
                name = entity.title
                if entity.username:
                    name += f" (@{entity.username})"
                # Channels/Supergroups have -100 prefix
                entity_id = f"-100{entity.id}"

            elif isinstance(entity, Chat):
                entity_type = "Group"
                name = entity.title
                # Regular groups have negative IDs
                entity_id = str(-entity.id)

            else:
                entity_type = "Unknown"
                name = str(entity)
                entity_id = str(getattr(entity, "id", "?"))

            # Truncate long names
            if len(name) > 38:
                name = name[:35] + "..."

            print(f"{entity_type:<12} {entity_id:<20} {name:<40}")

        print("=" * 80)
        print()
        print("Use the ID column value as TG_TARGET in your .env file.")
        print("For channels/supergroups, use the full ID including the -100 prefix.")
        print("For usernames, you can also use @username format.")


if __name__ == "__main__":
    asyncio.run(main())
