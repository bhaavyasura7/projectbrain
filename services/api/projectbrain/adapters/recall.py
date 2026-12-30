"""Opt-in Recall v1 meeting captions. No automatic retries on POST."""
import http.client
import json
import os
import re
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import HTTPException

from .transcript import editable

ERRORS = (http.client.HTTPException, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError)


class Rejected(ValueError):
    """Definitive provider rejection, distinct from a timeout."""


REGIONS = {"us-east-1", "us-west-2", "eu-central-1", "ap-northeast-1"}
ACTIVE = {"joining", "waiting", "admitted", "capturing", "leaving", "unconfirmed"}
STATES = {
    "joining_call": "joining", "in_waiting_room": "waiting",
    "in_call_not_recording": "admitted", "in_call_recording": "capturing",
    "call_ended": "processing", "done": "finished", "fatal": "failed",
}


def meeting_host(url):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or parsed.netloc.lower() != host or parsed.fragment
                or any(c.isspace() or ord(c) < 32 or c == "\\" for c in url)):
            raise ValueError
        path = parsed.path
        if host == "meet.google.com" and re.fullmatch(r"/[a-z]{3}-[a-z]{4}-[a-z]{3}/?", path):
            return host
        if re.fullmatch(r"(?:[a-z0-9-]+\.)?zoom\.us", host) and re.fullmatch(r"/j/\d{9,11}/?", path):
            return host
        if host in {"teams.microsoft.com", "teams.live.com"} and re.fullmatch(
                r"/(?:l/meetup-join/[^/]+/[^/]+|meet/\d+)/?", path):
            return host
    except ValueError:
        pass
    raise HTTPException(422, "Provide a direct HTTPS Teams, Google Meet or Zoom meeting link")


def public_status(bot):
    changes = bot.get("status_changes") or []
    code = changes[-1]["code"] if changes else "joining_call"
    return STATES.get(code, "unconfirmed")


def transcript_rows(chunks):
    items = []
    for chunk in chunks:
        words = chunk["words"]
        if not words:
            continue
        start = (words[0].get("start_timestamp") or {}).get("relative")
        end = (words[-1].get("end_timestamp") or {}).get("relative")
        items.append({
            "speaker": (chunk.get("participant") or {}).get("name") or "Unknown",
            "text": " ".join(w["text"] for w in words),
            "start": start, "end": end if start is not None else None,
        })
    return editable(items)


class Recall:
    def __init__(self, key, region, project):
        self.host = f"{region}.recall.ai"
        self.key = key
        self.project = project

    @classmethod
    def configured(cls):
        key = os.getenv("RECALL_API_KEY", "").strip()
        region = os.getenv("PB_RECALL_REGION", "").strip()
        project = os.getenv("PB_RECALL_PROJECT", "").strip()
        if key and region in REGIONS and project:
            return cls(key, region, project)
        return None

    def request(self, method, path, body=None, *, download=None):
        headers = {}
        host = self.host
        if download:
            link = urlsplit(download)
            host = link.hostname or ""
            if (link.scheme != "https" or link.netloc != host or not re.fullmatch(
                    r"[a-z0-9.-]+\.s3(?:[.-][a-z0-9-]+)?\.amazonaws\.com", host)):
                raise ValueError("Untrusted download host")
            path = link.path + ("?" + link.query if link.query else "")
        else:
            headers = {"Authorization": "Token " + self.key, "Content-Type": "application/json"}
            path = "/api/v1/bot/" + path
        conn = http.client.HTTPSConnection(host, timeout=7)
        try:
            conn.request(method, path, json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            if response.status in {400, 401, 403, 404, 422, 429}:
                raise Rejected("Request rejected")
            if not 200 <= response.status < 300:
                raise ValueError("Provider rejected request")
            data = response.read(4_000_001)
            if len(data) > 4_000_000:
                raise ValueError("Response too large")
            return json.loads(data) if data else {}
        finally:
            conn.close()

    def join(self, url, nonce):
        result = self.request("POST", "", {
            "meeting_url": url, "bot_name": "ProjectBrain · Caption assistant",
            "metadata": {"pb_session": nonce},
            "recording_config": {
                "video_mixed_mp4": None,
                "transcript": {"provider": {"meeting_captions": {}}},
                "retention": {"type": "timed", "hours": 24},
            },
        })
        return str(UUID(result["id"])), public_status(result)

    def inspect(self, remote, nonce):
        if not remote:
            matches = self.request("GET", "?metadata__pb_session=" + str(UUID(nonce)))["results"]
            if len(matches) != 1 or matches[0]["metadata"].get("pb_session") != nonce:
                raise ValueError("Join could not be reconciled")
            remote = matches[0]["id"]
        remote = str(UUID(remote))
        bot = self.request("GET", remote + "/")
        if bot["id"] != remote or bot["metadata"].get("pb_session") != nonce:
            raise ValueError("Unexpected bot")
        return remote, bot

    def control(self, remote, action):
        path = {"leave": "leave_call", "delete": "delete_media"}[action]
        self.request("POST", f"{UUID(remote)}/{path}/")

    def transcript(self, bot):
        recordings = bot.get("recordings") or []
        # Do not silently drop recordings or reset offsets between recordings.
        if len(recordings) != 1:
            raise ValueError("Expected one recording")
        data = recordings[0]["media_shortcuts"]["transcript"]["data"]
        url = data["download_url"]
        if not url:
            raise ValueError("Transcript not ready")
        return transcript_rows(self.request("GET", "", download=url))
