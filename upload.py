"""YouTube upload logic."""

import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
SKILL_DIR = Path(__file__).parent


def _token_path(channel_alias: str) -> Path:
    return SKILL_DIR / f"token_{channel_alias}.json"


def get_credentials(channel_alias: str, credentials_path: Path) -> Credentials:
    """Load, refresh, or obtain new OAuth2 credentials for the given channel alias."""
    token_path = _token_path(channel_alias)
    creds = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        print(f"[{channel_alias}] Refreshing access token...", file=sys.stderr)
        creds.refresh(Request())
        token_path.write_text(creds.to_json())
        return creds

    if not credentials_path.exists():
        raise FileNotFoundError(
            f"credentials.json not found at {credentials_path}. "
            "Download it from Google Cloud Console and set YOUTUBE_CREDENTIALS_PATH."
        )

    print(
        f"[{channel_alias}] Opening browser for Google OAuth authentication...",
        file=sys.stderr,
    )
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
    creds = flow.run_local_server(port=0, prompt="select_account")
    token_path.write_text(creds.to_json())
    print(f"[{channel_alias}] Authentication successful. Token saved.", file=sys.stderr)

    return creds


def fetch_channel_info(youtube) -> dict:
    """Fetch the authenticated channel's id and title from YouTube API."""
    response = youtube.channels().list(part="snippet", mine=True).execute()
    items = response.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel found for this account.")
    snippet = items[0]["snippet"]
    return {"channel_id": items[0]["id"], "channel_title": snippet["title"]}


def _render_progress(progress: float) -> None:
    bar_len = 40
    filled = int(bar_len * progress)
    bar = "#" * filled + "-" * (bar_len - filled)
    percent = int(progress * 100)
    print(f"\r  [{bar}] {percent:3d}%", end="", file=sys.stderr, flush=True)


def upload_video(youtube, file_path: Path, title: str) -> str:
    """Upload a video file to YouTube as private. Returns the video ID."""
    body = {
        "snippet": {
            "title": title,
            "description": "",
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "private",
        },
    }

    media = MediaFileUpload(
        str(file_path),
        chunksize=1024 * 1024,
        resumable=True,
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    print(f"Uploading: {title}", file=sys.stderr)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            _render_progress(status.progress())

    print(file=sys.stderr)

    return response["id"]
