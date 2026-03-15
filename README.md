# linkedin-persona-scraper

Scrapes LinkedIn activity for a specific persona (CPO, CMO, VP Product, etc.) across a list of companies. Produces a tight LLM summary per person, stored in Neon Postgres, queryable on demand via ClaudeCode.

## What it does

1. Searches Apollo.io for contacts matching a title + company list (via ClaudeCode skill using Apollo MCP)
2. Launches a PhantomBuster "LinkedIn Activity Scraper" phantom against their profile URLs
3. Normalizes + ingests the activity CSV into Neon Postgres (deduped)
4. Generates a 3-5 sentence LLM summary per person (LLMGateway, 5 concurrent workers)
5. Stores summaries back to Neon for on-demand drill-down via ClaudeCode

## Setup

### 1. Install dependencies

```bash
cd ~/Projects/linkedin-persona-scraper
pip install -r requirements.txt
```

**LLM dependency:** `summarizer.py` uses [`llm-gateway`](https://github.com/0xTrey/llm-gateway) for LLM calls. If you don't have that, swap it out in `summarizer.py` — replace the `LLMGateway` import and `.chat()` call with any OpenAI-compatible client (OpenAI, Anthropic, Gemini, etc.). The interface is a single `chat(messages)` call that returns a string.

### 2. Set up env vars (macOS Keychain)

```bash
# PhantomBuster
security add-generic-password -a "treyharnden" -s "phantombuster-api" -w "YOUR_PB_KEY" -U
security add-generic-password -a "treyharnden" -s "phantombuster-agent-id" -w "YOUR_AGENT_ID" -U

# Neon DB
security add-generic-password -a "treyharnden" -s "linkedin-scraper-db" -w "postgresql://..." -U
```

Add to `~/.zshrc`:
```bash
export PHANTOMBUSTER_API_KEY=$(security find-generic-password -s "phantombuster-api" -w)
export PHANTOMBUSTER_AGENT_ID=$(security find-generic-password -s "phantombuster-agent-id" -w)
export LINKEDIN_SCRAPER_DB_URL=$(security find-generic-password -s "linkedin-scraper-db" -w)
```

### 3. Apply DB schema (once)

```bash
psql $LINKEDIN_SCRAPER_DB_URL -f schema.sql
```

### 4. PhantomBuster phantom setup (once)

1. Go to phantombuster.com → Phantoms → + New Phantom → search "LinkedIn Activity Scraper"
2. Connect your LinkedIn account (session cookie)
3. Copy the Phantom Agent ID and store it as `PHANTOMBUSTER_AGENT_ID`

## Usage

### Step 1: Fetch contacts (in ClaudeCode)

Run the skill — it uses Apollo MCP to search by title + companies and writes `contacts.json`:

```
/linkedin-persona-scraper
```

Then tell it the persona title and company list.

### Step 2: Run the pipeline

```bash
# Full run (scrape + summarize)
python run.py full --contacts contacts.json --days 90

# Or separately:
python run.py scrape    --contacts contacts.json --days 90
python run.py summarize --days 90
```

### Step 3: Drill down (in ClaudeCode)

```
what is Jane Smith posting about?
show me CPO activity at Acme Corp
```

Or directly:

```bash
psql $LINKEDIN_SCRAPER_DB_URL -c "
SELECT p.name, p.company, s.summary, s.top_themes
FROM persons p JOIN summaries s ON s.person_id = p.id
WHERE p.name ILIKE '%smith%';
"
```

## Project structure

```
run.py            — CLI entry point (scrape / summarize / full)
db.py             — Neon Postgres operations
normalizer.py     — PhantomBuster CSV normalization + validation
phantom_client.py — PhantomBuster API client (launch → poll → download)
summarizer.py     — LLM summarization (ThreadPoolExecutor, 5 workers)
schema.sql        — DB schema (run once)
requirements.txt
.env.example
```

## Development log

- 2026-03-14: Initial build. Apollo → PhantomBuster → Neon → LLM pipeline. ClaudeCode skill for contact fetch and drill-down.
