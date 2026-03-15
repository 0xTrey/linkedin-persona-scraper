"""
PhantomBuster CSV normalization.

PhantomBuster renames fields between versions. All downstream code
(DB insert, LLM prompt builder) uses the canonical schema defined here.
This is the single place to fix when PB changes its output format.

Canonical schema:
    person_id  — LinkedIn profile ID or URL (required)
    post_url   — direct URL to the post (required)
    post_date  — datetime of publication (required)
    post_text  — full text content (may be empty string)
    post_type  — 'post' | 'comment' | 'share'
    likes      — integer count
    comments   — integer count
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


REQUIRED_FIELDS = ("person_id", "post_url", "post_date")


class NormalizationError(Exception):
    def __init__(self, message: str, raw_row: dict):
        self.raw_row = raw_row
        super().__init__(message)


def _parse_date(value: Optional[str | int]) -> Optional[datetime]:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(value), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    # Epoch milliseconds
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc)
    except (ValueError, TypeError, OSError):
        return None


def _infer_type(raw: dict) -> str:
    action = (raw.get("action") or "").lower()
    if action == "comment" or raw.get("commentUrl"):
        return "comment"
    if action == "share" or raw.get("reshared") or raw.get("isRepost"):
        return "share"
    return "post"


def _first(*candidates) -> Optional[str]:
    """Return first non-empty string from candidates."""
    for c in candidates:
        if c:
            return str(c).strip()
    return None


def normalize_activity(raw_row: dict) -> dict:
    """
    Map a raw PhantomBuster CSV row to the canonical activity schema.
    Raises NormalizationError if any required field is missing after mapping.
    """
    result = {
        "person_id": _first(
            raw_row.get("profileId"),
            raw_row.get("profile_id"),
            raw_row.get("linkedinProfileId"),
            raw_row.get("profileUrl"),
        ),
        "post_url": _first(
            raw_row.get("postUrl"),
            raw_row.get("url"),
            raw_row.get("link"),
            raw_row.get("articleUrl"),
        ),
        "post_date": _parse_date(
            raw_row.get("date")
            or raw_row.get("publishedAt")
            or raw_row.get("timestamp")
        ),
        "post_text": _first(
            raw_row.get("text"),
            raw_row.get("content"),
            raw_row.get("postText"),
            raw_row.get("articleContent"),
        ) or "",
        "post_type": _infer_type(raw_row),
        "likes": int(raw_row.get("likes") or raw_row.get("likesCount") or 0),
        "comments": int(
            raw_row.get("numberOfComments") or raw_row.get("commentsCount") or 0
        ),
    }

    missing = [f for f in REQUIRED_FIELDS if not result.get(f)]
    if missing:
        raise NormalizationError(
            f"Missing required fields after normalization: {missing}", raw_row
        )

    return result
