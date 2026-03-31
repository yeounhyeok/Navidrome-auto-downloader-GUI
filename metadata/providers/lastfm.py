import os
from typing import List

import requests

from metadata.models import MetadataCandidates, MetadataMatch
from metadata.providers.base import MetadataProvider
from metadata.utils import choose_non_empty


class LastFMProvider(MetadataProvider):
    name = "lastfm"

    def __init__(self):
        self.api_key = os.environ.get("LASTFM_API_KEY", "").strip()
        self.timeout = float(os.environ.get("METADATA_REQUEST_TIMEOUT", "5"))

    def search(self, candidates: MetadataCandidates) -> List[MetadataMatch]:
        if not self.api_key:
            return []

        try:
            search_resp = requests.get(
                "https://ws.audioscrobbler.com/2.0/",
                params={
                    "method": "track.search",
                    "track": candidates.parsed_title,
                    "artist": candidates.parsed_artist,
                    "api_key": self.api_key,
                    "format": "json",
                    "limit": "6",
                },
                timeout=self.timeout,
            )
            search_resp.raise_for_status()
            payload = search_resp.json()
        except Exception:
            return []

        tracks = (
            payload.get("results", {})
            .get("trackmatches", {})
            .get("track", [])
        )
        if isinstance(tracks, dict):
            tracks = [tracks]

        results = []
        for track in tracks:
            artist = choose_non_empty(track.get("artist"))
            title = choose_non_empty(track.get("name"))
            if not artist or not title:
                continue

            album_name = ""
            album_art_url = ""
            try:
                info_resp = requests.get(
                    "https://ws.audioscrobbler.com/2.0/",
                    params={
                        "method": "track.getInfo",
                        "artist": artist,
                        "track": title,
                        "api_key": self.api_key,
                        "format": "json",
                    },
                    timeout=self.timeout,
                )
                if info_resp.ok:
                    track_info = info_resp.json().get("track", {})
                    album = track_info.get("album", {})
                    album_name = choose_non_empty(album.get("title"))
                    images = album.get("image", [])
                    if images:
                        album_art_url = choose_non_empty(images[-1].get("#text"))
            except Exception:
                pass

            results.append(
                MetadataMatch(
                    provider=self.name,
                    final_artist=artist,
                    final_title=title,
                    final_album=album_name,
                    album_art_url=album_art_url,
                    release_type="track",
                    confidence_hint=0.55,
                )
            )

        return results

