# tgchannel-fetcher

A small Python CLI for listing Telegram channels, finding media posts, and downloading files from channels your Telegram account can access. Use it only for files you are allowed to download and keep; it does not publish or redistribute anything.

## Install

Requires Python 3.10+ and Telegram API credentials from [my.telegram.org](https://my.telegram.org).

```bash
cd tgchannel-fetcher
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -e .
export TG_API_ID='your_api_id'
export TG_API_HASH='your_api_hash'
```

The first command prompts for your phone number, Telegram login code, and (if enabled) two-step verification password. A local session is saved under `~/.tgfetch/`; treat that directory like a password and do not commit or share it.

## Commands

```bash
tgfetch channels
tgfetch files @channelname --limit 1000
tgfetch files @channelname --sort oldest --limit 1000
tgfetch files @channelname --search "linux"
tgfetch download @channelname --ids 123 456 --output ./books
tgfetch download @channelname --limit 1000 --output ./books
```

`files` prints the UTC post time, message ID, approximate size, filename, and caption. Results are newest first by default; use `--sort oldest` to reverse the order within the messages scanned. `download` without `--ids` downloads all media found in the most recent `--limit` messages. Use `files` first to inspect results. Private channels can be addressed by the numeric ID printed by `channels`.

## Notes

- This uses a Telegram user session via Telethon, not a bot token. It can only see chats that the logged-in account can access.
- Files are stored locally; no cloud upload or reposting is performed.
- Be mindful of copyright, the channel's terms, and Telegram's terms. Prefer public-domain, openly licensed, or explicitly authorized material.
- Avoid putting API credentials or the `.session` file in Git. The tool does not store your password; Telegram's login session is stored locally.
