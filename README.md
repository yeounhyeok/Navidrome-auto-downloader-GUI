# Navidrome Auto Downloader GUI 🎵

이 프로젝트는 [Navidrome](https://www.navidrome.org/) 사용자를 위한 **자동 음악 다운로드 및 라이브러리 스캔 도구**입니다.
사용자는 웹 인터페이스(GUI)를 통해 간편하게 YouTube(또는 YouTube Music)의 앨범/플레이리스트 URL을 입력하고, 음악을 다운로드한 후 Navidrome 서버에 자동으로 스캔 요청을 보낼 수 있습니다.

This project is an **automated music downloader and library scanner** for [Navidrome](https://www.navidrome.org/) users.
Users can easily input a YouTube (or YouTube Music) album/playlist URL via a web interface (GUI), download the music, and automatically send a scan request to the Navidrome server.

---

## 🏗️ Architecture

이 시스템은 Docker 컨테이너 내에서 Flask 웹 서버와 Python downloader 파이프라인을 결합하여 동작합니다.

The system combines a Flask web server and a Python downloader pipeline inside Docker.

```ascii
+----------------+      +-------------------------+      +----------------------+
|  User Browser  | <--> |   Docker Container      | <--> |  External Services   |
+----------------+      | (Web App + Downloader)  |      +----------------------+
| - Input Form   |      | +---------------------+ |      | - YouTube (Audio)    |
| - Log Viewer   |      | | Python Web Server   | |      |                      |
|                |      | | (Flask App)         | |      | - MusicBrainz API    |
+----------------+      | +----------+----------+ |      | - Last.fm API        |
                        |            |            |      +----------------------+
                        |            v            |
                        | +---------------------+ |      +----------------------+
                        | | Python Downloader   | |      |  Host Volume Mount   |
                        | | (downloader.py)     | | ---> | /mnt/usb/media/Musics|
                        | +----------+----------+ |      +----------------------+
                        |            |            |
                        |            v            |
                        | +---------------------+ |
                        | | Resolver + Tools:   | |
                        | | yt-dlp, ffmpeg, curl| |
                        | +---------------------+ |
                        +-------------------------+
```

## ✨ Features (Pipeline)
현재 핵심 로직은 Python downloader 파이프라인(`downloader.py` + `metadata/*`)에 있으며, 다음과 같은 단계로 동작합니다.
The core logic now lives in a Python downloader pipeline (`downloader.py` + `metadata/*`) and works in the following stages.

1. **입력 및 준비 (Input & Preparation)**:
   - **폴더 관리 (Folder Management)**: 마운트된 볼륨을 자동으로 스캔하여 기존 폴더 목록을 드롭다운으로 제공합니다. 새 폴더를 생성하거나 기존 폴더를 선택할 수 있습니다.
   - **스마트 URL (Smart URL Recall)**: 기존 폴더를 선택하면 이전에 사용했던 YouTube URL이 자동으로 입력되고 잠금 처리되어, 실수 없이 간편하게 업데이트할 수 있습니다.
   - **Folder Management**: Scans mounted volumes to provide a dropdown of existing folders. You can create a new folder or select an existing one.
   - **Smart URL Recall**: Selecting an existing folder automatically fills and locks the previously used YouTube URL, ensuring error-free updates.

2. **자동화 파이프라인 (Automated Pipeline)**
   - **경로 생성 (Path Creation)**: Navidrome 마운트 경로에 자동으로 폴더를 생성합니다.
   - **오디오 수집 (Audio Ingestion)**: YouTube/YouTube Music은 오디오 소스로만 사용합니다.
   - **메타데이터 정규화 (Metadata Normalization)**:
     - Source classifier: `topic`, `official_audio`, `mv`, `live`, `performance`, `lyric`, `remix`, `cover`, `unknown`
     - Parsed candidates: YouTube title/channel/uploader/description에서 후보만 추출
     - External providers: 기본 `MusicBrainz`, 선택 `Last.fm`, 보조 훅 `Deezer`/`iTunes`
     - Matching/ranking: 문자열 유사도 + source kind + channel/artist 유사도로 canonical metadata 결정
   - **태그/파일명 (Tagging & Naming)**:
     - 최종 태그는 normalized metadata 기준으로 기록
     - 파일명은 안정적인 `Artist - Title.mp3` 규칙 사용
     - source URL/video ID 추적 태그를 함께 기록
   - **앨범 아트 (Album Art Policy)**:
     - `topic`/`official_audio`: YouTube thumbnail fallback 허용
     - `mv/live/performance/lyric/...`: 외부 앨범 커버 우선, 없을 때만 YouTube fallback
   - **중복 방지 (Duplicate Prevention)**: `downloaded.txt` 파일에 다운로드 기록을 저장하여, 이미 받은 곡은 건너뛰고 새로운 곡만 다운로드합니다. 따라서 유튜브 플레이리스트에 곡이 추가되었을 때, 동일한 URL로 다시 실행하면 **추가된 곡만 자동으로 다운로드**됩니다.
   - **플레이리스트 (Playlist)**: `.m3u` 파일을 자동 생성하여 Navidrome에서 즉시 인식 가능합니다.
   - **라이브러리 갱신 (Rescan)**: 작업 완료 후 Navidrome API를 호출하여 라이브러리를 자동 스캔합니다.

   - **Path Creation**: Automatically creates folders in the Navidrome mount path.
   - **Audio Ingestion**: Uses YouTube/YouTube Music as audio source only.
   - **Metadata Normalization**:
     - Source classifier: `topic`, `official_audio`, `mv`, `live`, `performance`, `lyric`, `remix`, `cover`, `unknown`
     - Candidate extraction from YouTube metadata only
     - External providers: `MusicBrainz` first, optional `Last.fm`, fallback hooks `Deezer`/`iTunes`
     - Match ranking: normalized string similarity + source kind + channel/artist cues
   - **Tagging & Naming**:
     - Final tags are written from canonical metadata
     - Stable file naming: `Artist - Title.mp3`
     - Source trace tags (`SOURCE_URL`, `YOUTUBE_VIDEO_ID`) are embedded
   - **Album Art Policy**:
     - `topic`/`official_audio`: YouTube thumbnail allowed as fallback
     - `mv/live/performance/lyric/...`: prefer external album art, fallback to YouTube only when needed
   - **Duplicate Prevention**: Records download history in `downloaded.txt` to skip already downloaded tracks. You can simply re-run the same playlist URL to **download only the newly added tracks**.
   - **Playlist**: Automatically generates `.m3u` files for instant Navidrome recognition.
   - **Rescan**: Triggers a Navidrome library scan via API upon completion.

---

## 🚀 Getting Started

### Prerequisites

- [Docker](https://www.docker.com/) & [Docker Compose](https://docs.docker.com/compose/)

### Installation & Run

#### Option 1: Use Docker Image (Recommended)
별도의 빌드 과정 없이 GitHub Container Registry에 올라온 이미지를 바로 사용할 수 있습니다.

You can use the image directly from the GitHub Container Registry without building it yourself.

1. **`docker-compose.yml` 작성 (Create `docker-compose.yml`)**
   ```yaml
   services:
     navidrome-downloader:
       image: ghcr.io/yeounhyeok/navidrome-auto-downloader-gui:latest
       container_name: navidrome-downloader
       ports:
         - "5000:5000"
       volumes:
         - /path/to/your/music:/music
       # Load environment variables from .env file
       env_file:
         - .env
       restart: unless-stopped
   ```

2. **환경 변수 설정 (Configure Environment Variables)**
   `.env.example` 파일을 복사하여 `.env` 파일을 생성하고, 본인의 Navidrome 정보를 입력하세요.
   
   Copy the `.env.example` file to `.env` and fill in your Navidrome details.

   ```bash
   # Download .env.example if you don't have the repo
   wget https://raw.githubusercontent.com/yeounhyeok/Navidrome-auto-downloader-GUI/main/.env.example -O .env
   
   # Edit .env file
   vi .env
   ```

3. **실행 (Run)**
   ```bash
   docker-compose up -d
   ```

#### Option 2: Build Manually (Developer)

1. **리포지토리 클론 (Clone Repository)**
   ```bash
   git clone https://github.com/yeounhyeok/Navidrome-auto-downloader-GUI.git
   cd Navidrome-auto-downloader-GUI
   ```

2. **환경 설정 (Configuration)**
   `.env.example` 파일을 `.env`로 복사하여 설정을 완료하세요.
   
   Copy `.env.example` to `.env` and configure your settings.

   ```bash
   cp .env.example .env
   vi .env
   ```

   `docker-compose.yml`에서 볼륨 경로를 수정하세요.
   
   Modify volume paths in `docker-compose.yml`.

   ```yaml
   volumes:
     - /path/to/your/music:/music
   ```

3. **실행 (Run)**
   ```bash
   docker-compose up --build -d
   ```

4. **접속 (Access)**
   웹 브라우저에서 `http://localhost:5000`으로 접속합니다.
   
   Access `http://localhost:5000` in your web browser.

---

## 📝 Usage

1. **Folder Name**: 앨범이나 아티스트 이름을 입력합니다. (예: `NewJeans - Get Up`)
   - Enter the album or artist name. This will be the folder name.
2. **YouTube URL**: 다운로드할 YouTube 동영상 또는 재생목록 URL을 입력합니다.
   - Enter the YouTube video or playlist URL to download.
3. **Review ambiguous metadata (optional)**:
   - 애매한 매칭이 감지되면 간단한 review 패널이 나타납니다.
   - Suggested metadata를 승인/수정해서 진행하거나, 외부 메타데이터 없이(local-only) 계속할 수 있습니다.
   - If ambiguous matches are detected, a lightweight review panel appears.
   - You can approve/edit suggestions or continue in local-only mode.
4. **Start Download**: 버튼을 누르면 다운로드가 시작되며, 하단 로그 창에서 진행 상황을 확인할 수 있습니다.
   - Click the button to start downloading. You can check the progress in the log window below.
5. 완료되면 `Process finished` 메시지가 뜨고, Navidrome에서 자동으로 라이브러리가 갱신됩니다.
   - Once completed, a `Process finished` message appears, and the Navidrome library is automatically updated.

---

## ⚙️ Metadata Config

`.env`에서 아래 값을 조정할 수 있습니다.
Configure these values in `.env`:

- `METADATA_PROVIDER_MUSICBRAINZ=true|false`: MusicBrainz provider on/off
- `METADATA_PROVIDER_LASTFM=true|false`: Last.fm provider on/off
- `METADATA_PROVIDER_DEEZER=true|false`: Deezer fallback hook on/off
- `METADATA_PROVIDER_ITUNES=true|false`: iTunes fallback hook on/off
- `LASTFM_API_KEY=`: Last.fm API key (optional, required only when enabled)
- `METADATA_HIGH_CONFIDENCE=0.78`: auto-accept threshold
- `METADATA_MEDIUM_CONFIDENCE=0.62`: medium confidence threshold
- `METADATA_REQUEST_TIMEOUT=5`: provider API timeout (seconds)
- `RETAG_DUPLICATES=true|false`: 기존 중복 곡도 재다운로드 없이 재태깅/리네임 수행

Fallback behavior:
- Provider lookup 실패 시 파이프라인은 중단되지 않고 parsed YouTube metadata로 계속 진행합니다.
- Cover art를 못 찾으면 가능한 fallback(YouTube thumbnail)을 사용합니다.
- `local_only` 모드에서는 외부 provider 없이 로컬 파싱 정보로만 태깅합니다.

---

## 🔍 Before / After Examples

- Official audio / topic upload:
  - Before: YouTube title noise가 그대로 태그에 들어가는 경우가 있음
  - After: canonical artist/title/album 우선, 안정적 파일명/태그

- MV upload:
  - Before: MV 썸네일/제목 문자열이 메타데이터로 섞임
  - After: 외부 provider 기반 메타데이터 우선, 앨범 커버 우선 정책 적용

- Live/performance upload:
  - Before: live/performance 텍스트가 track title에 잔류
  - After: source classifier가 비정규 소스를 감지하고, 매칭 신뢰도에 따라 ambiguous review 또는 fallback 처리

---

## 🛠️ Tech Stack

- **Backend**: Python (Flask)
- **Frontend**: HTML5, JavaScript (Fetch API for streaming logs)
- **Core Tools**: Bash Script, yt-dlp, ffmpeg, curl
- **Infrastructure**: Docker

## 📄 License

MIT License
