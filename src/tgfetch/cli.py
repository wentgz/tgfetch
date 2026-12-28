from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import json
import tempfile
from datetime import timezone
from pathlib import Path
from telethon import TelegramClient, utils
from telethon.errors import SessionPasswordNeededError

from .drive import DriveUploader
from .progress import show_progress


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
    if not sys.stdin.isatty():
        raise SystemExit("Telegram session is not authorized. Run `tgfetch channels` locally once to sign in, then provide the saved session to the worker.")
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


def read_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read checkpoint {path}: {exc}")


def write_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


async def command_sync(c: TelegramClient, args) -> None:
    entity = await channel_entity(c, args.channel)
    channel_id = str(utils.get_peer_id(entity))
    state_path = Path(args.state).expanduser()
    state = read_state(state_path)
    channel_state = state.get(channel_id, {})
    last_id = int(channel_state.get("last_message_id", 0))
    messages = []
    async for message in c.iter_messages(entity, limit=args.limit):
        if message.id > last_id:
            messages.append(message)
    messages.sort(key=lambda message: message.id)

    uploader = DriveUploader()
    folder_id = args.drive_folder_id
    if args.drive_folder:
        folder_id = uploader.get_or_create_folder(args.drive_folder)
    uploaded = 0
    processed = 0
    with tempfile.TemporaryDirectory(prefix="tgfetch-") as staging:
        for message in messages:
            if message.media:
                name = nice_name(message)
                target = Path(staging) / f"{message.id}-{name}"
                print(f"Downloading Telegram message {message.id}: {name}")

                def download_progress(current: int, total: int) -> None:
                    show_progress("Telegram", current, total, done=total > 0 and current >= total)

                downloaded = await c.download_media(
                    message,
                    file=str(target),
                    progress_callback=download_progress,
                )
                if not downloaded:
                    raise RuntimeError(f"Telegram did not return a local file for message {message.id}")
                result = uploader.upload(
                    str(downloaded),
                    name=name,
                    folder_id=folder_id,
                    dedupe_key=f"{channel_id}:{message.id}",
                )
                print(f"Drive {result}: {name}")
                if result == "uploaded":
                    uploaded += 1
            last_id = message.id
            channel_state["last_message_id"] = last_id
            state[channel_id] = channel_state
            write_state(state_path, state)
            processed += 1
    print(f"Processed {processed} new messages; uploaded {uploaded} files. Checkpoint: {state_path}")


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
        elif args.command == "sync":
            await command_sync(c, args)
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
    sync = sub.add_parser("sync", help="upload new channel media to Google Drive")
    sync.add_argument("channel", help="@username or numeric channel ID")
    sync.add_argument("--limit", type=int, default=500, help="messages to scan per run (default: 500)")
    folder_group = sync.add_mutually_exclusive_group()
    folder_group.add_argument("--drive-folder-id", help="upload to an existing Drive folder by ID")
    folder_group.add_argument(
        "--drive-folder",
        help="Drive folder path; create missing folders automatically (for example: Books/Technology)",
    )
    sync.add_argument("--state", default="~/.tgfetch/state.json", help="checkpoint JSON path")
    return p


def main() -> None:
    args = parser().parse_args()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\nStopped.")
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
