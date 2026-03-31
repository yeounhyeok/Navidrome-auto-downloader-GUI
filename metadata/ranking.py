from metadata.models import MetadataCandidates, MetadataMatch, SourceClassification
from metadata.utils import similarity


def score_match(
    candidates: MetadataCandidates,
    classification: SourceClassification,
    match: MetadataMatch,
) -> float:
    title_sim = similarity(candidates.parsed_title, match.final_title)
    artist_sim = similarity(candidates.parsed_artist, match.final_artist)
    channel_artist_sim = max(
        similarity(candidates.channel_name, match.final_artist),
        similarity(candidates.uploader, match.final_artist),
    )

    score = (title_sim * 0.5) + (artist_sim * 0.35) + (channel_artist_sim * 0.1)
    score += match.confidence_hint * 0.05

    if classification.source_kind in {"topic", "official_audio"}:
        score += 0.05
    if classification.source_kind in {"mv", "live", "performance", "lyric", "cover"}:
        score -= 0.03
    if classification.source_kind == "remix" and "remix" not in (match.final_title or "").lower():
        score -= 0.08
    if match.album_art_url:
        score += 0.03

    return max(0.0, min(score, 1.0))
