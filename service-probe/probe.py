"""Run isolated public Instagram downloader probes. No parser or bot credentials."""
import argparse
import ipaddress
import json
import re
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

SITES = {
    "iqsaved": "iqsaved.com",
    "fastdl": "fastdl.app",
    "sssinstagram": "sssinstagram.com",
    "snapinsta": "snapinsta.app",
    "saveinsta": "saveinsta.app",
    "storysaver": "storysaver.net",
}
MAX_BYTES = 50 * 1024 * 1024


def parse_target(value):
    url = urlsplit(value)
    if url.scheme != "https" or url.netloc not in ("www.instagram.com", "instagram.com"):
        raise argparse.ArgumentTypeError("Use a public https://www.instagram.com/ URL")
    story = re.fullmatch(r"/stories/([\w.]+)/([0-9]+)/?", url.path, re.ASCII)
    if story:
        return "stories", story[1], story[2], "https://www.instagram.com" + url.path
    post = re.fullmatch(r"/(?:[\w.]+/)?(p|reel)/([\w-]+)/?", url.path, re.ASCII)
    if post:
        return post[1], None, post[2], "https://www.instagram.com" + url.path
    raise argparse.ArgumentTypeError("Expected /p/…, /reel/… or /stories/username/id/")


def browser():
    options = webdriver.ChromeOptions()
    options.binary_location = "/usr/bin/chromium"
    for flag in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
                 "--window-size=1280,900", "--lang=en-US"):
        options.add_argument(flag)
    options.add_experimental_option("prefs", {"download_restrictions": 3})
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})
    return webdriver.Chrome(service=Service("/usr/bin/chromedriver"), options=options)


def challenge(driver):
    if "cloudflare" in driver.title.lower() and driver.execute_script(
        "return /sorry, you have been blocked/i.test(document.body?.innerText || '')"
    ):
        return "cf_blocked"
    for entry in driver.get_log("performance"):
        event = json.loads(entry["message"])["message"]
        if event["method"] != "Network.responseReceived":
            continue
        params = event["params"]
        if params["type"] in ("Document", "XHR", "Fetch"):
            headers = params["response"]["headers"]
            if any(k.lower() == "cf-mitigated" and v == "challenge" for k, v in headers.items()):
                return "cf_challenge"
    if re.search(r"captcha|just a moment|verify you are human", driver.title, re.I):
        return "possible_challenge"
    return None


def candidates(driver):
    return driver.execute_script(r"""
        return [...new Set([...document.querySelectorAll('a[href],video[src],video source[src]')]
          .filter(e => e.tagName !== 'A' || (e.getClientRects().length &&
            (e.hasAttribute('download') ||
             /download|save (photo|video|as)|скачать/i.test(e.innerText + ' ' + e.className))))
          .map(e => e.href || e.src).filter(url => url.startsWith('https://')))];
    """)


def lookup(driver, name, target, timeout):
    kind, user, code, url = target
    host = SITES[name]
    page = f"https://{host}/"
    if name == "storysaver":
        page = "https://www.storysaver.net/"
    if name == "iqsaved":
        page += f"ru/download-stories/{user}-{code}/" if user else f"download-posts/{code}/"
    driver.set_page_load_timeout(timeout)
    driver.get(page)
    if driver.current_url.startswith("chrome-error:"):
        return "browser_error", []
    wait = WebDriverWait(driver, timeout, poll_frequency=1)
    if name != "iqsaved":
        def find_input(d):
            blocked = challenge(d)
            if blocked:
                return blocked
            fields = d.find_elements("css selector", 'input[type=url],input[type=text],input:not([type]),input[type=search]')
            return next((e for e in fields if e.is_displayed() and e.is_enabled()), None)

        try:
            field = wait.until(find_input)
        except TimeoutException:
            return "no_form", []
        if isinstance(field, str):
            return field, []
        current = urlsplit(driver.current_url)
        if current.scheme != "https" or current.hostname not in (host, "www." + host):
            return "redirected_domain", []
        initial = set(candidates(driver))
        field.clear()
        field.send_keys(user if name == "storysaver" else url)
        buttons = field.find_elements("xpath", "./ancestor::form[1]//button[not(@type) or @type='submit'] | ./ancestor::form[1]//input[@type='submit']")
        submit = next((b for b in buttons if b.is_displayed() and b.is_enabled()), None)
        if submit:
            submit.click()
        else:
            field.send_keys(Keys.ENTER)
    else:
        initial = set()

    def results(d):
        return challenge(d) or [link for link in candidates(d) if link not in initial]

    try:
        result = wait.until(results)
    except TimeoutException:
        return "no_links", []
    if isinstance(result, str):
        return result, []
    return "links", result


