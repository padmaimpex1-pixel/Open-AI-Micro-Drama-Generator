import asyncio
import os
import tempfile
from pathlib import Path
from typing import List, Optional

import httpx


async def download_video(url: str, dest_path: str) -> str:
    """Download a video from a URL to a local path. Returns the path."""
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            f.write(resp.content)
    return dest_path


async def download_file(url: str, dest_path: str) -> str:
    """Download any file from URL to a local path. Returns the path."""
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            f.write(resp.content)
    return dest_path


async def concatenate_videos(
    video_paths: List[str],
    output_path: str,
    background_music_url: str = "",
    music_volume: float = 0.8,
) -> str:
    """
    Concatenate multiple video files into one using moviepy.
    video_paths: list of local file paths or URLs
    output_path: local path for the output video
    Returns the output_path.
    """
    # Resolve URLs to local paths
    local_paths = []
    temp_files = []

    for i, vp in enumerate(video_paths):
        if vp.startswith("http://") or vp.startswith("https://"):
            tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            tmp.close()
            await download_video(vp, tmp.name)
            local_paths.append(tmp.name)
            temp_files.append(tmp.name)
        else:
            local_paths.append(vp)

    music_path: Optional[str] = None
    if background_music_url:
        if background_music_url.startswith("http://") or background_music_url.startswith("https://"):
            suffix = Path(background_music_url).suffix or ".mp3"
            tmp_music = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
            tmp_music.close()
            await download_file(background_music_url, tmp_music.name)
            music_path = tmp_music.name
            temp_files.append(tmp_music.name)
        else:
            music_path = background_music_url

    # Run moviepy concatenation in a thread executor to avoid blocking
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        None,
        _concat_sync,
        local_paths,
        output_path,
        music_path,
        music_volume,
    )

    # Clean up temp files
    for tf in temp_files:
        Path(tf).unlink(missing_ok=True)

    return output_path


async def create_placeholder_video(
    output_path: str,
    duration: float = 5.0,
    size: tuple[int, int] = (1280, 720),
    color: tuple[int, int, int] = (26, 26, 46),
) -> str:
    """Create a plain placeholder video clip for sandbox/demo mode."""
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        None,
        _create_placeholder_sync,
        output_path,
        duration,
        size,
        color,
    )
    return output_path


def _concat_sync(
    video_paths: List[str],
    output_path: str,
    background_music_path: Optional[str] = None,
    music_volume: float = 0.8,
) -> None:
    """Synchronous moviepy concatenation (runs in thread executor)."""
    try:
        from moviepy.editor import AudioFileClip, CompositeAudioClip, VideoFileClip, concatenate_videoclips
    except ImportError:
        from moviepy import AudioFileClip, CompositeAudioClip, VideoFileClip, concatenate_videoclips

    clips = []
    final = None
    bg_audio = None
    try:
        for path in video_paths:
            clip = VideoFileClip(path)
            clips.append(clip)

        if not clips:
            raise ValueError("No video clips to concatenate")

        final = clips[0] if len(clips) == 1 else concatenate_videoclips(clips, method="compose")

        if background_music_path:
            bg_audio = AudioFileClip(background_music_path)
            if hasattr(bg_audio, "with_volume_scaled"):
                bg_audio = bg_audio.with_volume_scaled(music_volume)
            else:
                bg_audio = bg_audio.volumex(music_volume)
            if hasattr(bg_audio, "with_duration"):
                bg_audio = bg_audio.with_duration(final.duration)
            else:
                bg_audio = bg_audio.set_duration(final.duration)
            if final.audio is not None:
                mixed_audio = CompositeAudioClip([final.audio, bg_audio])
            else:
                mixed_audio = bg_audio
            if hasattr(final, "with_audio"):
                final = final.with_audio(mixed_audio)
            else:
                final = final.set_audio(mixed_audio)

        final.write_videofile(
            output_path,
            codec="libx264",
            audio_codec="aac",
            logger=None,
        )
    finally:
        if bg_audio is not None:
            bg_audio.close()
        if final is not None and len(clips) != 1:
            final.close()
        for clip in clips:
            clip.close()


def _create_placeholder_sync(
    output_path: str,
    duration: float,
    size: tuple[int, int],
    color: tuple[int, int, int],
) -> None:
    try:
        from moviepy.editor import ColorClip
    except ImportError:
        from moviepy import ColorClip

    clip = ColorClip(size=size, color=color, duration=duration)
    try:
        clip.write_videofile(
            output_path,
            fps=24,
            codec="libx264",
            audio=False,
            logger=None,
        )
    finally:
        clip.close()
