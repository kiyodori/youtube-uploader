"""GigaFile download logic."""

import re
import sys
from pathlib import Path
from urllib.parse import unquote

from gfile import GFile
from tqdm import tqdm

DOWNLOAD_DIR = Path("/tmp")


def _extract_filename_from_header(content_disposition: str) -> str | None:
    """Extract filename from Content-Disposition header.

    Prefers RFC 5987 encoded filename* over plain filename.
    Example: attachment; filename="foo.mov"; filename*=UTF-8''foo.mov
    """
    m = re.search(r"filename\*=UTF-8''(.+?)(?:;|$)", content_disposition, re.IGNORECASE)
    if m:
        return unquote(m.group(1))

    m = re.search(r'filename="(.+?)"', content_disposition)
    if m:
        return m.group(1)

    return None


def _download_single_file(session, base_url: str, file_id: str) -> dict:
    """Download one file to DOWNLOAD_DIR using the session cookie already set up."""
    download_url = base_url + "/download.php?file=" + file_id

    with session.get(download_url, stream=True) as r:
        r.raise_for_status()

        cd = r.headers.get("Content-Disposition", "")
        filename = _extract_filename_from_header(cd) or file_id
        file_path = DOWNLOAD_DIR / filename
        temp_path = DOWNLOAD_DIR / (filename + ".dl")

        filesize = int(r.headers.get("Content-Length", 0))
        desc = filename if len(filename) <= 20 else filename[:11] + ".." + filename[-7:]

        print(f"Filename: {filename}", file=sys.stderr)

        with tqdm(
            total=filesize or None,
            unit="B",
            unit_scale=True,
            unit_divisor=1024,
            desc=desc,
            file=sys.stderr,
        ) as pbar:
            with open(temp_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 1024):
                    f.write(chunk)
                    pbar.update(len(chunk))

    temp_path.rename(file_path)

    return {
        "path": str(file_path),
        "filename": filename,
        "size_bytes": file_path.stat().st_size,
    }


def download(url: str) -> dict:
    """Download all files from a GigaFile URL to /tmp."""
    import contextlib

    gf = GFile(url)

    with contextlib.redirect_stdout(sys.stderr):
        files_info = gf.parse_download_page(url)

    if not files_info:
        raise RuntimeError("No files found. The URL may be expired or invalid.")

    base_url = url.rsplit("/", 1)[0]
    files = []

    for _, _, file_id in files_info:
        file_result = _download_single_file(gf.session, base_url, file_id)
        files.append(file_result)

    return {
        "status": "success",
        "files": files,
    }
