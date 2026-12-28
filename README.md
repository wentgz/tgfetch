# tgchannel-fetcher

A small Python CLI for listing Telegram channels, finding media posts, and downloading files from channels your Telegram account can access. The `sync` command can upload new media to your Google Drive. Use it only for files you are allowed to download and keep.

## Requirements

- Python 3.10 or newer
- Telegram API credentials from [my.telegram.org](https://my.telegram.org)
- A Google Cloud project with the Google Drive API enabled (needed for Drive sync)

## Install

```bash
cd tgfetch-main
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -e .
export TG_API_ID='your_api_id'
export TG_API_HASH='your_api_hash'
```

The first Telegram command prompts for your phone number, login code, and (if enabled) two-step verification password. Telethon saves a local session under `~/.tgfetch/`. Treat that session like a password; do not commit or share it.

## Commands

```bash
tgfetch channels
tgfetch files @channelname --limit 1000
tgfetch files @channelname --sort oldest --limit 1000
tgfetch files @channelname --search "linux"
tgfetch download @channelname --ids 123 456 --output ./books
tgfetch download @channelname --limit 1000 --output ./books
```

`files` prints the UTC post time, message ID, approximate size, filename, and caption. Results are newest first by default. `download` without `--ids` downloads all media found in the most recent `--limit` messages. Private channels can be addressed by the numeric ID printed by `tgfetch channels`.

## Set up Google Drive access

1. In [Google Cloud Console](https://console.cloud.google.com/), select the project that will own the OAuth client.
2. Open **APIs & Services → Library**, find **Google Drive API**, and click **Enable**.
3. Open **Google Auth Platform → Audience**. If the app is in **Testing**, add the Google account you will use for Drive under **Test users** and save.
4. Open **Google Auth Platform → Clients** (or **APIs & Services → Credentials**), create an OAuth client with type **Desktop app**, then download its JSON file. Keep that file private.
5. In WSL, point the tool at the downloaded file:

   ```bash
   export GOOGLE_OAUTH_CLIENT_FILE="$HOME/path/to/google-oauth-client.json"
   ```

The first `sync` opens a Google authorization page. In WSL, install `wslu` and set `BROWSER=wslview` to open it in your Windows browser:

```bash
sudo apt install wslu
export BROWSER=wslview
```

Keep the `tgfetch sync` command running while you sign in and grant access in the browser. The tool saves the refreshable OAuth token to `~/.tgfetch/google-token.json`. If the app remains in Google OAuth **Testing** mode, Google may expire its authorization after seven days; authorize it again if that happens.

## Sync new media to Drive

```bash
tgfetch sync @channelname --limit 20 --state ~/.tgfetch/test-state.json
```

Use a real channel username or the numeric ID from `tgfetch channels`; `@channelname` is an example. The command scans the newest messages, downloads new media to a temporary directory, and uploads each file to Drive. It prints progress bars for Telegram downloads and Drive uploads, then removes the temporary local files. By default, files go to the root of My Drive.

To upload into a folder by name, pass a folder path. Missing folders are created automatically, including parent folders in a nested path:

```bash
tgfetch sync @channelname --drive-folder 'Books/Technology' --limit 20
```

The command reuses a matching folder when it can see it. To target a specific existing folder, pass its ID:

```bash
tgfetch sync @channelname --drive-folder-id 'YOUR_FOLDER_ID' --limit 20
```

Google's `drive.file` OAuth scope only exposes files created by this app or explicitly made accessible to it. If an existing folder is not visible under that scope, the tool cannot find or reuse it and may create a same-named folder; use `--drive-folder-id` for an accessible folder.

The checkpoint defaults to `~/.tgfetch/state.json`. The first run processes media among the newest messages in the scan window; later runs process messages newer than the saved checkpoint. `--limit` is the number of messages scanned, not the number of files. Set it high enough to cover all messages posted between runs. Drive app properties provide a second duplicate check if upload succeeds but checkpoint writing is interrupted.

## GitHub Actions

The included `.github/workflows/sync-drive.yml` runs daily at 02:17 UTC and can also be started manually. Complete Telegram and Google sign-in locally first. Add these **repository secrets**:

- `TG_API_ID`
- `TG_API_HASH`
- `GOOGLE_OAUTH_CLIENT_JSON` — full contents of the downloaded OAuth client JSON
- `GOOGLE_OAUTH_TOKEN_JSON` — full contents of `~/.tgfetch/google-token.json`
- `TGFETCH_SESSION_B64` — base64 contents of the Telethon `.session` file

Add a repository **variable** named `TGFETCH_CHANNEL` with the channel username or numeric ID. The workflow scans the newest 1000 messages; increase `TGFETCH_LIMIT` in the workflow if needed. It stores the checkpoint in GitHub Actions cache between runs.

On Linux or WSL, create the session secret value with:

```bash
base64 -w0 ~/.tgfetch/session.session
```

Keep the repository private because the Telegram session and Google OAuth token grant account access. Do not put credentials, tokens, or session files in Git.

## Notes

- This uses a Telegram user session via Telethon, not a bot token. It can see only chats that the logged-in account can access.
- `download` saves files locally; `sync` uploads files to Drive.
- Respect copyright, channel rules, and Telegram's terms. Use files you are allowed to download and keep.
