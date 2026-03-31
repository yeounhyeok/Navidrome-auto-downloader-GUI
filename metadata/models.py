from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class SourceClassification:
    source_kind: str
    confidence: float
    reasons: List[str] = field(default_factory=list)


@dataclass
class MetadataCandidates:
    parsed_artist: str
    parsed_title: str
    parsed_album_candidate: str
    channel_name: str
    uploader: str
    video_title: str
    description_hints: List[str] = field(default_factory=list)


@dataclass
class MetadataMatch:
    provider: str
    final_artist: str
    final_title: str
    final_album: str
    album_art_url: str
    release_type: str
    confidence_hint: float = 0.0
    extra: Dict[str, str] = field(default_factory=dict)
    score: float = 0.0


@dataclass
class ResolvedMetadata:
    final_artist: str
    final_title: str
    final_album: str
    album_art_url: str
    provider_used: str
    release_type: str
    match_confidence: float
    source_kind: str
    source_confidence: float
    source_reasons: List[str]
    parsed: Dict[str, str]
    ambiguous: bool
    suggested: Dict[str, str] = field(default_factory=dict)

