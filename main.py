#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "gigafile>=3.2.5",
#   "google-auth>=2.0.0",
#   "google-auth-oauthlib>=1.0.0",
#   "google-api-python-client>=2.0.0",
# ]
# ///
"""GigaFile → YouTube private upload pipeline — OpenClaw skill."""

import argparse
import json
import os
import sys
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from download import download as gf_download
from upload import SKILL_DIR, fetch_channel_info, get_credentials, upload_video


def _output_error(code: str, message: str) -> None:
    print(json.dumps({"status": "error", "code": code, "message": message}, ensure_ascii=False))


def _do_upload(youtube, files: list[dict]) -> list[dict]:
    uploaded = []
    for file_info in files:
        file_path = Path(file_info["path"])
        video_id = upload_video(youtube, file_path, file_path.stem)
        uploaded.append({
            "video_id": video_id,
            "url": f"https://youtu.be/{video_id}",
            "title": file_path.stem,
            "source_file": file_info["filename"],
            "privacy": "private",
        })
    return uploaded


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download from GigaFile and optionally upload to YouTube"
    )
    parser.add_argument("--url", help="GigaFile URL (gigafile.nu)")
    parser.add_argument(
        "--channel",
        help="YouTube channel alias (required unless --download-only)",
    )
    parser.add_argument(
        "--download-only",
        action="store_true",
        help="Download only, skip YouTube upload",
    )
    parser.add_argument(
        "--upload-only",
        action="store_true",
        help="Upload only, skip GigaFile download",
    )
    parser.add_argument(
        "--file",
        action="append",
        dest="files",
        metavar="FILE",
        help="Local file to upload (required with --upload-only, repeatable)",
    )
    args = parser.parse_args()

    if args.download_only and args.upload_only:
        _output_error("INVALID_ARGS", "--download-only and --upload-only are mutually exclusive")
        sys.exit(1)

    if args.upload_only:
        if not args.files:
            _output_error("MISSING_FILE", "--file is required with --upload-only")
            sys.exit(1)
        if not args.channel:
            _output_error("MISSING_CHANNEL", "--channel is required with --upload-only")
            sys.exit(1)
    else:
        if not args.url:
            _output_error("MISSING_URL", "--url is required unless --upload-only is specified")
            sys.exit(1)
        if "gigafile.nu" not in args.url:
            _output_error("URL_INVALID", f"Not a valid GigaFile URL: {args.url}")
            sys.exit(1)
        if not args.download_only and not args.channel:
            _output_error("MISSING_CHANNEL", "--channel is required unless --download-only is specified")
            sys.exit(1)

    try:
        if args.upload_only:
            files = [{"path": f, "filename": Path(f).name} for f in args.files]
            credentials_path = Path(
                os.environ.get("YOUTUBE_CREDENTIALS_PATH", SKILL_DIR / "credentials.json")
            )
            creds = get_credentials(args.channel, credentials_path)
            youtube = build("youtube", "v3", credentials=creds)

            channel_info = fetch_channel_info(youtube)
            print(
                f"Channel: {channel_info['channel_title']} ({channel_info['channel_id']})",
                file=sys.stderr,
            )

            uploaded = _do_upload(youtube, files)
            result = {
                "status": "success",
                "channel_alias": args.channel,
                "channel_title": channel_info["channel_title"],
                "channel_id": channel_info["channel_id"],
                "uploaded": uploaded,
            }
            print(json.dumps(result, ensure_ascii=False))
            return

        # Step 1: Download from GigaFile
        print(f"Downloading from: {args.url}", file=sys.stderr)
        download_result = gf_download(args.url)

        if args.download_only:
            print(json.dumps(download_result, ensure_ascii=False))
            return

        # Step 2: Upload each file to YouTube
        credentials_path = Path(
            os.environ.get("YOUTUBE_CREDENTIALS_PATH", SKILL_DIR / "credentials.json")
        )
        creds = get_credentials(args.channel, credentials_path)
        youtube = build("youtube", "v3", credentials=creds)

        channel_info = fetch_channel_info(youtube)
        print(
            f"Channel: {channel_info['channel_title']} ({channel_info['channel_id']})",
            file=sys.stderr,
        )

        uploaded = _do_upload(youtube, download_result["files"])
        result = {
            "status": "success",
            "channel_alias": args.channel,
            "channel_title": channel_info["channel_title"],
            "channel_id": channel_info["channel_id"],
            "uploaded": uploaded,
        }
        print(json.dumps(result, ensure_ascii=False))

    except FileNotFoundError as exc:
        _output_error("AUTH_REQUIRED", str(exc))
        sys.exit(1)

    except HttpError as exc:
        _output_error(f"API_ERROR_{exc.resp.status}", str(exc))
        sys.exit(1)

    except Exception as exc:
        message = str(exc)
        if "404" in message or "expired" in message.lower():
            _output_error("URL_EXPIRED", message)
        elif "gigafile" in message.lower() or "download" in message.lower():
            _output_error("DOWNLOAD_FAILED", message)
        else:
            _output_error("UNKNOWN_ERROR", message)
        sys.exit(1)


if __name__ == "__main__":
    main()
