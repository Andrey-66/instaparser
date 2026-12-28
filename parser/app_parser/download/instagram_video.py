"""Match Instagram video metadata to one requested story or reel."""
import base64
import json
import logging
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from selenium.common.exceptions import WebDriverException

from app_parser.utils.media_check import ensure_faststart

logger = logging.getLogger(__name__)


def find_video(node, user, media_id):
    if isinstance(node, dict):
        ids = [str(node.get(k, "")).split("_")[0] for k in ("pk", "id", "media_id")]
        owner = node.get("user") or node.get("owner") or {}
        if user is None:
            matches = media_id in (node.get("code"), node.get("shortcode"))
        else:
            username = owner.get("username") if isinstance(owner, dict) else None
            matches = media_id in ids and (not username or username.lower() == user.lower())
        if matches:
            versions = node.get("video_versions") or node.get("video_resources") or []
            versions = [v for v in versions if isinstance(v, dict)]
            for version in sorted(versions, key=lambda v: v.get("width") or 0, reverse=True):
                url = version.get("url") or version.get("src")
                if url:
                    return url
            if node.get("video_url"):
                return node["video_url"]
        node = node.values()
    elif not isinstance(node, list):
        return None
    for child in node:
        url = find_video(child, user, media_id)
        if url:
            return url


def network_json(driver, pending):
    for entry in driver.get_log("performance"):
        event = json.loads(entry["message"])["message"]
        params = event["params"]
        rid = params.get("requestId")
        if event["method"] == "Network.responseReceived":
            response = params["response"]
            host = urlsplit(response["url"]).hostname or ""
            if host.endswith(".instagram.com") and "json" in response["mimeType"]:
                pending.add(rid)
        elif event["method"] == "Network.loadingFinished" and rid in pending:
            pending.remove(rid)
            try:
                result = driver.execute_cdp_cmd("Network.getResponseBody", {"requestId": rid})
                raw = result["body"]
                if result["base64Encoded"]:
                    raw = base64.b64decode(raw).decode()
                yield from raw.splitlines()
            except (ValueError, WebDriverException):
                # Chrome may already have evicted a response.
                continue


def capture(driver, user, media_id):
    pending = set()
    clicked = False
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        scripts = driver.execute_script("""
            return Array.from(document.querySelectorAll('script[type="application/json"]'))
                .map(el => el.textContent).filter(text => text.includes(arguments[0]));
        """, media_id)
        for source, texts in (("embedded", scripts), ("network", network_json(driver, pending))):
            for raw in texts:
                if media_id not in raw:
                    continue
                try:
                    node = json.loads(raw.removeprefix("for (;;);"))
                except ValueError:
                    continue
                url = find_video(node, user, media_id)
                if url:
                    logger.info("Instagram %s matched via %s JSON", media_id, source)
                    return url
        if user and not clicked:
            clicked = driver.execute_script("""
                const el = [...document.querySelectorAll('button,div[role=button],span')]
                  .find(e => e.offsetWidth && /^(view story|посмотреть историю)$/i.test(e.innerText.trim()));
                if (el) el.click();
                return Boolean(el);
            """)
        time.sleep(0.5)
    return None


def save(url, media_id, output):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith((".cdninstagram.com", ".fbcdn.net")):
        raise ValueError("unexpected media host")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        path = Path(temp) / "story.mp4"
        with requests.get(url, stream=True, timeout=25, allow_redirects=False) as response:
            logger.info("Instagram media %s: HTTP %s", media_id, response.status_code)
            if response.status_code != 200:
                return False
            with path.open("wb") as file:
                for chunk in response.iter_content(65536):
                    if file.tell() + len(chunk) > 50 * 1024 * 1024:
                        raise ValueError("over size limit")
                    file.write(chunk)
        check = subprocess.run(["ffmpeg", "-threads", "1", "-nostdin", "-hide_banner", "-xerror", "-protocol_whitelist",
                                "file", "-f", "mov", "-i", str(path), "-map", "0:v:0", "-map",
                                "0:a:0?", "-f", "null", "-"], capture_output=True, timeout=90)
        if check.returncode or not re.search(rb"frame=\s*[1-9]", check.stderr):
            logger.warning("Video decode failed for %s", media_id)
            return False
        logger.info("Verified %s: %d bytes, audio=%s", media_id, path.stat().st_size, b"Audio:" in check.stderr)
        ensure_faststart(str(path))
        path.replace(output / f"{media_id}.mp4")
        return True


def instagram_video_download(driver, page_url, folder, media_type):
    path = urlsplit(page_url).path
    pattern = r"/stories/([\w.]+)/([0-9]+)/?" if media_type == "story" else r"/(?:[\w.]+/)?reel/([\w-]+)/?"
    match = re.fullmatch(pattern, path, re.ASCII)
    if not match:
        return False
    user = match[1] if media_type == "story" else None
    media_id = match.groups()[-1]
    try:
        # Drop events from earlier pages in this long-lived browser session.
        driver.get_log("performance")
        driver.get("https://www.instagram.com" + path)
        url = capture(driver, user, media_id)
        if url:
            return save(url, media_id, Path(folder))
        logger.info("No matching Instagram video for %s", media_id)
    except (OSError, ValueError, WebDriverException, subprocess.TimeoutExpired) as exc:
        # CDN links may contain signed parameters.
        logger.warning("Instagram video %s failed: %s", media_id, type(exc).__name__)
    return False
