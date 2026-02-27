"""Tests for download.py"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import download


class TestExtractFilenameFromHeader:
    def test_plain_filename(self):
        assert download._extract_filename_from_header('attachment; filename="screen2.mov"') == "screen2.mov"

    def test_prefers_filename_star_over_plain(self):
        cd = "attachment; filename=\"fallback.mov\"; filename*=UTF-8''actual.mov"
        assert download._extract_filename_from_header(cd) == "actual.mov"

    def test_utf8_encoded_japanese_filename(self):
        cd = "attachment; filename*=UTF-8''%E3%83%86%E3%82%B9%E3%83%88.mov"
        assert download._extract_filename_from_header(cd) == "テスト.mov"

    def test_utf8_encoded_filename_with_spaces(self):
        cd = "attachment; filename*=UTF-8''my%20video.mov"
        assert download._extract_filename_from_header(cd) == "my video.mov"

    def test_returns_none_when_no_filename(self):
        assert download._extract_filename_from_header("attachment") is None

    def test_returns_none_for_empty_string(self):
        assert download._extract_filename_from_header("") is None

    def test_case_insensitive_filename_star(self):
        assert download._extract_filename_from_header("attachment; FILENAME*=UTF-8''video.mp4") == "video.mp4"


class TestDownloadSingleFile:
    def _make_session(self, filename, size, content=b"x" * 100):
        mock_response = MagicMock()
        mock_response.headers.get.side_effect = lambda key, default="": {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(size),
        }.get(key, default)
        mock_response.iter_content.return_value = [content]
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get.return_value = mock_response
        return mock_session

    def test_returns_correct_file_info(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        session = self._make_session("video.mp4", 100)

        result = download._download_single_file(session, "https://124.gigafile.nu", "file-id-123")

        assert result["filename"] == "video.mp4"
        assert result["path"] == str(tmp_path / "video.mp4")
        assert result["size_bytes"] == 100

    def test_file_written_to_download_dir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        content = b"fake video data"
        session = self._make_session("clip.mov", len(content), content)

        download._download_single_file(session, "https://124.gigafile.nu", "id")

        assert (tmp_path / "clip.mov").read_bytes() == content

    def test_constructs_correct_download_url(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        session = self._make_session("f.mp4", 10)

        download._download_single_file(session, "https://124.gigafile.nu", "abc-999")

        session.get.assert_called_once_with(
            "https://124.gigafile.nu/download.php?file=abc-999", stream=True
        )

    def test_falls_back_to_file_id_when_no_content_disposition(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)

        mock_response = MagicMock()
        mock_response.headers.get.side_effect = lambda key, default="": {
            "Content-Disposition": "",
            "Content-Length": "4",
        }.get(key, default)
        mock_response.iter_content.return_value = [b"data"]
        mock_response.__enter__ = MagicMock(return_value=mock_response)
        mock_response.__exit__ = MagicMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        result = download._download_single_file(mock_session, "https://124.gigafile.nu", "my-file-id")

        assert result["filename"] == "my-file-id"

    def test_temp_file_removed_after_download(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        session = self._make_session("video.mp4", 10)

        download._download_single_file(session, "https://124.gigafile.nu", "id")

        assert not (tmp_path / "video.mp4.dl").exists()
        assert (tmp_path / "video.mp4").exists()

    def test_prints_filename_to_stderr(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        session = self._make_session("myfile.mov", 10)

        download._download_single_file(session, "https://124.gigafile.nu", "id")

        assert "myfile.mov" in capsys.readouterr().err


class TestDownload:
    def _make_gf_mock(self, files_info):
        mock_gf = MagicMock()
        mock_gf.parse_download_page.return_value = files_info
        return mock_gf

    def test_single_file_returns_one_item_in_files(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        mock_gf = self._make_gf_mock([("masked", "6MB", "id-001")])

        expected = {"path": str(tmp_path / "a.mov"), "filename": "a.mov", "size_bytes": 10}
        with patch("download.GFile", return_value=mock_gf), \
             patch("download._download_single_file", return_value=expected):
            result = download.download("https://124.gigafile.nu/id-001")

        assert result["status"] == "success"
        assert len(result["files"]) == 1
        assert result["files"][0] == expected

    def test_multiple_files_returns_all_items(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        mock_gf = self._make_gf_mock([
            ("masked1", "1MB", "id-001"),
            ("masked2", "2MB", "id-002"),
            ("masked3", "3MB", "id-003"),
        ])

        file_results = [
            {"path": "/tmp/a.mov", "filename": "a.mov", "size_bytes": 1},
            {"path": "/tmp/b.mov", "filename": "b.mov", "size_bytes": 2},
            {"path": "/tmp/c.mov", "filename": "c.mov", "size_bytes": 3},
        ]

        with patch("download.GFile", return_value=mock_gf), \
             patch("download._download_single_file", side_effect=file_results):
            result = download.download("https://124.gigafile.nu/bundle")

        assert result["status"] == "success"
        assert len(result["files"]) == 3
        assert result["files"][0]["filename"] == "a.mov"
        assert result["files"][2]["filename"] == "c.mov"

    def test_each_file_downloaded_with_correct_file_id(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        mock_gf = self._make_gf_mock([
            ("m1", "1MB", "id-aaa"),
            ("m2", "2MB", "id-bbb"),
        ])

        with patch("download.GFile", return_value=mock_gf), \
             patch("download._download_single_file", return_value={"path": "", "filename": "", "size_bytes": 0}) as mock_dl:
            download.download("https://124.gigafile.nu/bundle")

        calls = mock_dl.call_args_list
        assert calls[0].args[2] == "id-aaa"
        assert calls[1].args[2] == "id-bbb"

    def test_raises_when_no_files_found(self, monkeypatch, tmp_path):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        mock_gf = self._make_gf_mock([])

        with patch("download.GFile", return_value=mock_gf):
            with pytest.raises(RuntimeError, match="expired or invalid"):
                download.download("https://124.gigafile.nu/old")

    def test_base_url_passed_correctly(self, tmp_path, monkeypatch):
        monkeypatch.setattr(download, "DOWNLOAD_DIR", tmp_path)
        mock_gf = self._make_gf_mock([("m", "1MB", "file-id-xyz")])

        with patch("download.GFile", return_value=mock_gf), \
             patch("download._download_single_file", return_value={"path": "", "filename": "", "size_bytes": 0}) as mock_dl:
            download.download("https://124.gigafile.nu/file-id-xyz")

        assert mock_dl.call_args.args[1] == "https://124.gigafile.nu"
