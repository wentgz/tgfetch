from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from datetime import timezone
from pathlib import Path
from telethon import TelegramClient, utils
from telethon.errors import SessionPasswordNeededError


SESSION = Path(os.environ.get("TGFETCH_SESSION", "~/.tgfetch/session")).expanduser()


def credentials() -> tuple[int, str]:
    try:
        api_id = int(os.environ["TG_API_ID"])
        api_hash = os.environ["TG_API_HASH"]
    except (KeyError, ValueError):
        raise SystemExit("Set TG_API_ID and TG_API_HASH first (from my.telegram.org).")
    return api_id, api_hash


def client() -> TelegramClient:
    api_id, api_hash = credentials()
    SESSION.parent.mkdir(parents=True, exist_ok=True)
    return TelegramClient(str(SESSION), api_id, api_hash)


async def ensure_login(c: TelegramClient) -> None:
    await c.connect()
    if await c.is_user_authorized():
        return
    phone = input("Phone number (with country code): ").strip()
    await c.send_code_request(phone)
    code = input("Telegram login code: ").strip()
    try:
        await c.sign_in(phone=phone, code=code)
    except SessionPasswordNeededError:
        await c.sign_in(password=input("Two-step verification password: "))
    print(f"Session saved to {SESSION}")


async def channel_entity(c: TelegramClient, channel: str):
    try:
        reference = int(channel) if channel.lstrip("-").isdigit() else channel
        return await c.get_entity(reference)
    except (ValueError, TypeError) as exc:
        raise SystemExit(f"Cannot find channel {channel!r}; use its @username or numeric ID.\n{exc}")


def nice_name(message) -> str:
    name = getattr(getattr(message, "file", None), "name", None)
    if name:
        name = Path(name).name
    else:
        ext = getattr(getattr(message, "file", None), "ext", None) or ".bin"
        name = f"telegram-{message.id}{ext}"
    name = re.sub(r"[^\w.() -]", "_", name, flags=re.UNICODE).strip(" .")
    return name or f"telegram-{message.id}.bin"


async def command_channels(c: TelegramClient, args) -> None:
    async for dialog in c.iter_dialogs():
        entity = dialog.entity
        if getattr(entity, "broadcast", False) or getattr(entity, "megagroup", False):
            username = f"@{entity.username}" if getattr(entity, "username", None) else "(private)"
            print(f"{utils.get_peer_id(entity)}\t{username}\t{dialog.name}")


async def matching_files(c: TelegramClient, channel: str, limit: int, query: str | None, sort: str):
    entity = await channel_entity(c, channel)
    rows = []
    async for message in c.iter_messages(entity, limit=limit):
        if not message.media:
            continue
        name = nice_name(message)
        if query and query.casefold() not in (name + " " + (message.message or "")).casefold():
            continue
        size = getattr(getattr(message, "file", None), "size", None)
        size_text = f"{size / 1024 / 1024:.1f} MiB" if size is not None else "?"
        caption = " ".join((message.message or "").split())
        timestamp = message.date.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        rows.append((message, f"{timestamp}\t{message.id}\t{size_text}\t{name}" + (f"\t{caption[:100]}" if caption else "")))
    if sort == "oldest":
        rows.reverse()
    for _, row in rows:
        print(row)
    if not rows:
        print("No matching media found in the scanned messages.")


async def command_files(c: TelegramClient, args) -> None:
    await matching_files(c, args.channel, args.limit, args.search, args.sort)


async def command_download(c: TelegramClient, args) -> None:
    entity = await channel_entity(c, args.channel)
    wanted = set(args.ids or [])
    directory = Path(args.output).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    found = set()
    async for message in c.iter_messages(entity, limit=args.limit):
        if not message.media or (wanted and message.id not in wanted):
            continue
        found.add(message.id)
        target = directory / nice_name(message)
        print(f"Downloading message {message.id}: {target}")
        await c.download_media(message, file=str(target))
        if wanted and found >= wanted:
            break
    missing = wanted - found
    if missing:
        print("Not found in scanned messages: " + ", ".join(map(str, sorted(missing))), file=sys.stderr)
    if not found:
        print("No files downloaded. Try a larger --limit or run `tgfetch files` first.")


async def run(args) -> None:
    c = client()
    try:
        await ensure_login(c)
        if args.command == "channels":
            await command_channels(c, args)
        elif args.command == "files":
            await command_files(c, args)
        elif args.command == "download":
            await command_download(c, args)
    finally:
        await c.disconnect()


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tgfetch", description="List and download Telegram channel media.")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("channels", help="list channels and groups visible to your account")
    files = sub.add_parser("files", help="list media messages in a channel")
    files.add_argument("channel", help="@username or numeric channel ID from `channels`")
    files.add_argument("--limit", type=int, default=500, help="messages to scan (default: 500)")
    files.add_argument("--search", help="filter by filename or caption text")
    files.add_argument("--sort", choices=("newest", "oldest"), default="newest", help="order results by post time (default: newest)")
    dl = sub.add_parser("download", help="download media from a channel")
    dl.add_argument("channel", help="@username or numeric channel ID")
    dl.add_argument("--ids", type=int, nargs="+", help="specific message IDs; omit to download all media in scan")
    dl.add_argument("--limit", type=int, default=500, help="messages to scan (default: 500)")
    dl.add_argument("--output", default="./downloads", help="destination directory (default: ./downloads)")
    return p


def main() -> None:
    args = parser().parse_args()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
