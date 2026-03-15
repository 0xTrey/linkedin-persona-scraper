# TODOS

## Google Sheets export

**What:** After summarization, write one row per person (name, company, title, summary,
top_themes, post_count, last_updated) to a Google Sheet.

**Why:** Makes pipeline output shareable with your CEO or team without needing ClaudeCode
access. Current output (Neon DB + ClaudeCode drill-down) is solo-use only.

**Pros:** Shareable, filterable, sortable. google_workspace.sheets already available.

**Cons:** Adds a step to the pipeline; Sheet ID needs to be configured. Low priority
until the pipeline is proven and there's an audience for the output.

**Context:** Use `google_workspace.sheets.append_rows(sheet_id, range, rows)`.
Schema: one header row + one data row per person. Run after `summarize` command.
Sheet ID should go in env vars (`LINKEDIN_SCRAPER_SHEET_ID`).

**Depends on:** Core pipeline working and producing good summaries first.
