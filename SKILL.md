---
name: youtube-uploader
description: Upload a local video file to YouTube as private using YouTube Data API v3
metadata: {"openclaw": {"requires": {"bins": ["uv"], "env": ["YOUTUBE_CREDENTIALS_PATH"]}, "primaryEnv": "YOUTUBE_CREDENTIALS_PATH", "os": ["darwin", "linux"]}}
---

## YouTube Private Video Uploader

Upload a local video file to YouTube with private visibility.

## Usage

```bash
uv run {baseDir}/upload.py --file <absolute_path_to_video> --channel <channel_name>
```

## Arguments

- `--file` (required): Absolute path to the video file (MP4, MOV, AVI, MKV, etc.)
- `--channel` (required): Channel alias (e.g. `main`, `gaming`). Selects which saved token to use. Each alias authenticates to a separate YouTube channel.

## Output

### Success
```json
{"status": "success", "video_id": "abc123xyz", "url": "https://youtu.be/abc123xyz", "title": "my_video", "channel_alias": "main", "channel_title": "My YouTube Channel", "channel_id": "UCxxxxxxxxxxxxxx", "privacy": "private"}
```

### Error
```json
{"status": "error", "code": "AUTH_REQUIRED", "message": "credentials.json not found at ..."}
```

## Error Codes

- `FILE_NOT_FOUND`: The specified video file does not exist
- `AUTH_REQUIRED`: credentials.json is missing — user must set up Google OAuth
- `API_ERROR_403`: YouTube API quota exceeded or insufficient permissions
- `API_ERROR_400`: Invalid request (check file format or API settings)
- `UNKNOWN_ERROR`: Unexpected error (see message for details)

## First-Time Setup

1. Go to Google Cloud Console → create a project → enable YouTube Data API v3
2. Create OAuth 2.0 credentials (Desktop app) → download as `credentials.json`
3. Set the environment variable: `YOUTUBE_CREDENTIALS_PATH=/path/to/credentials.json`
   (or place `credentials.json` directly in `{baseDir}`)
4. Run the script — a browser window opens for Google OAuth
5. After login, `token.json` is saved in `{baseDir}` for future use

## Notes

- Videos are always uploaded as **private**
- Title is automatically set to the filename without extension
- Upload progress is shown on stderr; JSON result is on stdout
- Supports resumable uploads for large files (1 MB chunk size)
