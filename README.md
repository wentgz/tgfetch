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
- `download` stores files locally. `sync` uploads new media to Drive and removes its temporary local copy after upload.
- `sync` downloads new media into a temporary local directory, uploads it to Drive, then removes the temporary copy. Its checkpoint is stored at `~/.tgfetch/state.json` by default.
- Be mindful of copyright, the channel's terms, and Telegram's terms. Prefer public-domain, openly licensed, or explicitly authorized material.
- Avoid putting API credentials or the `.session` file in Git. The tool does not store your password; Telegram's login session is stored locally.

## Sync new media to Google Drive

The `sync` command needs a Google OAuth **Desktop app** client JSON. Enable the Google Drive API in the same Google Cloud project. Keep the downloaded OAuth client JSON private. During sync, the CLI shows byte counts and percentage progress for Telegram downloads and Drive uploads.

```bash
export GOOGLE_OAUTH_CLIENT_FILE="$HOME/path/to/google-oauth-client.json"
tgfetch sync @channelname --limit 500
```

The first sync opens a browser for Google authorization. It saves the refreshable OAuth token to `~/.tgfetch/google-token.json`. Telegram login still uses the existing `~/.tgfetch/session` session. Use a test channel or a channel containing files you are allowed to download and keep.

To upload into a specific Drive folder, pass its ID:

```bash
tgfetch sync @channelname --drive-folder-id 'YOUR_FOLDER_ID' --limit 500
```

For a first smoke test, omit the folder ID and confirm the file appears in My Drive. The OAuth `drive.file` scope may not grant access to an existing folder unless it has been made available to the app; if the folder upload is denied, test at the Drive root or use a folder-selection flow.

`--limit` is the number of recent Telegram messages scanned per run, not the number of files. The first sync processes media within that window. Later runs process messages newer than the saved checkpoint. Set the limit high enough to cover all messages posted between runs. To intentionally rescan from the beginning, remove the channel entry from the checkpoint file or use a fresh `--state` path. Drive app properties also act as a duplicate check if a run succeeds in uploading but stops before saving its checkpoint.

### GitHub Actions secrets

The included `.github/workflows/sync-drive.yml` runs daily at 02:17 UTC and can also be started manually. Before enabling it, complete Telegram and Google sign-in locally, then add these repository secrets: `TG_API_ID`, `TG_API_HASH`, `GOOGLE_OAUTH_CLIENT_JSON` (the complete client JSON), `GOOGLE_OAUTH_TOKEN_JSON` (the complete generated token JSON), and `TGFETCH_SESSION_B64` (base64 of the Telethon `.session` file). Add a repository variable named `TGFETCH_CHANNEL` containing the channel username or numeric ID.

On Linux or WSL, create the session secret value with:

```bash
base64 -w0 ~/.tgfetch/session.session
```

The workflow restores the session to `~/.tgfetch/session.session` and uses GitHub Actions cache for the checkpoint. Keep this repository private because the session and OAuth tokens grant account access. If you want to target a Drive folder, add `--drive-folder-id` to the workflow command after confirming that the OAuth app can access that folder. The workflow scans the most recent 1000 messages per run; increase `TGFETCH_LIMIT` if more than that could arrive between runs.
