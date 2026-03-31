import os
import re
from difflib import SequenceMatcher


NOISE_TOKENS = [
    "official video",
    "official music video",
    "official audio",
    "mv",
    "m/v",
    "lyric video",
    "lyrics",
    "performance video",
    "live clip",
]


def normalize_text(text: str) -> str:
    text = (text or "").lower().strip()
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\([^\)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def cleanup_title(title: str) -> str:
    raw = (title or "").strip()
    lowered = raw.lower()
    for token in NOISE_TOKENS:
        lowered = lowered.replace(token, "")
    lowered = re.sub(r"(^|\s)mv($|\s|\)|\])", " ", lowered, flags=re.IGNORECASE)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered if lowered else raw


def split_artist_title(title: str):
    title = (title or "").strip()
    for sep in [" - ", " | ", " – ", " — ", ": "]:
        if sep in title:
            artist, song = title.split(sep, 1)
            return artist.strip(), cleanup_title(song.strip())
    return "", cleanup_title(title)


def similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio()


def sanitize_filename(value: str) -> str:
    value = re.sub(r"[\\/:*?\"<>|]", "_", (value or "").strip())
    value = re.sub(r"\s+", " ", value).strip().strip(".")
    return value or "Unknown"


def choose_non_empty(*values: str) -> str:
    for value in values:
        if value and str(value).strip():
            return str(value).strip()
    return ""


def env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}
