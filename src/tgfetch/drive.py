from __future__ import annotations

import json
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .progress import show_progress


SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def _json_env_or_file(env_name: str, path_env_name: str) -> dict | None:
    raw = os.environ.get(env_name)
    if raw:
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"{env_name} must contain valid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise RuntimeError(f"{env_name} must contain a JSON object")
        return value
    path = os.environ.get(path_env_name)
    if path:
        try:
            value = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cannot read {path_env_name} file: {exc}") from exc
        if not isinstance(value, dict):
            raise RuntimeError(f"{path_env_name} file must contain a JSON object")
        return value
    return None


class DriveUploader:
    def __init__(self) -> None:
        client_config = _json_env_or_file("GOOGLE_OAUTH_CLIENT_JSON", "GOOGLE_OAUTH_CLIENT_FILE")
        if not client_config:
            raise RuntimeError(
                "Set GOOGLE_OAUTH_CLIENT_FILE to your Google OAuth desktop credentials JSON, "
                "or GOOGLE_OAUTH_CLIENT_JSON to its JSON contents."
            )

        token_path = Path(os.environ.get("GOOGLE_OAUTH_TOKEN_FILE", "~/.tgfetch/google-token.json")).expanduser()
        token_info = _json_env_or_file("GOOGLE_OAUTH_TOKEN_JSON", "GOOGLE_OAUTH_TOKEN_FILE")
        if token_info is None and token_path.exists():
            try:
                token_info = json.loads(token_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"Cannot read Google OAuth token file {token_path}: {exc}") from exc
        credentials = None
        if token_info:
            credentials = Credentials.from_authorized_user_info(token_info, SCOPES)
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            if not os.environ.get("GOOGLE_OAUTH_TOKEN_JSON"):
                token_path.parent.mkdir(parents=True, exist_ok=True)
                token_path.write_text(credentials.to_json(), encoding="utf-8")
        if not credentials or not credentials.valid:
            if not os.isatty(0):
                raise RuntimeError(
                    "Google Drive is not authorized. Run `tgfetch sync` locally once to complete OAuth, "
                    "then provide the generated token JSON to the worker."
                )
            flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            credentials = flow.run_local_server(port=0)
            token_path.parent.mkdir(parents=True, exist_ok=True)
            token_path.write_text(credentials.to_json(), encoding="utf-8")
        self.service = build("drive", "v3", credentials=credentials, cache_discovery=False)

    def _already_uploaded(self, dedupe_key: str) -> bool:
        escaped = dedupe_key.replace("\\", "\\\\").replace("'", "\\'")
        response = self.service.files().list(
            q=f"trashed = false and appProperties has {{ key='tgfetchKey' and value='{escaped}' }}",
            spaces="drive",
            pageSize=1,
            fields="files(id)",
        ).execute()
        return bool(response.get("files"))

    def upload(self, local_path: str, *, name: str, folder_id: str | None, dedupe_key: str) -> str:
        path = Path(local_path)
        if not path.is_file():
            raise RuntimeError(f"Downloaded file is missing: {path}")
        if self._already_uploaded(dedupe_key):
            return "already present"

        metadata: dict = {"name": name, "appProperties": {"tgfetchKey": dedupe_key}}
        if folder_id:
            metadata["parents"] = [folder_id]
        media = MediaFileUpload(str(path), resumable=True)
        request = self.service.files().create(
            body=metadata,
            media_body=media,
            fields="id,name,size",
        )
        total = path.stat().st_size
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status is not None:
                show_progress("Drive", int(status.progress() * total), total)
        show_progress("Drive", total, total, done=True)
        return "uploaded"
