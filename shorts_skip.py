#!/usr/bin/env python3
"""Skip YouTube Shorts in a Downtify download queue.

Downtify has no plugin hook. This companion watches the queue, asks YouTube
whether each video id is a Short, and removes queued Shorts before they
download. Detection uses the Shorts URL, not the track length.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
URL_ID_RE = re.compile(
    r"(?:youtube\.com/shorts/|youtube\.com/watch\?v=|youtu\.be/|music\.youtube\.com/watch\?v=)([A-Za-z0-9_-]{11})"
)
USER_AGENT = "Mozilla/5.0 (compatible; DowntifyShortsSkip/1.0)"


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def video_id_from_text(value: str) -> str | None:
    text = (value or "").strip()
    if VIDEO_ID_RE.fullmatch(text):
        return text
    match = URL_ID_RE.search(text)
    if match:
        return match.group(1)
    return None


def video_id_from_job(job: dict[str, Any]) -> str | None:
    song = job.get("song") if isinstance(job.get("song"), dict) else {}
    for value in (
        song.get("youtube_id"),
        song.get("url"),
        song.get("video_id"),
        job.get("youtube_id"),
        job.get("song_id"),
        song.get("song_id"),
    ):
        found = video_id_from_text(str(value or ""))
        if found:
            return found
    return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def shorts_status(video_id: str, timeout: float = 15) -> str:
    """Return 'short', 'video', or 'unknown' from the Shorts URL.

    A Short answers HEAD /shorts/<id> with HTTP 200.
    An ordinary video answers HTTP 303 and points at /watch?v=<id>.
    """
    url = f"https://www.youtube.com/shorts/{video_id}"
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            code = response.status
            location = response.headers.get("Location", "")
    except urllib.error.HTTPError as error:
        code = error.code
        location = error.headers.get("Location", "") if error.headers else ""
    except (urllib.error.URLError, TimeoutError, OSError):
        return "unknown"

    if code == 200:
        return "short"
    if code in {301, 302, 303, 307, 308} and "/watch" in location:
        return "video"
    return "unknown"


class Downtify:
    def __init__(self, base_url: str, username: str, password: str, token: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.token = token

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(self.base_url + path, data=data, method=method)
        request.add_header("Accept", "application/json")
        if payload is not None:
            request.add_header("Content-Type", "application/json")
        if self.token:
            request.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            if error.code == 401 and self.username:
                self.login()
                return self.request(method, path, payload)
            detail = error.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"{method} {path} failed: HTTP {error.code} {detail}") from error
        if not body:
            return None
        return json.loads(body.decode())

    def login(self) -> None:
        data = json.dumps(
            {
                "username": self.username,
                "password": self.password,
                "device_name": "shorts-skip",
                "platform": "plugin",
            }
        ).encode()
        request = urllib.request.Request(
            self.base_url + "/api/auth/token",
            data=data,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode())
        token = body.get("token")
        if not token:
            raise RuntimeError("Downtify login returned no token")
        self.token = token

    def queue(self) -> list[dict[str, Any]]:
        rows = self.request("GET", "/api/queue")
        return rows if isinstance(rows, list) else []

    def remove(self, song_id: str) -> None:
        query = urllib.parse.urlencode({"song_id": song_id})
        self.request("DELETE", f"/api/queue/item?{query}")

    def exclude(self, job: dict[str, Any], video_id: str) -> None:
        song = job.get("song") if isinstance(job.get("song"), dict) else {}
        artists = song.get("artists") if isinstance(song.get("artists"), list) else []
        payload = {
            "name": song.get("name") or song.get("title") or video_id,
            "song_id": job.get("song_id") or song.get("song_id") or video_id,
            "artist": song.get("artist") or (artists[0] if artists else ""),
            "artists": artists,
            "album_name": song.get("album_name") or song.get("album") or "",
            "duration": song.get("duration") or song.get("duration_seconds") or 0,
        }
        try:
            self.request("POST", "/api/v1/download-policy/exclusions", payload)
        except RuntimeError as error:
            print(f"exclude failed for {video_id}: {error}", flush=True)


def job_song_id(job: dict[str, Any]) -> str:
    song = job.get("song") if isinstance(job.get("song"), dict) else {}
    return str(job.get("song_id") or song.get("song_id") or "")


def run() -> int:
    base_url = env("DOWNTIFY_URL", "http://downtify:8000")
    username = env("DOWNTIFY_USERNAME")
    password = env("DOWNTIFY_PASSWORD")
    token = env("DOWNTIFY_TOKEN")
    poll = max(2, int(env("POLL_SECONDS", "5") or "5"))
    dry_run = env("DRY_RUN", "0") in {"1", "true", "yes"}

    if not token and not (username and password):
        print("Set DOWNTIFY_TOKEN or DOWNTIFY_USERNAME and DOWNTIFY_PASSWORD", file=sys.stderr)
        return 2

    client = Downtify(base_url, username, password, token)
    if not client.token:
        client.login()

    cache: dict[str, str] = {}
    seen_jobs: set[str] = set()
    print(f"watching {base_url}", flush=True)

    while True:
        try:
            jobs = client.queue()
        except Exception as error:
            print(f"queue read failed: {error}", flush=True)
            time.sleep(poll)
            continue

        live_ids = set()
        for job in jobs:
            if job.get("status") != "queued":
                continue
            song_id = job_song_id(job)
            video_id = video_id_from_job(job)
            if not song_id or not video_id:
                continue
            live_ids.add(song_id)
            if song_id in seen_jobs:
                continue

            kind = cache.get(video_id)
            if kind is None:
                kind = shorts_status(video_id)
                if kind != "unknown":
                    cache[video_id] = kind
            if kind == "unknown":
                print(f"shorts check inconclusive for {video_id}", flush=True)
                continue
            if kind != "short":
                seen_jobs.add(song_id)
                continue

            title = ""
            song = job.get("song") if isinstance(job.get("song"), dict) else {}
            title = str(song.get("name") or song.get("title") or video_id)
            print(f"short {video_id} {title}", flush=True)
            if not dry_run:
                client.remove(song_id)
                client.exclude(job, video_id)
            seen_jobs.add(song_id)

        seen_jobs &= live_ids
        time.sleep(poll)


if __name__ == "__main__":
    raise SystemExit(run())
