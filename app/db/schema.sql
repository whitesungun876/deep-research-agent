-- Deep Research Agent — SQLite schema (kept in sync with MemoryManager)
-- Evidence table: traceable source snippets
CREATE TABLE IF NOT EXISTS evidence (
  evidence_id TEXT PRIMARY KEY,
  entity TEXT NOT NULL,
  topic TEXT NOT NULL,
  claim TEXT NOT NULL,
  evidence_span TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_type TEXT NOT NULL,
  retrieved_at TEXT NOT NULL,
  confidence REAL NOT NULL,
  created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_evidence_entity ON evidence(entity);
CREATE INDEX IF NOT EXISTS idx_evidence_topic ON evidence(topic);
CREATE INDEX IF NOT EXISTS idx_evidence_created_at ON evidence(created_at);

-- Synthesis table: derived_from must point to evidence_id
CREATE TABLE IF NOT EXISTS synthesis (
  synth_id TEXT PRIMARY KEY,
  summary TEXT NOT NULL,
  derived_from_json TEXT NOT NULL,
  scope TEXT NOT NULL,
  time_range TEXT,
  open_questions_json TEXT NOT NULL,
  created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_synthesis_scope ON synthesis(scope);
CREATE INDEX IF NOT EXISTS idx_synthesis_created_at ON synthesis(created_at);

-- Research run records (for clients like Dify to query results by run_id)
CREATE TABLE IF NOT EXISTS research_runs (
  run_id TEXT PRIMARY KEY,
  query TEXT NOT NULL,
  status TEXT NOT NULL,
  result_json TEXT,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_research_runs_created ON research_runs(created_at);
