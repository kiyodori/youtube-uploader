#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "google-auth>=2.0.0",
#   "google-auth-oauthlib>=1.0.0",
#   "google-api-python-client>=2.0.0",
# ]
# ///
"""YouTube private video uploader — OpenClaw skill."""

import argparse
import json
import os
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
SKILL_DIR = Path(__file__).parent


def _token_path(channel_alias: str) -> Path:
    return SKILL_DIR / f"token_{channel_alias}.json"


def _output_error(code: str, message: str) -> None:
    print(json.dumps({"status": "error", "code": code, "message": message}))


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


def upload_video(youtube, file_path: Path, title: str) -> dict:
    """Upload a video file to YouTube as private with resumable upload."""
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Upload a video to YouTube as private"
    )
    parser.add_argument("--file", required=True, help="Absolute path to the video file")
    parser.add_argument(
        "--channel",
        required=True,
        help="Channel alias (e.g. 'main', 'gaming'). Used to select the saved token.",
    )
    args = parser.parse_args()

    file_path = Path(args.file)
    if not file_path.exists():
        _output_error("FILE_NOT_FOUND", f"Video file not found: {file_path}")
        sys.exit(1)

    credentials_path = Path(
        os.environ.get("YOUTUBE_CREDENTIALS_PATH", SKILL_DIR / "credentials.json")
    )

    try:
        creds = get_credentials(args.channel, credentials_path)

        # YouTube Data API v3 requires read scope to fetch channel info
        # Re-use upload creds; channels.list is available under youtube.upload scope
        youtube = build("youtube", "v3", credentials=creds)

        channel_info = fetch_channel_info(youtube)
        print(
            f"Channel: {channel_info['channel_title']} ({channel_info['channel_id']})",
            file=sys.stderr,
        )

        title = file_path.stem
        video_id = upload_video(youtube, file_path, title)

        result = {
            "status": "success",
            "video_id": video_id,
            "url": f"https://youtu.be/{video_id}",
            "title": title,
            "channel_alias": args.channel,
            "channel_title": channel_info["channel_title"],
            "channel_id": channel_info["channel_id"],
            "privacy": "private",
        }
        print(json.dumps(result, ensure_ascii=False))

    except FileNotFoundError as exc:
        _output_error("AUTH_REQUIRED", str(exc))
        sys.exit(1)

    except HttpError as exc:
        _output_error(f"API_ERROR_{exc.resp.status}", str(exc))
        sys.exit(1)

    except Exception as exc:
        _output_error("UNKNOWN_ERROR", str(exc))
        sys.exit(1)


if __name__ == "__main__":
    main()