def inspect_file(path):
    # Local files only. Do not follow playlists or open secondary network inputs.
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-xerror", "-threads", "1",
         "-protocol_whitelist", "file", "-format_whitelist", "mov,image2,jpeg_pipe,png_pipe,webp_pipe",
         "-i", str(path), "-map", "0:v:0", "-frames:v", "1", "-f", "null", "-"],
        capture_output=True, timeout=20,
    )
    info = result.stderr.decode(errors="replace")
    if result.returncode or not re.search(r"frame=\s*[1-9]", info):
        return {"status": "invalid_media"}
    video = re.search(r"Video: ([\w]+).*?(\d{2,5})x(\d{2,5})[ ,\[]", info)
    if not video:
        return {"status": "unknown_format"}
    return {
        "status": "decoded", "bytes": path.stat().st_size,
        "type": "photo" if video[1] in ("mjpeg", "png", "webp") else "video",
        "codec": video[1], "size": f"{video[2]}x{video[3]}", "audio_stream": "Audio:" in info,
    }


def download(session, link):
    for _ in range(5):
        url = urlsplit(link)
        if url.scheme != "https" or not url.hostname or url.port not in (None, 443):
            return {"status": "unsupported_url"}
        addresses = socket.getaddrinfo(url.hostname, 443)
        if any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            return {"status": "non_public_host"}
        with session.get(link, stream=True, timeout=(6, 12), allow_redirects=False) as response:
            if response.headers.get("cf-mitigated") == "challenge":
                return {"status": "cf_challenge"}
            if response.is_redirect:
                link = urljoin(link, response.headers["Location"])
                continue
            if response.status_code != 200:
                return {"status": f"http_{response.status_code}"}
            if "text/html" in response.headers.get("Content-Type", ""):
                return {"status": "html"}
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "media"
                deadline = time.monotonic() + 60
                with path.open("wb") as file:
                    for part in response.iter_content(65536):
                        if file.tell() + len(part) > MAX_BYTES:
                            return {"status": "over_50_mib"}
                        if time.monotonic() > deadline:
                            return {"status": "download_timeout"}
                        file.write(part)
                return inspect_file(path)
    return {"status": "redirect_limit"}


def probe(name, target, timeout):
    kind, user, _, _ = target
    if name == "storysaver" and not user:
        return {"status": "unsupported"}
    with browser() as driver, requests.Session() as session:
        status, links = lookup(driver, name, target, timeout)
        if not links:
            return {"status": status}
        # A visible link is only a candidate, never proof that it is the requested item.
        session.headers.update({"Referer": driver.current_url,
                                "User-Agent": driver.execute_script("return navigator.userAgent")})
        for cookie in driver.get_cookies():
            session.cookies.set(cookie["name"], cookie["value"], domain=cookie["domain"])
        files = []
        for link in links[:3]:
            try:
                files.append(download(session, link))
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                files.append({"status": type(exc).__name__})
        decoded = [item for item in files if item["status"] == "decoded"]
        status = "candidate" if decoded else "no_valid_media"
        if decoded and kind == "reel" and not any(item["type"] == "video" for item in decoded):
            status = "photo_only"
        if decoded and name == "storysaver":
            status = "profile_only"
        return {"status": status, "links": len(links), "files": files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="+", type=parse_target)
    parser.add_argument("--service", action="append", choices=SITES)
    parser.add_argument("--timeout", type=int, default=25)
    args = parser.parse_args()
    if not 1 <= args.timeout <= 120:
        parser.error("--timeout must be between 1 and 120 seconds")
    for target in args.urls:
        for name in args.service or SITES:
            start = time.monotonic()
            try:
                report = probe(name, target, args.timeout)
            except (WebDriverException, OSError, ValueError) as exc:
                report = {"status": type(exc).__name__}
            print(json.dumps({"service": name, "id": target[2], "kind": target[0],
                              "seconds": round(time.monotonic() - start, 1), **report}))


if __name__ == "__main__":
    main()
