import argparse
import hashlib
import json
import os
import signal
import sys
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlencode

import requests
from yt_dlp import YoutubeDL
from mutagen.id3 import ID3

from metadata.resolver import MetadataResolver
from metadata.tagging import write_normalized_tags
from metadata.utils import sanitize_filename


def log(message: str) -> None:
    print(message, flush=True)


class QuietYdlLogger:
    def debug(self, msg):
        return None

    def info(self, msg):
        return None

    def warning(self, msg):
        return None

    def error(self, msg):
        # Keep hard extractor errors visible.
        log(f"[yt-dlp] {msg}")


def ydl_common_options() -> Dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "logger": QuietYdlLogger(),
        # New yt-dlp expects dict format: {runtime: {config}}.
        "js_runtimes": {"node": {}, "deno": {}},
        # Enable remote EJS component to reduce JS challenge warnings/issues.
        "remote_components": ["ejs:github"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download and normalize YouTube audio metadata.")
    parser.add_argument("folder_name")
    parser.add_argument("youtube_url")
    parser.add_argument(
        "--resolver-mode",
        default="balanced",
        choices=["balanced", "local_only"],
        help="balanced: use external providers + fallback, local_only: skip providers",
    )
    parser.add_argument(
        "--overrides-json",
        default="{}",
        help="JSON map by video_id with fields artist/title/album",
    )
    parser.add_argument(
        "--preview-only",
        action="store_true",
        help="Only resolve metadata previews without downloading",
    )
    parser.add_argument(
        "--preview-limit",
        type=int,
        default=10,
    )
    return parser.parse_args()


def build_target_dir(folder_name: str) -> Path:
    base_dir = os.environ.get("BASE_DIR", "/music")
    return Path(base_dir) / folder_name


def ensure_target_dir(target_dir: Path, source_url: str) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "playlist_url.txt").write_text(source_url, encoding="utf-8")


def load_archive(archive_path: Path) -> set:
    if not archive_path.exists():
        return set()
    return {line.strip() for line in archive_path.read_text(encoding="utf-8").splitlines() if line.strip()}


def append_archive(archive_path: Path, video_id: str) -> None:
    with archive_path.open("a", encoding="utf-8") as archive_file:
        archive_file.write(f"{video_id}\n")


def _flatten_entries(info: Dict) -> List[Dict]:
    if not info:
        return []
    entries = info.get("entries")
    if not entries:
        return [info]

    flattened: List[Dict] = []
    for entry in entries:
        if not entry:
            continue
        flattened.extend(_flatten_entries(entry))
    return flattened


def list_entries(source_url: str) -> List[Dict]:
    # Avoid extract_flat=True because YouTube Music album/playlist URLs can
    # return only the container id (e.g. OLAK...) and break per-track download.
    options = {**ydl_common_options(), "skip_download": True}
    with YoutubeDL(options) as ydl:
        info = ydl.extract_info(source_url, download=False)

    return _flatten_entries(info)


def resolve_video_url(entry: Dict) -> str:
    original_url = entry.get("webpage_url") or entry.get("url")
    if original_url and original_url.startswith("http"):
        return original_url

    video_id = entry.get("id")
    if entry.get("ie_key") == "Youtube" or video_id:
        return f"https://www.youtube.com/watch?v={video_id}"

    return original_url or ""


def extract_detail(video_url: str) -> Dict:
    options = {**ydl_common_options(), "skip_download": True}
    with YoutubeDL(options) as ydl:
        return ydl.extract_info(video_url, download=False) or {}


def download_audio(video_url: str, temp_dir: Path) -> Path:
    before = {path.resolve() for path in temp_dir.glob("*.mp3")}
    options = {
        **ydl_common_options(),
        "noplaylist": True,
        "format": "bestaudio/best",
        "outtmpl": str(temp_dir / "%(id)s.%(ext)s"),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "0",
            }
        ],
    }

    with YoutubeDL(options) as ydl:
        ydl.extract_info(video_url, download=True)

    after = [path for path in temp_dir.glob("*.mp3") if path.resolve() not in before]
    if after:
        return max(after, key=lambda p: p.stat().st_mtime)

    # Fallback: if file was rewritten in-place, pick newest mp3 in temp dir.
    existing = list(temp_dir.glob("*.mp3"))
    if existing:
        return max(existing, key=lambda p: p.stat().st_mtime)
    raise FileNotFoundError(f"Downloaded file not found for {video_url}")


