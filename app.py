import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
import yt_dlp
import subprocess

app = FastAPI(title="YouTube Video Trimmer", version="1.0.0")
app.mount("/static", StaticFiles(directory="static"), name="static")

MAX_CLIP_SECONDS = 60 * 30  # Maximum requested clip length: 30 minutes

class TrimRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    start: str
    end: str
    mode: str = "copy"  # "copy" preserves encoded streams; "accurate" re-encodes for precise cuts

def parse_timestamp(value: str) -> float:
    """Accept SS, MM:SS, or HH:MM:SS timestamps."""
    parts = value.strip().split(":")
    if not 1 <= len(parts) <= 3:
        raise ValueError("Use SS, MM:SS, or HH:MM:SS.")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        raise ValueError("Timestamp must contain numbers only.")
    if any(n < 0 for n in nums) or any(n >= 60 for n in nums[:-1]):
        raise ValueError("Invalid timestamp.")
    if len(nums) == 1:
        return nums[0]
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    return nums[0] * 3600 + nums[1] * 60 + nums[2]

def validate_youtube_url(url: str) -> None:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    allowed = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtube-nocookie.com"}
    if parsed.scheme not in {"http", "https"} or host not in allowed:
        raise ValueError("Please enter a valid YouTube video URL.")

@app.get("/")
def home():
    from fastapi.responses import HTMLResponse
    return HTMLResponse(Path("static/index.html").read_text(encoding="utf-8"))

@app.post("/api/trim")
def trim_video(request: TrimRequest):
    try:
        validate_youtube_url(request.url)
        start = parse_timestamp(request.start)
        end = parse_timestamp(request.end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if end <= start:
        raise HTTPException(status_code=400, detail="End time must be after start time.")
    if end - start > MAX_CLIP_SECONDS:
        raise HTTPException(status_code=400, detail="Maximum clip length is 30 minutes.")
    if request.mode not in {"copy", "accurate"}:
        raise HTTPException(status_code=400, detail="Invalid trimming mode.")

    workdir = Path(tempfile.mkdtemp(prefix="yt-trimmer-"))
    source_template = str(workdir / "source.%(ext)s")

    ydl_opts = {
        "format": "bv*+ba/b",
        "outtmpl": source_template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(request.url, download=True)
            duration = info.get("duration")
        candidates = [p for p in workdir.iterdir() if p.is_file() and p.name.startswith("source.")]
        if not candidates:
            raise RuntimeError("The source video could not be downloaded.")
        source = candidates[0]
        if duration is not None and end > duration:
            raise ValueError(f"End time exceeds video duration ({duration:.0f} seconds).")

        output = workdir / "trimmed.mp4"
        clip_duration = end - start

        if request.mode == "copy":
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-ss", str(start), "-i", str(source), "-t", str(clip_duration),
                "-map", "0:v?", "-map", "0:a?", "-c", "copy",
                "-avoid_negative_ts", "make_zero", str(output)
            ]
        else:
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-ss", str(start), "-i", str(source), "-t", str(clip_duration),
                "-map", "0:v?", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k", str(output)
            ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if result.returncode != 0 or not output.exists() or output.stat().st_size == 0:
            raise RuntimeError(result.stderr[-1500:] or "FFmpeg could not create the clip.")

        return FileResponse(
            output,
            media_type="video/mp4",
            filename="trimmed-video.mp4",
            background=BackgroundTask(shutil.rmtree, workdir, ignore_errors=True),
        )
    except ValueError as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc))
    except yt_dlp.utils.DownloadError as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(status_code=422, detail=f"Download failed: {str(exc)[:500]}")
    except Exception as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(exc)[:700]}")
