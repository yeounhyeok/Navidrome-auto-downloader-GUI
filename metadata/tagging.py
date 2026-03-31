import os
import tempfile
from typing import Optional

import requests
from mutagen.easyid3 import EasyID3
from mutagen.id3 import APIC, COMM, ID3, ID3NoHeaderError, TXXX
from mutagen.mp3 import MP3

from metadata.models import ResolvedMetadata


def write_normalized_tags(
    file_path: str,
    resolved: ResolvedMetadata,
    source_url: str,
    video_id: str,
) -> None:
    _write_basic_tags(file_path, resolved)
    _write_trace_tags(file_path, source_url, video_id)
    _write_cover_art(file_path, resolved.album_art_url)


def _write_basic_tags(file_path: str, resolved: ResolvedMetadata) -> None:
    try:
        audio = EasyID3(file_path)
    except Exception:
        audio = MP3(file_path, ID3=EasyID3)
        audio.add_tags()
        audio = EasyID3(file_path)

    audio["artist"] = resolved.final_artist or "Unknown Artist"
    audio["title"] = resolved.final_title or "Unknown Title"
    if resolved.final_album:
        audio["album"] = resolved.final_album
    audio["albumartist"] = resolved.final_artist or "Unknown Artist"
    audio.save()


def _write_trace_tags(file_path: str, source_url: str, video_id: str) -> None:
    try:
        tags = ID3(file_path)
    except ID3NoHeaderError:
        tags = ID3()

    tags.delall("TXXX:SOURCE_URL")
    tags.delall("TXXX:YOUTUBE_VIDEO_ID")
    tags.add(TXXX(encoding=3, desc="SOURCE_URL", text=source_url))
    tags.add(TXXX(encoding=3, desc="YOUTUBE_VIDEO_ID", text=video_id))
    tags.delall("COMM")
    tags.add(COMM(encoding=3, lang="eng", desc="source", text=f"Source: {source_url}"))
    tags.save(file_path)


def _write_cover_art(file_path: str, album_art_url: str) -> None:
    cover_file = _download_cover(album_art_url)
    if not cover_file:
        return

    try:
        tags = ID3(file_path)
    except ID3NoHeaderError:
        tags = ID3()

    with open(cover_file, "rb") as image_handle:
        image_data = image_handle.read()

    tags.delall("APIC")
    tags.add(
        APIC(
            encoding=3,
            mime="image/jpeg",
            type=3,
            desc="Cover",
            data=image_data,
        )
    )
    tags.save(file_path)
    os.unlink(cover_file)


def _download_cover(url: str) -> Optional[str]:
    if not url:
        return None

    try:
        response = requests.get(url, timeout=8)
        if response.status_code != 200 or not response.content:
            return None
    except Exception:
        return None

    fd, file_path = tempfile.mkstemp(prefix="cover_", suffix=".jpg")
    os.close(fd)
    with open(file_path, "wb") as file_handle:
        file_handle.write(response.content)
    return file_path

