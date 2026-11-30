"""
PhantomBuster API v2 client.

Required env vars:
    PHANTOMBUSTER_API_KEY   — your PB API key
    PHANTOMBUSTER_AGENT_ID  — the LinkedIn Activity Scraper phantom ID

The phantom must already be configured in PB with your LinkedIn session cookie.
This client only handles: launch → poll → download.

PhantomBuster phantom setup:
    Use "LinkedIn Activity Scraper" phantom.
    Set numberOfDaysLimit in phantom settings or pass via argument.
    The phantom reads profile URLs from its spreadsheet argument.
"""

from __future__ import annotations

import csv
import io
import os
import time
from typing import Optional
from urllib.parse import urlsplit

import requests

PB_BASE = "https://api.phantombuster.com/api/v2"
POLL_INTERVAL_S = 60
MAX_WAIT_S = 7200  # 2 hours


class PhantomError(Exception):
    pass


def _headers() -> dict:
    key = os.environ.get("PHANTOMBUSTER_API_KEY")
    if not key:
        raise RuntimeError("Set PHANTOMBUSTER_AGENT_ID in your environment.")
    return {"X-Phantombuster-Key": key}


def _agent_id() -> str:
    agent_id = os.environ.get("PHANTOMBUSTER_AGENT_ID")
    if not agent_id:
        raise RuntimeError("Set PHANTOMBUSTER_AGENT_ID in your environment.")
    return agent_id


def launch(linkedin_urls: list[str], days: int = 90) -> str:
    """
    Launch the phantom with a list of LinkedIn profile URLs.
    Returns the container ID (used to poll status).
    """
    agent_id = _agent_id()
    payload = {
        "id": agent_id,
        "argument": {
            "profileUrls": linkedin_urls,
            "numberOfDaysLimit": days,
        },
    }
    resp = requests.post(f"{PB_BASE}/agents/launch", json=payload, headers=_headers(), timeout=30)
    resp.raise_for_status()
    data = resp.json()
    container_id = data.get("containerId")
    if not container_id:
        raise PhantomError(f"Launch response missing containerId: {data}")
    print(f"[phantom] Launched. Container ID: {container_id}")
    return container_id


def _get_container_status(container_id: str) -> dict:
    resp = requests.get(
        f"{PB_BASE}/containers/fetch",
        params={"id": container_id},
        headers=_headers(),
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def poll_until_done(container_id: str) -> str:
    """
    Poll until the phantom finishes. Returns the result object URL (CSV).
    Raises PhantomError on failure or timeout.
    """
    waited = 0
    while waited < MAX_WAIT_S:
        data = _get_container_status(container_id)
        status = data.get("status", "")
        print(f"[phantom] Status: {status} ({waited}s elapsed)")

        if status == "finished":
            result_url = data.get("resultObject")
            if not result_url:
                raise PhantomError("Phantom finished but no resultObject URL in response.")
            return result_url

        if status in ("error", "stopped"):
            raise PhantomError(f"Phantom ended with status={status}: {data.get('output', '')}")

        time.sleep(POLL_INTERVAL_S)
        waited += POLL_INTERVAL_S

    raise PhantomError(f"Timed out after {MAX_WAIT_S}s waiting for phantom to finish.")


def download_csv(result_url: str) -> list[dict]:
    """Download and parse the phantom's CSV output."""
    # PB result URLs may be relative paths on their CDN
    if result_url.startswith("/"):
        result_url = f"https://phantombuster.s3.amazonaws.com{result_url}"
    parsed = urlsplit(result_url)
    if (parsed.scheme != "https" or parsed.hostname != "phantombuster.s3.amazonaws.com"
            or parsed.username or parsed.password or parsed.port is not None):
        raise PhantomError("Phantom result URL must use the expected HTTPS S3 host.")
    resp = requests.get(result_url, timeout=60, allow_redirects=False)
    if 300 <= resp.status_code < 400:
        raise PhantomError("Phantom result URL must not redirect.")
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    return list(reader)


def run(linkedin_urls: list[str], days: int = 90) -> list[dict]:
    """
    Full flow: launch → poll → download CSV rows.
    Returns raw (un-normalized) rows from PhantomBuster.
    """
    container_id = launch(linkedin_urls, days)
    result_url = poll_until_done(container_id)
    rows = download_csv(result_url)
    print(f"[phantom] Downloaded {len(rows)} activity rows.")
    return rows
