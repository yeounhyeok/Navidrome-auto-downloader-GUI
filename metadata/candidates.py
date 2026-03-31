import re

from metadata.models import MetadataCandidates
from metadata.utils import choose_non_empty, cleanup_title, split_artist_title


def extract_candidates(info: dict) -> MetadataCandidates:
    video_title = choose_non_empty(info.get("track"), info.get("title"))
    parsed_artist, parsed_title = split_artist_title(video_title)

    # Handles patterns like: "달의하루(Dareharu) 『염라(Karma)』 MV"
    if not parsed_artist:
        quoted_match = re.search(
            r"^\s*(?P<artist>.+?)\s*[『\"“](?P<title>.+?)[』\"”]",
            video_title,
        )
        if quoted_match:
            parsed_artist = quoted_match.group("artist").strip()
            parsed_title = cleanup_title(quoted_match.group("title").strip())

    if not parsed_artist:
        bracket_match = re.search(
            r"^\s*(?P<artist>.+?)\s*[\[\(](?P<title>.+?)[\]\)]\s*(mv|official|lyric|live)?\s*$",
            video_title,
            flags=re.IGNORECASE,
        )
        if bracket_match and len(bracket_match.group("artist")) < len(video_title):
            parsed_artist = bracket_match.group("artist").strip()
            parsed_title = cleanup_title(bracket_match.group("title").strip())

    if not parsed_artist:
        parsed_artist = choose_non_empty(
            info.get("artist"),
            info.get("creator"),
            info.get("uploader"),
            info.get("channel"),
        )

    parsed_title = choose_non_empty(parsed_title, cleanup_title(video_title))
    parsed_album_candidate = choose_non_empty(
        info.get("album"),
        info.get("playlist_title"),
        info.get("series"),
    )

    description = choose_non_empty(info.get("description"))
    description_hints = [
        line.strip()
        for line in description.splitlines()[:5]
        if line.strip()
    ]

    return MetadataCandidates(
        parsed_artist=parsed_artist or "Unknown Artist",
        parsed_title=parsed_title or "Unknown Title",
        parsed_album_candidate=parsed_album_candidate,
        channel_name=choose_non_empty(info.get("channel")),
        uploader=choose_non_empty(info.get("uploader")),
        video_title=choose_non_empty(info.get("title")),
        description_hints=description_hints,
    )
