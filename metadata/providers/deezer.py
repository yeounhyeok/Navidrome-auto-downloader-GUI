from typing import List

import requests

from metadata.models import MetadataCandidates, MetadataMatch
from metadata.providers.base import MetadataProvider
from metadata.utils import choose_non_empty


class DeezerProvider(MetadataProvider):
    name = "deezer"

    def __init__(self, timeout: float = 5.0):
        self.timeout = timeout

    def search(self, candidates: MetadataCandidates) -> List[MetadataMatch]:
        term = f'{candidates.parsed_artist} {candidates.parsed_title}'.strip()
        if not term:
            return []

        try:
            resp = requests.get(
                "https://api.deezer.com/search",
                params={"q": term, "limit": 8},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception:
            return []

        results = []
        for item in payload.get("data", []):
            artist = choose_non_empty((item.get("artist") or {}).get("name"))
            title = choose_non_empty(item.get("title"))
            album = item.get("album") or {}
            album_name = choose_non_empty(album.get("title"))
            album_art = choose_non_empty(
                album.get("cover_xl"),
                album.get("cover_big"),
                album.get("cover_medium"),
            )
            if not artist or not title:
                continue
            results.append(
                MetadataMatch(
                    provider=self.name,
                    final_artist=artist,
                    final_title=title,
                    final_album=album_name,
                    album_art_url=album_art,
                    release_type="track",
                    confidence_hint=0.54,
                )
            )
        return results

