"""Tests for upload.py"""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import upload


# ---------------------------------------------------------------------------
# _token_path
# ---------------------------------------------------------------------------

class TestTokenPath:
    def test_returns_correct_filename_for_alias(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        assert upload._token_path("main") == tmp_path / "token_main.json"

    def test_different_aliases_produce_different_paths(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        assert upload._token_path("main") != upload._token_path("gaming")

    def test_alias_with_hyphens_and_underscores(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        assert upload._token_path("my-channel_01") == tmp_path / "token_my-channel_01.json"


# ---------------------------------------------------------------------------
# _output_error
# ---------------------------------------------------------------------------

class TestOutputError:
    def test_prints_json_to_stdout(self, capsys):
        upload._output_error("FILE_NOT_FOUND", "not found")
        out = json.loads(capsys.readouterr().out)
        assert out == {"status": "error", "code": "FILE_NOT_FOUND", "message": "not found"}

    def test_nothing_written_to_stderr(self, capsys):
        upload._output_error("ERR", "msg")
        assert capsys.readouterr().err == ""

    def test_message_with_unicode(self, capsys):
        upload._output_error("ERR", "日本語メッセージ")
        out = json.loads(capsys.readouterr().out)
        assert out["message"] == "日本語メッセージ"


# ---------------------------------------------------------------------------
# get_credentials
# ---------------------------------------------------------------------------

class TestGetCredentials:
    def test_returns_valid_credentials_from_token(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        token_file = tmp_path / "token_main.json"
        token_file.write_text("{}")

        mock_creds = MagicMock()
        mock_creds.valid = True

        with patch("upload.Credentials.from_authorized_user_file", return_value=mock_creds):
            result = upload.get_credentials("main", tmp_path / "credentials.json")

        assert result is mock_creds

    def test_refreshes_expired_credentials(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        token_file = tmp_path / "token_main.json"
        token_file.write_text("{}")

        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.expired = True
        mock_creds.refresh_token = "refresh_token"
        mock_creds.to_json.return_value = '{"refreshed": true}'

        with patch("upload.Credentials.from_authorized_user_file", return_value=mock_creds), \
             patch("upload.Request"):
            result = upload.get_credentials("main", tmp_path / "credentials.json")

        mock_creds.refresh.assert_called_once()
        assert result is mock_creds

    def test_refresh_writes_token_to_correct_file(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        token_file = tmp_path / "token_main.json"
        token_file.write_text("{}")

        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.expired = True
        mock_creds.refresh_token = "token"
        mock_creds.to_json.return_value = '{"access_token": "new"}'

        with patch("upload.Credentials.from_authorized_user_file", return_value=mock_creds), \
             patch("upload.Request"):
            upload.get_credentials("main", tmp_path / "credentials.json")

        assert token_file.read_text() == '{"access_token": "new"}'

    def test_raises_file_not_found_when_credentials_json_missing(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        with pytest.raises(FileNotFoundError, match="credentials.json not found"):
            upload.get_credentials("main", tmp_path / "credentials.json")

    def test_runs_oauth_flow_when_no_token_exists(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        credentials_path = tmp_path / "credentials.json"
        credentials_path.write_text("{}")

        mock_creds = MagicMock()
        mock_creds.to_json.return_value = '{"token": "new"}'
        mock_flow = MagicMock()
        mock_flow.run_local_server.return_value = mock_creds

        with patch("upload.InstalledAppFlow.from_client_secrets_file", return_value=mock_flow):
            result = upload.get_credentials("main", credentials_path)

        mock_flow.run_local_server.assert_called_once_with(port=0, prompt="select_account")
        assert result is mock_creds

    def test_oauth_flow_saves_token(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        credentials_path = tmp_path / "credentials.json"
        credentials_path.write_text("{}")

        mock_creds = MagicMock()
        mock_creds.to_json.return_value = '{"token": "saved"}'
        mock_flow = MagicMock()
        mock_flow.run_local_server.return_value = mock_creds

        with patch("upload.InstalledAppFlow.from_client_secrets_file", return_value=mock_flow):
            upload.get_credentials("gaming", credentials_path)

        assert (tmp_path / "token_gaming.json").read_text() == '{"token": "saved"}'

    def test_refresh_prints_to_stderr_not_stdout(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        (tmp_path / "token_main.json").write_text("{}")

        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.expired = True
        mock_creds.refresh_token = "token"
        mock_creds.to_json.return_value = "{}"

        with patch("upload.Credentials.from_authorized_user_file", return_value=mock_creds), \
             patch("upload.Request"):
            upload.get_credentials("main", tmp_path / "credentials.json")

        captured = capsys.readouterr()
        assert "Refreshing" in captured.err
        assert captured.out == ""


# ---------------------------------------------------------------------------
# fetch_channel_info
# ---------------------------------------------------------------------------

class TestFetchChannelInfo:
    def _make_youtube(self, items):
        mock_youtube = MagicMock()
        mock_youtube.channels().list().execute.return_value = {"items": items}
        return mock_youtube

    def test_returns_channel_id_and_title(self):
        youtube = self._make_youtube([{"id": "UC123", "snippet": {"title": "My Channel"}}])
        result = upload.fetch_channel_info(youtube)
        assert result == {"channel_id": "UC123", "channel_title": "My Channel"}

    def test_returns_first_channel_when_multiple(self):
        youtube = self._make_youtube([
            {"id": "UC1", "snippet": {"title": "First"}},
            {"id": "UC2", "snippet": {"title": "Second"}},
        ])
        result = upload.fetch_channel_info(youtube)
        assert result["channel_id"] == "UC1"

    def test_raises_runtime_error_when_no_channels(self):
        youtube = self._make_youtube([])
        with pytest.raises(RuntimeError, match="No YouTube channel found"):
            upload.fetch_channel_info(youtube)

    def test_raises_runtime_error_when_items_key_missing(self):
        mock_youtube = MagicMock()
        mock_youtube.channels().list().execute.return_value = {}
        with pytest.raises(RuntimeError, match="No YouTube channel found"):
            upload.fetch_channel_info(mock_youtube)

    def test_calls_api_with_correct_params(self):
        mock_youtube = MagicMock()
        mock_youtube.channels().list().execute.return_value = {
            "items": [{"id": "UC1", "snippet": {"title": "Ch"}}]
        }
        upload.fetch_channel_info(mock_youtube)
        mock_youtube.channels().list.assert_called_with(part="snippet", mine=True)


# ---------------------------------------------------------------------------
# _render_progress
# ---------------------------------------------------------------------------

class TestRenderProgress:
    def test_0_percent(self, capsys):
        upload._render_progress(0.0)
        err = capsys.readouterr().err
        assert "  0%" in err
        assert "#" not in err

    def test_50_percent(self, capsys):
        upload._render_progress(0.5)
        err = capsys.readouterr().err
        assert " 50%" in err
        assert "#" * 20 in err

    def test_100_percent(self, capsys):
        upload._render_progress(1.0)
        err = capsys.readouterr().err
        assert "100%" in err
        assert "#" * 40 in err

    def test_nothing_written_to_stdout(self, capsys):
        upload._render_progress(0.5)
        assert capsys.readouterr().out == ""


# ---------------------------------------------------------------------------
# upload_video
# ---------------------------------------------------------------------------

class TestUploadVideo:
    def _make_request(self, chunks):
        """chunks: list of (status_or_None, response_or_None)"""
        mock_request = MagicMock()
        mock_request.next_chunk.side_effect = chunks
        return mock_request

    def test_returns_video_id_on_success(self, tmp_path):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_youtube = MagicMock()
        mock_request = self._make_request([(None, {"id": "abc123"})])
        mock_youtube.videos().insert.return_value = mock_request

        with patch("upload.MediaFileUpload"):
            result = upload.upload_video(mock_youtube, file_path, "video")

        assert result == "abc123"

    def test_loops_until_response_received(self, tmp_path):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_status = MagicMock()
        mock_status.progress.return_value = 0.5

        mock_youtube = MagicMock()
        mock_request = self._make_request([
            (mock_status, None),
            (mock_status, None),
            (None, {"id": "xyz"}),
        ])
        mock_youtube.videos().insert.return_value = mock_request

        with patch("upload.MediaFileUpload"):
            result = upload.upload_video(mock_youtube, file_path, "video")

        assert result == "xyz"
        assert mock_request.next_chunk.call_count == 3

    def test_constructs_media_upload_with_correct_params(self, tmp_path):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_youtube = MagicMock()
        mock_youtube.videos().insert.return_value = MagicMock(
            next_chunk=MagicMock(return_value=(None, {"id": "x"}))
        )

        with patch("upload.MediaFileUpload") as mock_media:
            upload.upload_video(mock_youtube, file_path, "video")

        mock_media.assert_called_once_with(str(file_path), chunksize=1024 * 1024, resumable=True)

    def test_inserts_with_private_status(self, tmp_path):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_youtube = MagicMock()
        mock_youtube.videos().insert.return_value = MagicMock(
            next_chunk=MagicMock(return_value=(None, {"id": "x"}))
        )

        with patch("upload.MediaFileUpload"):
            upload.upload_video(mock_youtube, file_path, "my title")

        call_kwargs = mock_youtube.videos().insert.call_args.kwargs
        assert call_kwargs["body"]["status"]["privacyStatus"] == "private"
        assert call_kwargs["body"]["snippet"]["title"] == "my title"

    def test_prints_uploading_to_stderr(self, tmp_path, capsys):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_youtube = MagicMock()
        mock_youtube.videos().insert.return_value = MagicMock(
            next_chunk=MagicMock(return_value=(None, {"id": "x"}))
        )

        with patch("upload.MediaFileUpload"):
            upload.upload_video(mock_youtube, file_path, "my_video")

        assert "Uploading: my_video" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

class TestMain:
    def _run(self, argv, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        monkeypatch.setattr(sys, "argv", ["upload.py"] + argv)

    def test_file_not_found_exits_with_1(self, monkeypatch, tmp_path, capsys):
        self._run(["--file", str(tmp_path / "missing.mp4"), "--channel", "main"], monkeypatch, tmp_path)
        with pytest.raises(SystemExit) as exc_info:
            upload.main()
        assert exc_info.value.code == 1
        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "error"
        assert out["code"] == "FILE_NOT_FOUND"

    def test_missing_credentials_exits_with_auth_required(self, monkeypatch, tmp_path, capsys):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)

        with pytest.raises(SystemExit) as exc_info:
            upload.main()

        assert exc_info.value.code == 1
        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "error"
        assert out["code"] == "AUTH_REQUIRED"

    def test_successful_upload_outputs_json(self, monkeypatch, tmp_path, capsys):
        video = tmp_path / "my_video.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)

        mock_creds = MagicMock()
        mock_youtube = MagicMock()
        mock_youtube.channels().list().execute.return_value = {
            "items": [{"id": "UC123", "snippet": {"title": "My Channel"}}]
        }
        mock_youtube.videos().insert.return_value = MagicMock(
            next_chunk=MagicMock(return_value=(None, {"id": "vid999"}))
        )

        with patch("upload.get_credentials", return_value=mock_creds), \
             patch("upload.build", return_value=mock_youtube), \
             patch("upload.MediaFileUpload"):
            upload.main()

        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "success"
        assert out["video_id"] == "vid999"
        assert out["url"] == "https://youtu.be/vid999"
        assert out["title"] == "my_video"
        assert out["channel_alias"] == "main"
        assert out["channel_title"] == "My Channel"
        assert out["channel_id"] == "UC123"
        assert out["privacy"] == "private"

    def test_uses_file_stem_as_title(self, monkeypatch, tmp_path, capsys):
        video = tmp_path / "Cool Video Title.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)

        mock_creds = MagicMock()
        mock_youtube = MagicMock()
        mock_youtube.channels().list().execute.return_value = {
            "items": [{"id": "UC1", "snippet": {"title": "Ch"}}]
        }
        mock_upload = MagicMock(return_value="vid1")

        with patch("upload.get_credentials", return_value=mock_creds), \
             patch("upload.build", return_value=mock_youtube), \
             patch("upload.upload_video", mock_upload):
            upload.main()

        assert mock_upload.call_args.args[2] == "Cool Video Title"

    def test_http_error_outputs_api_error_code(self, monkeypatch, tmp_path, capsys):
        from googleapiclient.errors import HttpError

        video = tmp_path / "video.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)

        mock_resp = MagicMock()
        mock_resp.status = 403
        mock_resp.reason = "Forbidden"
        http_error = HttpError(mock_resp, b"Forbidden")

        with patch("upload.get_credentials", side_effect=http_error), \
             pytest.raises(SystemExit) as exc_info:
            upload.main()

        assert exc_info.value.code == 1
        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "error"
        assert out["code"] == "API_ERROR_403"

    def test_unexpected_exception_outputs_unknown_error(self, monkeypatch, tmp_path, capsys):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)

        with patch("upload.get_credentials", side_effect=ValueError("something broke")), \
             pytest.raises(SystemExit) as exc_info:
            upload.main()

        assert exc_info.value.code == 1
        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "error"
        assert out["code"] == "UNKNOWN_ERROR"
        assert "something broke" in out["message"]

    def test_reads_credentials_path_from_env(self, monkeypatch, tmp_path, capsys):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"fake")
        custom_creds = tmp_path / "custom_creds.json"
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)
        monkeypatch.setenv("YOUTUBE_CREDENTIALS_PATH", str(custom_creds))

        mock_get_creds = MagicMock(side_effect=FileNotFoundError("not found"))

        with patch("upload.get_credentials", mock_get_creds), \
             pytest.raises(SystemExit):
            upload.main()

        assert mock_get_creds.call_args.args[1] == custom_creds

    def test_channel_info_printed_to_stderr(self, monkeypatch, tmp_path, capsys):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video), "--channel", "main"], monkeypatch, tmp_path)

        mock_youtube = MagicMock()
        mock_youtube.channels().list().execute.return_value = {
            "items": [{"id": "UC999", "snippet": {"title": "Test Channel"}}]
        }
        mock_youtube.videos().insert.return_value = MagicMock(
            next_chunk=MagicMock(return_value=(None, {"id": "v1"}))
        )

        with patch("upload.get_credentials", return_value=MagicMock()), \
             patch("upload.build", return_value=mock_youtube), \
             patch("upload.MediaFileUpload"):
            upload.main()

        err = capsys.readouterr().err
        assert "Test Channel" in err
        assert "UC999" in err

    def test_missing_file_argument_exits_with_2(self, monkeypatch, tmp_path):
        self._run(["--channel", "main"], monkeypatch, tmp_path)
        with pytest.raises(SystemExit) as exc_info:
            upload.main()
        assert exc_info.value.code == 2

    def test_missing_channel_argument_exits_with_2(self, monkeypatch, tmp_path):
        video = tmp_path / "video.mp4"
        video.write_bytes(b"fake")
        self._run(["--file", str(video)], monkeypatch, tmp_path)
        with pytest.raises(SystemExit) as exc_info:
            upload.main()
        assert exc_info.value.code == 2
