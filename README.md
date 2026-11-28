# YouTube Video Trimmer

A small FastAPI web app that accepts a YouTube URL and start/end timestamps, downloads the source using `yt-dlp`, trims it with FFmpeg, and returns an MP4 file.

## Features

- YouTube URL input
- Start/end timestamps in `HH:MM:SS`, `MM:SS`, or seconds
- Default stream-copy mode to avoid re-encoding
- Optional frame-accurate mode (re-encodes with H.264/AAC)
- Simple responsive web interface
- Docker deployment support

## Important

Use this application only for videos you own or are authorized to download and edit. You are responsible for complying with YouTube's Terms of Service, copyright law, and any applicable permissions. Download availability can change, and some videos may be unavailable due to restrictions.

"Original quality" means the stream-copy mode does not re-encode the downloaded audio/video streams. It does not increase source quality. Stream-copy cuts may start/end at nearby keyframes; use Accurate mode when exact cut points matter, with the trade-off of re-encoding.

## Run locally

Requirements: Python 3.10+ and FFmpeg installed and available on your PATH.

```bash
git clone https://github.com/YOUR_USERNAME/youtube-video-trimmer.git
cd youtube-video-trimmer

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000

## Deploy with Docker

```bash
docker build -t youtube-video-trimmer .
docker run --rm -p 8000:8000 youtube-video-trimmer
```

## Deploy to a container host

1. Push this repository to GitHub.
2. Create a new Web Service from the repository on a host that supports Docker.
3. Select the included `Dockerfile`.
4. Set the service port to `8000` if the platform requires an explicit port.
5. Deploy and open the generated public URL.

A host must permit FFmpeg, outbound access to YouTube, and sufficiently large temporary disk space and request timeouts. Many free hosting tiers sleep, limit disk/CPU, or terminate long requests, so they may not reliably process large videos. Temporary files are deleted after the response completes.

## API

`POST /api/trim`

```json
{
  "url": "https://www.youtube.com/watch?v=VIDEO_ID",
  "start": "00:01:20",
  "end": "00:02:45",
  "mode": "copy"
}
```

Set `mode` to `accurate` for re-encoded, more precise cuts.

## Notes

- Maximum requested clip length is 30 minutes.
- This starter project is intended for personal/small-scale use, not an unrestricted public download service.
- Before making it publicly accessible to other users, add authentication, rate limiting, per-user quotas, stronger abuse controls, and a job queue.
