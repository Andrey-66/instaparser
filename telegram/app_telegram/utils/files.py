import logging
import shutil
import subprocess
from contextlib import suppress
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe

logger = logging.getLogger(__name__)

def delete_directory(path):
    with suppress(FileNotFoundError):
        shutil.rmtree(path)
        logger.info(f'Директория {path} удалена')


def validate_media(path):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError(f'Empty or invalid media: {path}')
    limit_mb = 10 if path.suffix.lower() == '.jpg' else 50
    if path.stat().st_size > limit_mb * 1024 * 1024:
        raise ValueError(f'Media exceeds {limit_mb} MiB: {path}')
    # Decode one frame. A video container can contain only audio or be a failed download.
    result = subprocess.run(
        [get_ffmpeg_exe(), '-nostdin', '-v', 'error', '-xerror', '-threads', '1',
         '-protocol_whitelist', 'file', '-i', str(path), '-map', '0:v:0',
         '-frames:v', '1', '-vf', 'scale=1:1', '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1'],
        capture_output=True, timeout=30,
    )
    if result.returncode or not result.stdout:
        raise ValueError(f'Cannot decode media: {path}')


def prepare_content(file_path, media_type):
    directory = Path(file_path or '')
    if directory.parent != Path('content') or directory.name == '..' or directory.is_symlink():
        raise ValueError(f'Invalid content path: {directory}')
    files = sorted(directory.iterdir())
    photos = [p for p in files if p.suffix.lower() == '.jpg']
    videos = [p for p in files if p.suffix.lower() == '.mp4']
    if not (photos or videos) or (media_type == 'reel' and not videos):
        raise ValueError(f'Missing media for {media_type}: {directory}')
    for path in photos + videos:
        if path.name.startswith(('temp_', 'tmp_')) or path.name.endswith('.tmp.mp4'):
            raise ValueError(f'Unfinished download: {path}')
        validate_media(path)
    caption_file = next((p for p in files if p.suffix.lower() == '.txt'), None)
    caption = caption_file.read_text(encoding='utf-8').strip() if caption_file else ''
    return photos, videos, caption
