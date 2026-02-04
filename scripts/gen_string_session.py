#!/usr/bin/env python3
"""
Generate a Telegram StringSession for use with Telethon.

Usage:
    python scripts/gen_string_session.py

You will be prompted for:
    - API ID (from https://my.telegram.org)
    - API Hash (from https://my.telegram.org)
    - Phone number
    - Verification code (sent to your Telegram)
    - 2FA password (if enabled)

The generated StringSession will be printed to stdout.
Copy this value and set it as TG_STRING_SESSION in your .env file.
"""

import asyncio
import sys

from telethon import TelegramClient
from telethon.sessions import StringSession


async def main() -> None:
    print("=" * 60)
    print("Telegram StringSession Generator")
    print("=" * 60)
    print()
    print("Get your API credentials from: https://my.telegram.org")
    print()

    try:
        api_id = int(input("Enter your API ID: ").strip())
    except ValueError:
        print("Error: API ID must be a number")
        sys.exit(1)

    api_hash = input("Enter your API Hash: ").strip()
    if not api_hash:
        print("Error: API Hash cannot be empty")
        sys.exit(1)

    print()
    print("Connecting to Telegram...")

    async with TelegramClient(StringSession(), api_id, api_hash) as client:
        print()
        print("=" * 60)
        print("SUCCESS! Your StringSession is:")
        print("=" * 60)
        print()
        print(client.session.save())
        print()
        print("=" * 60)
        print("IMPORTANT: Keep this session string secret!")
        print("Anyone with this string can access your Telegram account.")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
