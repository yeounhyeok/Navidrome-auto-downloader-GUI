import os
from typing import Dict, List, Optional

from metadata.candidates import extract_candidates
from metadata.classifier import classify_source
from metadata.models import MetadataMatch, ResolvedMetadata
from metadata.providers.deezer import DeezerProvider
from metadata.providers.itunes import ITunesProvider
from metadata.providers.lastfm import LastFMProvider
from metadata.providers.musicbrainz import MusicBrainzProvider
from metadata.ranking import score_match
from metadata.utils import choose_non_empty, env_bool


HIGH_CONFIDENCE = float(os.environ.get("METADATA_HIGH_CONFIDENCE", "0.78"))
MEDIUM_CONFIDENCE = float(os.environ.get("METADATA_MEDIUM_CONFIDENCE", "0.62"))


class MetadataResolver:
    def __init__(self):
        self.providers = []
        if env_bool("METADATA_PROVIDER_MUSICBRAINZ", True):
            self.providers.append(MusicBrainzProvider())
        if env_bool("METADATA_PROVIDER_LASTFM", False):
            self.providers.append(LastFMProvider())
        if env_bool("METADATA_PROVIDER_DEEZER", True):
            timeout = float(os.environ.get("METADATA_REQUEST_TIMEOUT", "5"))
            self.providers.append(DeezerProvider(timeout=timeout))
        # Optional fallback hook provider (no credentials required).
        if env_bool("METADATA_PROVIDER_ITUNES", True):
            timeout = float(os.environ.get("METADATA_REQUEST_TIMEOUT", "5"))
            self.providers.append(ITunesProvider(timeout=timeout))

    def resolve(
        self,
        source_info: dict,
        override: Optional[Dict[str, str]] = None,
        resolver_mode: str = "balanced",
    ) -> ResolvedMetadata:
        classification = classify_source(source_info)
        candidates = extract_candidates(source_info)

        if override:
            return self._manual_override(classification, candidates, override, source_info)

        if resolver_mode == "local_only" or not self.providers:
            return self._fallback_only(classification, candidates, source_info)

        all_matches = self._search_all_providers(candidates)
        ranked = self._rank_matches(candidates, classification, all_matches)

        if not ranked:
            return self._fallback_only(classification, candidates, source_info)

        best = ranked[0]
        score = best.score
        suggested = self._as_suggested(best)

        auto_accept = score >= HIGH_CONFIDENCE
        use_provider_data = auto_accept or (
            score >= MEDIUM_CONFIDENCE and classification.source_kind in {"topic", "official_audio"}
        )

        if use_provider_data:
            final_artist = choose_non_empty(best.final_artist, candidates.parsed_artist)
            final_title = choose_non_empty(best.final_title, candidates.parsed_title)
            final_album = choose_non_empty(best.final_album, candidates.parsed_album_candidate)
            album_art = self._choose_album_art(classification.source_kind, source_info, best.album_art_url)
            return ResolvedMetadata(
                final_artist=final_artist,
                final_title=final_title,
                final_album=final_album,
                album_art_url=album_art,
                provider_used=best.provider,
                release_type=best.release_type,
                match_confidence=score,
                source_kind=classification.source_kind,
                source_confidence=classification.confidence,
                source_reasons=classification.reasons,
                parsed=self._parsed_dict(candidates),
                ambiguous=not auto_accept,
                suggested=suggested if not auto_accept else {},
            )

        final_artist = candidates.parsed_artist
        final_title = candidates.parsed_title
        final_album = candidates.parsed_album_candidate
        album_art = self._choose_album_art(classification.source_kind, source_info, best.album_art_url)

        return ResolvedMetadata(
            final_artist=final_artist,
            final_title=final_title,
            final_album=final_album,
            album_art_url=album_art,
            provider_used="fallback",
            release_type="unknown",
            match_confidence=score,
            source_kind=classification.source_kind,
            source_confidence=classification.confidence,
            source_reasons=classification.reasons,
            parsed=self._parsed_dict(candidates),
            ambiguous=True,
            suggested=suggested,
        )

    def preview(self, source_info: dict) -> Dict[str, str]:
        resolved = self.resolve(source_info, resolver_mode="balanced")
        return {
            "video_id": source_info.get("id", ""),
            "video_title": source_info.get("title", ""),
            "source_kind": resolved.source_kind,
            "source_confidence": round(resolved.source_confidence, 3),
            "parsed_artist": resolved.parsed.get("parsed_artist", ""),
            "parsed_title": resolved.parsed.get("parsed_title", ""),
            "parsed_album_candidate": resolved.parsed.get("parsed_album_candidate", ""),
            "suggested_artist": resolved.suggested.get("final_artist", resolved.final_artist),
            "suggested_title": resolved.suggested.get("final_title", resolved.final_title),
            "suggested_album": resolved.suggested.get("final_album", resolved.final_album),
            "provider_used": resolved.provider_used,
            "match_confidence": round(resolved.match_confidence, 3),
            "ambiguous": resolved.ambiguous,
        }

    def _search_all_providers(self, candidates) -> List[MetadataMatch]:
        matches = []
        for provider in self.providers:
            try:
                matches.extend(provider.search(candidates))
            except Exception:
                continue
        return matches

    def _rank_matches(self, candidates, classification, matches: List[MetadataMatch]) -> List[MetadataMatch]:
        for match in matches:
            match.score = score_match(candidates, classification, match)
        return sorted(matches, key=lambda item: item.score, reverse=True)

    def _choose_album_art(self, source_kind: str, source_info: dict, provider_art: str) -> str:
        youtube_thumb = choose_non_empty(source_info.get("thumbnail"))
        if source_kind in {"topic", "official_audio"}:
            return choose_non_empty(provider_art, youtube_thumb)
        return choose_non_empty(provider_art, youtube_thumb)

    def _parsed_dict(self, candidates) -> Dict[str, str]:
        return {
            "parsed_artist": candidates.parsed_artist,
            "parsed_title": candidates.parsed_title,
            "parsed_album_candidate": candidates.parsed_album_candidate,
            "channel_name": candidates.channel_name,
            "uploader": candidates.uploader,
            "video_title": candidates.video_title,
        }

    def _as_suggested(self, match: MetadataMatch) -> Dict[str, str]:
        return {
            "final_artist": match.final_artist,
            "final_title": match.final_title,
            "final_album": match.final_album,
            "album_art_url": match.album_art_url,
            "provider": match.provider,
            "release_type": match.release_type,
        }

    def _fallback_only(self, classification, candidates, source_info) -> ResolvedMetadata:
        return ResolvedMetadata(
            final_artist=candidates.parsed_artist,
            final_title=candidates.parsed_title,
            final_album=candidates.parsed_album_candidate,
            album_art_url=self._choose_album_art(classification.source_kind, source_info, ""),
            provider_used="fallback",
            release_type="unknown",
            match_confidence=0.0,
            source_kind=classification.source_kind,
            source_confidence=classification.confidence,
            source_reasons=classification.reasons,
            parsed=self._parsed_dict(candidates),
            ambiguous=False,
            suggested={},
        )

    def _manual_override(self, classification, candidates, override, source_info) -> ResolvedMetadata:
        final_artist = choose_non_empty(override.get("artist"), candidates.parsed_artist)
        final_title = choose_non_empty(override.get("title"), candidates.parsed_title)
        final_album = choose_non_empty(override.get("album"), candidates.parsed_album_candidate)
        album_art = self._choose_album_art(classification.source_kind, source_info, "")
        return ResolvedMetadata(
            final_artist=final_artist,
            final_title=final_title,
            final_album=final_album,
            album_art_url=album_art,
            provider_used="manual_override",
            release_type="manual",
            match_confidence=1.0,
            source_kind=classification.source_kind,
            source_confidence=classification.confidence,
            source_reasons=classification.reasons,
            parsed=self._parsed_dict(candidates),
            ambiguous=False,
            suggested={},
        )
