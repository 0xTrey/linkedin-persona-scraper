-- LinkedIn Persona Activity Scraper
-- Run once against your Neon DB: psql $DATABASE_URL -f schema.sql

CREATE TABLE IF NOT EXISTS persons (
    id              SERIAL PRIMARY KEY,
    apollo_id       TEXT UNIQUE,
    name            TEXT NOT NULL,
    title           TEXT,
    company         TEXT,
    company_domain  TEXT,
    linkedin_url    TEXT UNIQUE NOT NULL,
    email           TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS activity (
    id          SERIAL PRIMARY KEY,
    person_id   INTEGER NOT NULL REFERENCES persons(id) ON DELETE CASCADE,
    post_url    TEXT NOT NULL,
    post_text   TEXT,
    post_date   TIMESTAMPTZ,
    post_type   TEXT,  -- 'post' | 'comment' | 'share'
    likes       INTEGER DEFAULT 0,
    comments    INTEGER DEFAULT 0,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (person_id, post_url)
);

CREATE INDEX IF NOT EXISTS activity_person_date ON activity (person_id, post_date DESC);

CREATE TABLE IF NOT EXISTS summaries (
    id            SERIAL PRIMARY KEY,
    person_id     INTEGER NOT NULL REFERENCES persons(id) ON DELETE CASCADE UNIQUE,
    status        TEXT NOT NULL DEFAULT 'pending',  -- 'pending' | 'no_activity' | 'done' | 'error'
    summary       TEXT,
    top_themes    TEXT[],
    post_count    INTEGER DEFAULT 0,
    window_days   INTEGER DEFAULT 90,
    generated_at  TIMESTAMPTZ DEFAULT NOW()
);
