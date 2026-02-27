"""Tests for main.py"""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import main


class TestOutputError:
    def test_prints_json_to_stdout(self, capsys):
        main._output_error("URL_EXPIRED", "The URL has expired")
        out = json.loads(capsys.readouterr().out)
        assert out == {"status": "error", "code": "URL_EXPIRED", "message": "The URL has expired"}

    def test_nothing_written_to_stderr(self, capsys):
        main._output_error("ERR", "msg")
        assert capsys.readouterr().err == ""

    def test_japanese_message_not_escaped(self, capsys):
        main._output_error("ERR", "ファイルが見つかりません")
        out = json.loads(capsys.readouterr().out)
        assert out["message"] == "ファイルが見つかりません"


class TestMain:
    def _run(self, argv, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["main.py"] + argv)

    def test_invalid_url_exits_with_1(self, monkeypatch, capsys):
        self._run(["--url", "https://example.com/file.zip", "--channel", "main"], monkeypatch)
        with pytest.raises(SystemExit) as exc_info:
            main.main()
        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "URL_INVALID"

    def test_missing_channel_without_download_only_exits_with_1(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file"], monkeypatch)
        with pytest.raises(SystemExit) as exc_info:
            main.main()
        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "MISSING_CHANNEL"

    def test_download_only_does_not_require_channel(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--download-only"], monkeypatch)
        download_result = {
            "status": "success",
            "files": [{"path": "/tmp/v.mov", "filename": "v.mov", "size_bytes": 100}],
        }
        with patch("main.gf_download", return_value=download_result):
            main.main()
        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "success"
        assert len(out["files"]) == 1

    def test_download_only_outputs_files_json(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--download-only"], monkeypatch)
        download_result = {
            "status": "success",
            "files": [{"path": "/tmp/clip.mp4", "filename": "clip.mp4", "size_bytes": 512}],
        }
        with patch("main.gf_download", return_value=download_result):
            main.main()
        out = json.loads(capsys.readouterr().out)
        assert out["files"][0]["filename"] == "clip.mp4"

    def test_download_only_nothing_on_stderr_about_channel(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--download-only"], monkeypatch)
        with patch("main.gf_download", return_value={"status": "success", "files": []}):
            main.main()
        assert "channel" not in capsys.readouterr().err.lower()

    def test_full_pipeline_outputs_success_json(self, monkeypatch, capsys, tmp_path):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        download_result = {
            "status": "success",
            "files": [{"path": str(tmp_path / "video.mp4"), "filename": "video.mp4", "size_bytes": 100}],
        }
        (tmp_path / "video.mp4").write_bytes(b"fake")

        mock_creds = MagicMock()
        mock_youtube = MagicMock()
        channel_info = {"channel_id": "UC123", "channel_title": "My Channel"}

        with patch("main.gf_download", return_value=download_result), \
             patch("main.get_credentials", return_value=mock_creds), \
             patch("main.build", return_value=mock_youtube), \
             patch("main.fetch_channel_info", return_value=channel_info), \
             patch("main.upload_video", return_value="vid001"):
            main.main()

        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "success"
        assert out["channel_alias"] == "main"
        assert out["channel_id"] == "UC123"
        assert len(out["uploaded"]) == 1

    def test_full_pipeline_uploaded_entry_has_correct_fields(self, monkeypatch, capsys, tmp_path):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "gaming"], monkeypatch)

        (tmp_path / "my_video.mp4").write_bytes(b"fake")
        download_result = {
            "status": "success",
            "files": [{"path": str(tmp_path / "my_video.mp4"), "filename": "my_video.mp4", "size_bytes": 50}],
        }
        channel_info = {"channel_id": "UCgaming", "channel_title": "Gaming Channel"}

        with patch("main.gf_download", return_value=download_result), \
             patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info), \
             patch("main.upload_video", return_value="abc123"):
            main.main()

        out = json.loads(capsys.readouterr().out)
        entry = out["uploaded"][0]
        assert entry["video_id"] == "abc123"
        assert entry["url"] == "https://youtu.be/abc123"
        assert entry["title"] == "my_video"
        assert entry["source_file"] == "my_video.mp4"
        assert entry["privacy"] == "private"

    def test_file_not_found_exits_with_auth_required(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        with patch("main.gf_download", return_value={"status": "success", "files": []}), \
             patch("main.get_credentials", side_effect=FileNotFoundError("credentials.json not found")), \
             pytest.raises(SystemExit) as exc_info:
            main.main()

        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "AUTH_REQUIRED"

    def test_http_error_403_maps_to_api_error_403(self, monkeypatch, capsys):
        from googleapiclient.errors import HttpError
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        mock_resp = MagicMock()
        mock_resp.status = 403
        http_error = HttpError(resp=mock_resp, content=b"Forbidden")

        with patch("main.gf_download", return_value={"status": "success", "files": []}), \
             patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", side_effect=http_error), \
             pytest.raises(SystemExit) as exc_info:
            main.main()

        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "API_ERROR_403"

    def test_expired_url_exception_maps_to_url_expired(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/old", "--channel", "main"], monkeypatch)

        with patch("main.gf_download", side_effect=RuntimeError("URL may be expired")), \
             pytest.raises(SystemExit) as exc_info:
            main.main()

        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "URL_EXPIRED"

    def test_404_in_message_maps_to_url_expired(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/gone", "--channel", "main"], monkeypatch)

        with patch("main.gf_download", side_effect=RuntimeError("404 Not Found")), \
             pytest.raises(SystemExit) as exc_info:
            main.main()

        assert json.loads(capsys.readouterr().out)["code"] == "URL_EXPIRED"

    def test_download_error_maps_to_download_failed(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        with patch("main.gf_download", side_effect=RuntimeError("gigafile download error")), \
             pytest.raises(SystemExit) as exc_info:
            main.main()

        assert json.loads(capsys.readouterr().out)["code"] == "DOWNLOAD_FAILED"

    def test_unknown_error_maps_to_unknown_error(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        with patch("main.gf_download", side_effect=ValueError("something unexpected")), \
             pytest.raises(SystemExit) as exc_info:
            main.main()

        assert json.loads(capsys.readouterr().out)["code"] == "UNKNOWN_ERROR"

    def test_channel_info_printed_to_stderr(self, monkeypatch, capsys, tmp_path):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        channel_info = {"channel_id": "UC999", "channel_title": "Test Channel"}
        with patch("main.gf_download", return_value={"status": "success", "files": []}), \
             patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info):
            main.main()

        err = capsys.readouterr().err
        assert "Test Channel" in err
        assert "UC999" in err

    def test_uses_credentials_path_from_env(self, monkeypatch, capsys, tmp_path):
        creds_path = str(tmp_path / "my_creds.json")
        monkeypatch.setenv("YOUTUBE_CREDENTIALS_PATH", creds_path)
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        captured_path = None

        def fake_get_credentials(alias, path):
            nonlocal captured_path
            captured_path = path
            return MagicMock()

        channel_info = {"channel_id": "UC1", "channel_title": "Ch"}
        with patch("main.gf_download", return_value={"status": "success", "files": []}), \
             patch("main.get_credentials", side_effect=fake_get_credentials), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info):
            main.main()

        assert captured_path == Path(creds_path)

    def test_full_pipeline_multiple_files(self, monkeypatch, capsys, tmp_path):
        self._run(["--url", "https://124.gigafile.nu/file", "--channel", "main"], monkeypatch)

        f1 = tmp_path / "a.mp4"
        f2 = tmp_path / "b.mp4"
        f1.write_bytes(b"fake")
        f2.write_bytes(b"fake")
        download_result = {
            "status": "success",
            "files": [
                {"path": str(f1), "filename": "a.mp4", "size_bytes": 100},
                {"path": str(f2), "filename": "b.mp4", "size_bytes": 200},
            ],
        }
        channel_info = {"channel_id": "UC123", "channel_title": "My Channel"}

        with patch("main.gf_download", return_value=download_result), \
             patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info), \
             patch("main.upload_video", side_effect=["vid001", "vid002"]):
            main.main()

        out = json.loads(capsys.readouterr().out)
        assert len(out["uploaded"]) == 2
        assert out["uploaded"][0]["video_id"] == "vid001"
        assert out["uploaded"][1]["video_id"] == "vid002"

    def test_download_only_multiple_files(self, monkeypatch, capsys):
        self._run(["--url", "https://124.gigafile.nu/file", "--download-only"], monkeypatch)
        download_result = {
            "status": "success",
            "files": [
                {"path": "/tmp/a.mp4", "filename": "a.mp4", "size_bytes": 100},
                {"path": "/tmp/b.mp4", "filename": "b.mp4", "size_bytes": 200},
            ],
        }
        with patch("main.gf_download", return_value=download_result):
            main.main()

        out = json.loads(capsys.readouterr().out)
        assert len(out["files"]) == 2
        assert out["files"][0]["filename"] == "a.mp4"
        assert out["files"][1]["filename"] == "b.mp4"

    def test_upload_only_requires_file(self, monkeypatch, capsys):
        self._run(["--upload-only", "--channel", "main"], monkeypatch)
        with pytest.raises(SystemExit) as exc_info:
            main.main()
        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "MISSING_FILE"

    def test_upload_only_requires_channel(self, monkeypatch, capsys, tmp_path):
        f = tmp_path / "video.mp4"
        f.write_bytes(b"fake")
        self._run(["--upload-only", "--file", str(f)], monkeypatch)
        with pytest.raises(SystemExit) as exc_info:
            main.main()
        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "MISSING_CHANNEL"

    def test_upload_only_outputs_success_json(self, monkeypatch, capsys, tmp_path):
        f = tmp_path / "video.mp4"
        f.write_bytes(b"fake")
        self._run(["--upload-only", "--file", str(f), "--channel", "main"], monkeypatch)

        channel_info = {"channel_id": "UC123", "channel_title": "My Channel"}
        with patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info), \
             patch("main.upload_video", return_value="vid999"):
            main.main()

        out = json.loads(capsys.readouterr().out)
        assert out["status"] == "success"
        assert out["channel_alias"] == "main"
        assert out["channel_id"] == "UC123"
        assert len(out["uploaded"]) == 1

    def test_upload_only_multiple_files(self, monkeypatch, capsys, tmp_path):
        f1 = tmp_path / "a.mp4"
        f2 = tmp_path / "b.mp4"
        f1.write_bytes(b"fake")
        f2.write_bytes(b"fake")
        self._run(
            ["--upload-only", "--file", str(f1), "--file", str(f2), "--channel", "main"],
            monkeypatch,
        )

        channel_info = {"channel_id": "UC123", "channel_title": "My Channel"}
        with patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info), \
             patch("main.upload_video", side_effect=["vid001", "vid002"]):
            main.main()

        out = json.loads(capsys.readouterr().out)
        assert len(out["uploaded"]) == 2

    def test_upload_only_uploaded_entry_has_correct_fields(self, monkeypatch, capsys, tmp_path):
        f = tmp_path / "my_clip.mp4"
        f.write_bytes(b"fake")
        self._run(["--upload-only", "--file", str(f), "--channel", "gaming"], monkeypatch)

        channel_info = {"channel_id": "UCgaming", "channel_title": "Gaming Channel"}
        with patch("main.get_credentials", return_value=MagicMock()), \
             patch("main.build", return_value=MagicMock()), \
             patch("main.fetch_channel_info", return_value=channel_info), \
             patch("main.upload_video", return_value="abc123"):
            main.main()

        out = json.loads(capsys.readouterr().out)
        entry = out["uploaded"][0]
        assert entry["video_id"] == "abc123"
        assert entry["url"] == "https://youtu.be/abc123"
        assert entry["title"] == "my_clip"
        assert entry["source_file"] == "my_clip.mp4"
        assert entry["privacy"] == "private"

    def test_download_only_and_upload_only_mutually_exclusive(self, monkeypatch, capsys):
        self._run(["--download-only", "--upload-only", "--url", "https://124.gigafile.nu/file"], monkeypatch)
        with pytest.raises(SystemExit) as exc_info:
            main.main()
        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "INVALID_ARGS"

    def test_missing_url_exits_with_1(self, monkeypatch, capsys):
        self._run(["--channel", "main"], monkeypatch)
        with pytest.raises(SystemExit) as exc_info:
            main.main()
        assert exc_info.value.code == 1
        assert json.loads(capsys.readouterr().out)["code"] == "MISSING_URL"
