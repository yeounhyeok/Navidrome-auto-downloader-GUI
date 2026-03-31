import os
from typing import List

import requests

from metadata.models import MetadataCandidates, MetadataMatch
from metadata.providers.base import MetadataProvider
from metadata.utils import choose_non_empty


class MusicBrainzProvider(MetadataProvider):
    name = "musicbrainz"

    def __init__(self):
        self.timeout = float(os.environ.get("METADATA_REQUEST_TIMEOUT", "5"))
        self.user_agent = os.environ.get(
            "MUSICBRAINZ_USER_AGENT",
            "navidrome-auto-downloader/1.0 (https://github.com/yeounhyeok/Navidrome-auto-downloader-GUI)",
        )

    def search(self, candidates: MetadataCandidates) -> List[MetadataMatch]:
        headers = {"User-Agent": self.user_agent}
        payload = {}
        queries = [
            f'recording:"{candidates.parsed_title}" AND artist:"{candidates.parsed_artist}"',
            f'"{candidates.parsed_artist}" "{candidates.parsed_title}"',
            f'"{candidates.parsed_title}"',
        ]

        for query in queries:
            try:
                resp = requests.get(
                    "https://musicbrainz.org/ws/2/recording",
                    params={"query": query, "fmt": "json", "limit": "8"},
                    headers=headers,
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                payload = resp.json()
                if payload.get("recordings"):
                    break
            except Exception:
                continue

        if not payload.get("recordings"):
            return []

        results = []
        for recording in payload.get("recordings", []):
            artists = recording.get("artist-credit", [])
            releases = recording.get("releases", [])
            artist_name = ""
            if artists and isinstance(artists[0], dict):
                artist_name = choose_non_empty(artists[0].get("name"))

            album_name = ""
            release_id = ""
            release_type = ""
            if releases and isinstance(releases[0], dict):
                album_name = choose_non_empty(releases[0].get("title"))
                release_id = choose_non_empty(releases[0].get("id"))
                release_group = releases[0].get("release-group") or {}
                release_type = choose_non_empty(release_group.get("primary-type"))

            album_art_url = (
                f"https://coverartarchive.org/release/{release_id}/front-250"
                if release_id
                else ""
            )

            results.append(
                MetadataMatch(
                    provider=self.name,
                    final_artist=artist_name,
                    final_title=choose_non_empty(recording.get("title")),
                    final_album=album_name,
                    album_art_url=album_art_url,
                    release_type=release_type,
                    confidence_hint=0.65,
                    extra={"mbid": choose_non_empty(recording.get("id"))},
                )
            )

        return results