def choose_final_path(target_dir: Path, artist: str, title: str, video_id: str) -> Path:
    base_name = sanitize_filename(f"{artist} - {title}")
    candidate = target_dir / f"{base_name}.mp3"
    if not candidate.exists():
        return candidate
    return target_dir / f"{base_name} ({video_id[:8]}).mp3"


def build_video_id_index(target_dir: Path) -> Dict[str, Path]:
    index: Dict[str, Path] = {}
    for track in target_dir.glob("*.mp3"):
        try:
            tags = ID3(track.as_posix())
            frames = tags.getall("TXXX:YOUTUBE_VIDEO_ID")
            if not frames:
                continue
            value = str(frames[0].text[0]).strip() if frames[0].text else ""
            if value:
                index[value] = track
        except Exception:
            continue
    return index


def write_m3u(target_dir: Path, folder_name: str) -> None:
    tracks = sorted(path.name for path in target_dir.glob("*.mp3"))
    playlist_path = target_dir / f"{folder_name}.m3u"
    playlist_path.write_text("\n".join(tracks), encoding="utf-8")


def try_fix_permissions(target_dir: Path) -> None:
    try:
        os.system(f"chown -R 1000:1000 {target_dir} >/dev/null 2>&1")
        os.system(f"chmod -R 755 {target_dir} >/dev/null 2>&1")
    except Exception:
        pass


def request_navidrome_rescan() -> None:
    nd_url = os.environ.get("ND_URL", "").strip()
    nd_user = os.environ.get("ND_USER", "").strip()
    nd_pass = os.environ.get("ND_PASS", "").strip()
    if not nd_url or not nd_user or not nd_pass:
        log("Navidrome env is not configured. Skipping rescan.")
        return

    salt = hashlib.md5(os.urandom(16)).hexdigest()[:10]
    token = hashlib.md5(f"{nd_pass}{salt}".encode("utf-8")).hexdigest()
    params = {
        "u": nd_user,
        "t": token,
        "s": salt,
        "v": "1.16.1",
        "c": "yt-script",
    }
    scan_url = f"{nd_url.rstrip('/')}/rest/startScan.view?{urlencode(params)}"

    try:
        resp = requests.get(scan_url, timeout=8)
        if resp.ok:
            log("Rescan triggered successfully!")
        else:
            log(f"Failed to trigger rescan (status {resp.status_code}).")
    except Exception as exc:
        log(f"Failed to trigger rescan: {exc}")


def preview_metadata(url: str, limit: int = 10) -> List[Dict]:
    resolver = MetadataResolver()
    previews = []
    entries = list_entries(url)[: max(limit, 1)]
    for entry in entries:
        video_url = resolve_video_url(entry)
        if not video_url:
            continue
        try:
            detail = extract_detail(video_url)
            previews.append(resolver.preview(detail))
        except Exception:
            continue
    return previews


