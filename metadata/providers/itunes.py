from typing import List

import requests

from metadata.models import MetadataCandidates, MetadataMatch
from metadata.providers.base import MetadataProvider
from metadata.utils import choose_non_empty


class ITunesProvider(MetadataProvider):
    name = "itunes"

    def __init__(self, timeout: float = 5.0):
        self.timeout = timeout

    def search(self, candidates: MetadataCandidates) -> List[MetadataMatch]:
        term = f"{candidates.parsed_artist} {candidates.parsed_title}".strip()
        if not term:
            return []

        try:
            resp = requests.get(
                "https://itunes.apple.com/search",
                params={"term": term, "entity": "song", "limit": 8},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception:
            return []

        results = []
        for item in payload.get("results", []):
            artist = choose_non_empty(item.get("artistName"))
            title = choose_non_empty(item.get("trackName"))
            album = choose_non_empty(item.get("collectionName"))
            art = choose_non_empty(item.get("artworkUrl100"))
            if art:
                art = art.replace("100x100bb", "600x600bb")
            if not artist or not title:
                continue
            results.append(
                MetadataMatch(
                    provider=self.name,
                    final_artist=artist,
                    final_title=title,
                    final_album=album,
                    album_art_url=art,
                    release_type="track",
                    confidence_hint=0.52,
                )
            )
        return results

