"""Tests for upload.py"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import upload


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


class TestGetCredentials:
    def test_returns_valid_credentials_from_token(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        (tmp_path / "token_main.json").write_text("{}")

        mock_creds = MagicMock()
        mock_creds.valid = True

        with patch("upload.Credentials.from_authorized_user_file", return_value=mock_creds):
            result = upload.get_credentials("main", tmp_path / "credentials.json")

        assert result is mock_creds

    def test_refreshes_expired_credentials(self, monkeypatch, tmp_path):
        monkeypatch.setattr(upload, "SKILL_DIR", tmp_path)
        (tmp_path / "token_main.json").write_text("{}")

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
        (tmp_path / "token_main.json").write_text("{}")

        mock_creds = MagicMock()
        mock_creds.valid = False
        mock_creds.expired = True
        mock_creds.refresh_token = "token"
        mock_creds.to_json.return_value = '{"access_token": "new"}'

        with patch("upload.Credentials.from_authorized_user_file", return_value=mock_creds), \
             patch("upload.Request"):
            upload.get_credentials("main", tmp_path / "credentials.json")

        assert (tmp_path / "token_main.json").read_text() == '{"access_token": "new"}'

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
        assert upload.fetch_channel_info(youtube)["channel_id"] == "UC1"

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


class TestRenderProgress:
    def test_0_percent(self, capsys):
        upload._render_progress(0.0)
        assert "  0%" in capsys.readouterr().err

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


class TestUploadVideo:
    def _make_request(self, chunks):
        mock_request = MagicMock()
        mock_request.next_chunk.side_effect = chunks
        return mock_request

    def test_returns_video_id_on_success(self, tmp_path):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_youtube = MagicMock()
        mock_youtube.videos().insert.return_value = self._make_request([(None, {"id": "abc123"})])

        with patch("upload.MediaFileUpload"):
            result = upload.upload_video(mock_youtube, file_path, "video")

        assert result == "abc123"

    def test_loops_until_response_received(self, tmp_path):
        file_path = tmp_path / "video.mp4"
        file_path.write_bytes(b"fake")

        mock_status = MagicMock()
        mock_status.progress.return_value = 0.5

        mock_youtube = MagicMock()
        mock_youtube.videos().insert.return_value = self._make_request([
            (mock_status, None),
            (mock_status, None),
            (None, {"id": "xyz"}),
        ])

        with patch("upload.MediaFileUpload"):
            assert upload.upload_video(mock_youtube, file_path, "video") == "xyz"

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