def run_download(
    folder_name: str,
    source_url: str,
    resolver_mode: str,
    overrides: Dict[str, Dict[str, str]],
) -> int:
    target_dir = build_target_dir(folder_name)
    ensure_target_dir(target_dir, source_url)
    temp_dir = target_dir / ".tmp_download"
    temp_dir.mkdir(parents=True, exist_ok=True)
    archive_path = target_dir / "downloaded.txt"
    archive = load_archive(archive_path)
    retag_duplicates = os.environ.get("RETAG_DUPLICATES", "true").strip().lower() in {"1", "true", "yes", "on"}
    resolver = MetadataResolver()
    video_id_index = build_video_id_index(target_dir)

    log("------------------------------------------")
    log(f"Process Start: {folder_name}")
    log("Resolving playlist/video entries...")

    entries = list_entries(source_url)
    if not entries:
        log("No entries found. Check URL.")
        return 1

    downloaded_count = 0
    failed_count = 0

    for index, entry in enumerate(entries, start=1):
        video_url = resolve_video_url(entry)
        if not video_url:
            log(f"[{index}] Skipped entry with no video URL.")
            continue

        try:
            detail = extract_detail(video_url)
        except Exception as exc:
            log(f"[{index}] Failed to extract detail: {exc}")
            failed_count += 1
            continue

        video_id = detail.get("id", "")
        if not video_id:
            log(f"[{index}] Skipped entry missing video ID.")
            failed_count += 1
            continue
        if video_id in archive:
            if not retag_duplicates:
                log(f"[{index}] Skip duplicate ({video_id}).")
                continue
            existing = video_id_index.get(video_id)
            if not existing or not existing.exists():
                log(f"[{index}] Skip duplicate ({video_id}) - existing file not found for retag.")
                continue

            resolved = resolver.resolve(
                detail,
                override=overrides.get(video_id),
                resolver_mode=resolver_mode,
            )
            final_path = choose_final_path(
                target_dir,
                resolved.final_artist,
                resolved.final_title,
                video_id,
            )
            if existing.resolve() != final_path.resolve():
                if final_path.exists():
                    final_path = choose_final_path(
                        target_dir,
                        resolved.final_artist,
                        resolved.final_title,
                        f"{video_id}_retag",
                    )
                existing.replace(final_path)
                existing = final_path
            write_normalized_tags(existing.as_posix(), resolved, video_url, video_id)
            video_id_index[video_id] = existing
            log(
                f"[{index}] Retagged duplicate: {existing.name} "
                f"(provider={resolved.provider_used}, source_kind={resolved.source_kind}, confidence={resolved.match_confidence:.2f})"
            )
            continue

        log(f"[{index}] Downloading audio: {detail.get('title', video_id)}")
        try:
            downloaded_path = download_audio(video_url, temp_dir)
        except Exception as exc:
            log(f"[{index}] Download failed ({video_id}): {exc}")
            failed_count += 1
            continue

        resolved = resolver.resolve(
            detail,
            override=overrides.get(video_id),
            resolver_mode=resolver_mode,
        )
        final_path = choose_final_path(
            target_dir,
            resolved.final_artist,
            resolved.final_title,
            video_id,
        )
        downloaded_path.replace(final_path)
        write_normalized_tags(final_path.as_posix(), resolved, video_url, video_id)
        video_id_index[video_id] = final_path

        if resolved.ambiguous:
            log(
                f"[{index}] Ambiguous match ({resolved.match_confidence:.2f}) "
                f"source={resolved.source_kind} parsed='{resolved.parsed.get('parsed_artist')} - {resolved.parsed.get('parsed_title')}' "
                f"suggested='{resolved.suggested.get('final_artist', '')} - {resolved.suggested.get('final_title', '')}'"
            )

        append_archive(archive_path, video_id)
        archive.add(video_id)
        downloaded_count += 1
        log(
            f"[{index}] Saved: {final_path.name} "
            f"(provider={resolved.provider_used}, source_kind={resolved.source_kind}, confidence={resolved.match_confidence:.2f})"
        )

    write_m3u(target_dir, folder_name)
    try_fix_permissions(target_dir)
    log("Sending Rescan Request to Navidrome...")
    request_navidrome_rescan()
    log("------------------------------------------")
    log(f"All tasks completed: {target_dir} (downloaded={downloaded_count}, failed={failed_count})")
    if downloaded_count == 0 and failed_count > 0:
        return 1
    if failed_count > 0:
        return 2
    return 0


def _handle_term(signum, frame):
    log("Received termination signal. Exiting downloader.")
    sys.exit(130)


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_term)
    signal.signal(signal.SIGINT, _handle_term)
    args = parse_args()

    try:
        overrides = json.loads(args.overrides_json or "{}")
    except json.JSONDecodeError:
        overrides = {}

    if args.preview_only:
        result = preview_metadata(args.youtube_url, args.preview_limit)
        print(json.dumps(result), flush=True)
        return 0

    return run_download(
        folder_name=args.folder_name,
        source_url=args.youtube_url,
        resolver_mode=args.resolver_mode,
        overrides=overrides if isinstance(overrides, dict) else {},
    )


if __name__ == "__main__":
    raise SystemExit(main())
