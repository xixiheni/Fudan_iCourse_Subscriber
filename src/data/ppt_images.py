"""Keep original platform PPT images independently of OCR and deduplication."""

import hashlib
import html
import io
import json
import os
from pathlib import Path
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image

_archive_lock = threading.Lock()


def _atomic_write(path, content):
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".ppt-")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _identity(value):
    value = str(value)
    if not value.isdecimal():
        raise ValueError("Course and lecture identifiers must be decimal numbers")
    return value


def archive_ppt_images(client, course_id, sub_id, items, directory, cached=None,
                       download_workers=1):
    """Archive every listed page, including previously OCR'd and duplicate pages.

    The manifest contains no authenticated image URLs. Successful original
    bytes are reused after checksum verification. Failed downloads remain
    visible in the manifest and are retried on the next invocation.
    """
    from src.api.icourse import fetch_ppt_image

    folder = Path(directory) / _identity(course_id) / _identity(sub_id)
    folder.mkdir(parents=True, exist_ok=True)
    cached = dict(cached or {})
    with _archive_lock:
        manifest = folder / "manifest.json"
        previous = {}
        if manifest.exists():
            try:
                previous = {
                    row["page_num"]: row
                    for row in json.loads(manifest.read_text(encoding="utf-8"))
                }
            except (ValueError, KeyError, TypeError):
                previous = {}
        def reusable(item, number):
            old = previous.get(number, {})
            filename = old.get("file", "")
            path = folder / filename
            valid = (
                old.get("status") == "saved"
                and old.get("source_id") == item.get("id")
                and old.get("created_sec") == int(item.get("created_sec", 0))
                and filename and Path(filename).name == filename
                and path.is_file()
            )
            return valid and hashlib.sha256(path.read_bytes()).hexdigest() == old.get("sha256")

        if download_workers > 1:
            with ThreadPoolExecutor(max_workers=download_workers) as pool:
                futures = {}
                for number, item in enumerate(items, start=1):
                    number = int(item.get("page_num", number))
                    if number not in cached and not reusable(item, number):
                        futures[pool.submit(fetch_ppt_image, client, item)] = number
                for future in as_completed(futures):
                    number = futures[future]
                    try:
                        cached[number] = future.result()
                    except Exception:
                        cached[number] = None

        rows = []
        for number, item in enumerate(items, start=1):
            page_num = int(item.get("page_num", number))
            seconds = int(item.get("created_sec", 0))
            row = dict(page_num=page_num, created_sec=seconds,
                       source_id=item.get("id"), status="failed")
            old = previous.get(page_num, {})
            if reusable(item, page_num):
                rows.append(old)
                continue
            try:
                image_bytes = cached.get(page_num)
                if page_num not in cached:
                    image_bytes = fetch_ppt_image(client, item)
                if image_bytes is None:
                    raise ValueError("Image download returned no bytes")
                with Image.open(io.BytesIO(image_bytes)) as image:
                    width, height = image.size
                    extension = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp",
                                 "GIF": ".gif", "BMP": ".bmp", "TIFF": ".tiff"}.get(image.format)
                    if extension is None:
                        raise ValueError("Unsupported image format")
                    image.verify()
                digest = hashlib.sha256(image_bytes).hexdigest()
                filename = f"{page_num:05d}_{seconds:07d}s_{digest[:12]}{extension}"
                _atomic_write(folder / filename, image_bytes)
                row.update(status="saved", file=filename, width=width,
                           height=height, sha256=digest)
            except Exception as error:
                # Exception messages may contain signed URLs, so retain only type.
                row["error_type"] = type(error).__name__
            rows.append(row)
            _atomic_write(manifest, json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8"))
        _atomic_write(manifest, json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8"))
        cards = []
        for row in rows:
            seconds = row["created_sec"]
            label = f"Page {row['page_num']} · {seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
            if row["status"] == "saved":
                filename = html.escape(row["file"], quote=True)
                cards.append(f'<section><h2>{label}</h2><a href="{filename}"><img loading="lazy" src="{filename}" alt="{label}"></a></section>')
            else:
                cards.append(f'<section><h2>{label}</h2><p>Download failed; rerun to retry.</p></section>')
        gallery = ('<!doctype html><meta charset="utf-8"><title>Archived PPT images</title>'
                   '<meta name="viewport" content="width=device-width,initial-scale=1">'
                   '<style>body{max-width:1100px;margin:30px auto;padding:15px;font:16px sans-serif}'
                   'img{width:100%;height:auto}section{margin:30px 0}</style>'
                   '<h1>Original classroom PPT images</h1>'
                   '<p>All platform-listed images are retained before OCR filtering. '
                   'Repeated pages and classroom desktop screens may be included.</p>' + ''.join(cards))
        _atomic_write(folder / "index.html", gallery.encode("utf-8"))
        return rows
