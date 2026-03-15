"""
LLM summarization of LinkedIn activity per person.

Uses LLMGateway (local → workhorse) with ThreadPoolExecutor(5 workers).
Stores results back to the summaries table via db.store_summary().

Summary format (stored as TEXT in DB):
    3-5 sentences covering:
    - What they post about most
    - Tone and angle (thought leader, promoter, community engager, etc.)
    - Products/features/campaigns they are actively promoting
    - What they comment on vs. what they originate
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import psycopg2

from db import get_conn, get_activity, store_summary, persons_without_summaries
from llm_gateway import LLMGateway


SYSTEM_PROMPT = """\
You are a sales intelligence analyst. You receive a person's LinkedIn activity
(posts, comments, shares) and write a tight professional summary.

Output valid JSON with exactly these keys:
{
  "summary": "<3-5 sentence paragraph>",
  "top_themes": ["<theme1>", "<theme2>", "<theme3>"]
}

Summary should cover:
- What topics they post about most
- Tone and positioning (thought leader, promoter, community engager, product evangelist)
- Specific products, campaigns, or initiatives they are actively pushing
- Whether they originate content or mostly comment/share

top_themes: 3 short phrases (5 words max each) capturing their primary content pillars.
Be concrete. Do not pad with vague observations.
"""


def _build_prompt(person: dict, rows: list[dict]) -> str:
    name = person["name"]
    title = person.get("title", "")
    company = person.get("company", "")
    lines = [f"Name: {name}", f"Title: {title}", f"Company: {company}", ""]
    lines.append(f"Activity ({len(rows)} items, most recent first):")
    for i, row in enumerate(rows[:60]):  # cap at 60 items to stay within context
        date = str(row.get("post_date", ""))[:10]
        ptype = row.get("post_type", "post")
        text = (row.get("post_text") or "")[:500]
        lines.append(f"\n[{i+1}] {date} | {ptype.upper()}\n{text}")
    return "\n".join(lines)


def summarize_person(person: dict, window_days: int, gw: LLMGateway) -> None:
    """
    Fetch activity for one person, call LLM, store summary.
    Runs in a thread — creates its own DB connection.
    """
    person_id = person["id"]
    name = person["name"]

    with get_conn() as conn:
        rows = get_activity(conn, person_id, days=window_days)

        if not rows:
            store_summary(
                conn,
                person_id=person_id,
                status="no_activity",
                summary="No LinkedIn activity found in the scrape window.",
                top_themes=[],
                post_count=0,
                window_days=window_days,
            )
            print(f"[summarizer] {name}: no activity in {window_days}d window.")
            return

        prompt = _build_prompt(person, rows)
        try:
            raw = gw.chat(
                [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ]
            )
            # Strip markdown code fences if present
            text = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = json.loads(text)
            summary = data.get("summary", "")
            themes = data.get("top_themes", [])
        except Exception as e:
            summary = f"[summarization error: {e}]"
            themes = []
            store_summary(
                conn,
                person_id=person_id,
                status="error",
                summary=summary,
                top_themes=themes,
                post_count=len(rows),
                window_days=window_days,
            )
            print(f"[summarizer] {name}: error — {e}")
            return

        store_summary(
            conn,
            person_id=person_id,
            status="done",
            summary=summary,
            top_themes=themes,
            post_count=len(rows),
            window_days=window_days,
        )
        print(f"[summarizer] {name}: done ({len(rows)} posts, themes: {themes})")


def run_all(persons: list[dict], window_days: int, workers: int = 5) -> None:
    """Summarize all persons concurrently."""
    gw = LLMGateway(profile="local")
    print(f"[summarizer] Summarizing {len(persons)} people ({workers} workers)...")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(summarize_person, p, window_days, gw): p["name"]
            for p in persons
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                future.result()
            except Exception as e:
                print(f"[summarizer] ERROR for {name}: {e}")
